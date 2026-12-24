"""Campagne locale reproductible. Aucun appel sans --execute."""
import argparse
import hashlib
import json
import statistics
import subprocess
from datetime import datetime, timezone
from pathlib import Path
from types import SimpleNamespace

import requests
import yaml

from . import benchmark as b
from .skills import SkillLoader


def plan(path):
    cfg = yaml.safe_load(path.read_text(encoding='utf-8'))
    if not isinstance(cfg, dict) or set(cfg) - {'model','alias','profile','analysis_prompt','repeat','cases'}:
        raise ValueError('Protocole invalide')
    repeat = cfg.get('repeat')
    if type(repeat) is not int or not 1 <= repeat <= 3:
        raise ValueError('Répétitions attendues de 1 à 3')
    if cfg.get('profile') not in b.EXTRACTORS or cfg.get('analysis_prompt') not in b.ANALYSIS_PROMPTS:
        raise ValueError('Profil ou consigne inconnu')
    if not isinstance(cfg.get('model'), str) or not cfg['model'].strip():
        raise ValueError('Modèle absent')
    if not isinstance(cfg.get('cases'), list) or not cfg['cases']:
        raise ValueError('Corpus absent')
    if 'alias' in cfg and (not isinstance(cfg['alias'], str) or not cfg['alias'].strip()):
        raise ValueError('Alias invalide')
    cases = []
    calls = 0
    for case in cfg['cases']:
        budgets = case['budgets']
        if (not isinstance(budgets, list) or not budgets or
                any(type(n) is not int or n not in (3000,5000,7500,10000) for n in budgets)
                or len(set(budgets)) != len(budgets)):
            raise ValueError('Budgets invalides')
        calls += repeat * len(budgets)
        if calls > 36:
            raise ValueError('Plafond de 36 appels dépassé')
        pdf = path.parent / case['pdf']
        with pdf.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != case['sha256']:
                raise ValueError('Empreinte PDF incorrecte')
        cases.append(SimpleNamespace(pdf=pdf, budgets=budgets, repeat=repeat,
            model=cfg['model'], title=case.get('title','Article local'),
            profile=cfg['profile'], analysis_prompt=cfg['analysis_prompt']))
    return cases, cfg.get('alias'), calls


def metrics(trials):
    good = [t for t in trials if t['status'] == 'ok']
    counts = [sum(t['counts'].values()) for t in good]
    return dict(attempts=len(trials), successes=len(good),
                facts=counts, variability=statistics.pstdev(counts) if counts else None,
                sections=[sum(bool(x) for x in t['counts'].values()) for t in good],
                rejected=sum(sum(t['rejected'].values()) for t in good),
                seconds=round(sum(t['seconds'] for t in trials), 3),
                tokens=sum((t.get('prompt_tokens') or 0)+(t.get('completion_tokens') or 0) for t in trials),
                missing_usage=sum(t.get('prompt_tokens') is None or t.get('completion_tokens') is None
                                  for t in trials))


def execute(path, cases, alias, session):
    folder = Path('output/campaign') / datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True)
    try:
        revision = subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=Path(__file__).parent,
                                           text=True, stderr=subprocess.DEVNULL).strip()
    except (OSError, subprocess.CalledProcessError):
        revision = None
    skills = Path(__file__).parent / 'resources/skills'
    version = SkillLoader(skills).load('scientific-article-analysis').version if skills.exists() else None
    summary = dict(revision=revision, skill_version=version, protocol_sha256=hashlib.sha256(
        path.read_bytes()).hexdigest(), results=[])
    lines = ['# Campagne locale', '', '| Cas | Budget | Succès | Tokens connus | Écart type des faits |',
             '|---|---:|---:|---:|---:|']
    failed = False
    review = []
    for number, args in enumerate(cases, 1):
        dest = folder / f'case-{number}'
        code = b.run(args, session, destination=dest, alias=alias)
        failed |= bool(code)
        report = json.loads((dest/'rapport.json').read_text(encoding='utf-8'))
        for trial in report['trials']:
            if trial['status'] == 'ok':
                review.append(dict(note=f"case-{number}/" + trial['note'],
                                   claims=sum(trial['counts'].values()),
                                   limits=trial['counts']['limites'],
                                   correct=None, supported=None, attributed=None,
                                   expected=None, covered=None))
        for budget in args.budgets:
            values = metrics([t for t in report['trials'] if t['budget'] == budget])
            summary['results'].append(dict(case=number, budget=budget, metrics=values,
                                           pdf_sha256=report['pdf_sha256'], report=f'case-{number}/rapport.json'))
            lines.append(f"| [{number}](case-{number}/rapport.md) | {budget} | "
                         f"{values['successes']}/{args.repeat} | {values['tokens']} | {values['variability']} |")
        (folder/'summary.json').write_text(json.dumps(summary, indent=2), encoding='utf-8')
        (folder/'summary.md').write_text('\n'.join(lines)+'\n', encoding='utf-8')
    (folder/'review.json').write_text(json.dumps(review, indent=2), encoding='utf-8')
    return int(failed)


def evaluate(rows):
    if not isinstance(rows, list) or not rows:
        raise ValueError('Aucune fiche évaluée')
    scores = {}
    for value, total in [('correct','claims'), ('supported','claims'),
                         ('attributed','limits'), ('covered','expected')]:
        hits = count = 0
        for row in rows:
            if type(row[total]) is not int or row[total] < 0:
                raise ValueError(f'Effectif manquant ou invalide : {total}')
            if row[total] == 0 and row[value] is None:
                continue
            if type(row[value]) is not int or not 0 <= row[value] <= row[total]:
                raise ValueError(f'Annotation manquante ou invalide : {value}')
            hits += row[value]
            count += row[total]
        scores[value] = dict(hits=hits, total=count, ratio=hits/count if count else None)
    return scores


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('protocol', type=Path)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--execute', action='store_true')
    mode.add_argument('--review', action='store_true')
    args = parser.parse_args(argv)
    try:
        if args.review:
            scores = evaluate(json.loads(args.protocol.read_text(encoding='utf-8')))
            print(json.dumps(scores, indent=2))
            return 0
        cases, alias, calls = plan(args.protocol)
        print(f'{calls} générations au maximum')
        if not args.execute:
            return 0
        with requests.Session() as session:
            session.trust_env = False
            return execute(args.protocol, cases, alias, session)
    except (OSError, KeyError, TypeError, ValueError, yaml.YAMLError, requests.RequestException) as exc:
        parser.error(str(exc))


if __name__ == '__main__':
    raise SystemExit(main())
