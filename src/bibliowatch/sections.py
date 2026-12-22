"""Comparer l’analyse unique à quatre analyses sur les mêmes passages."""
import argparse
import hashlib
import json
from pathlib import Path
import time

import requests
import yaml

from .benchmark import API, OPTIONS, digest, local_model
from .experiment_options import ANALYSIS_PROMPTS, EXTRACTORS, analysis_payload
from .scientific import ANALYSIS_FIELDS, verified_analysis, source_passages
from .services import chat_messages


def consolidate(results):
    facts, seen = [], set()
    for field in ANALYSIS_FIELDS:
        if field not in results:
            continue
        for claim in results[field].get(field, []):
            key = (claim['affirmation'].casefold(), claim['citation'], claim['page'], claim.get('cible'))
            if key not in seen:
                facts.append(dict(field=field, **claim))
                seen.add(key)
    return facts


def section_response(raw, field, text, passages):
    obj = json.loads(raw)
    if not isinstance(obj, dict) or not isinstance(obj.get(field), list):
        raise ValueError('Rubrique invalide')
    if not obj[field]:
        return {field: []}
    return verified_analysis(json.dumps({field: obj[field]}), text, passages)


def run(pdf, settings, model, session):
    grid = settings['criteria']
    if (not isinstance(grid, list) or not grid or not all(isinstance(k, str) and k.strip() for k in grid)
            or len(set(grid)) != len(grid)):
        raise ValueError('Grille de critères invalide')
    budget = settings['budget']
    if type(budget) is not int or not 100 <= budget <= 10000:
        raise ValueError('Budget attendu entre 100 et 10000 caractères')
    model_hash = local_model(session, model)
    text, basis = EXTRACTORS[settings['profile']](pdf, budget)
    if len(text) > budget:
        raise ValueError('Budget dépassé')
    passages = source_passages(text)
    payload = analysis_payload('Article local', basis, passages)
    prompt = ANALYSIS_PROMPTS[settings['analysis_prompt']]
    prompt += ' Examiner si disponibles les critères suivants : ' + ', '.join(grid) + '.'
    with pdf.open('rb') as stream:
        context = dict(model=model_hash, document=hashlib.file_digest(stream, 'sha256').hexdigest(),
                       settings=settings, options=OPTIONS, prompt=digest(prompt), text=digest(text))
    folder = Path('output/sections') / digest(json.dumps(context, sort_keys=True))
    folder.mkdir(parents=True, exist_ok=True)
    state = folder / 'results.json'
    report = json.loads(state.read_text(encoding='utf-8')) if state.exists() else dict(
        context=context, results={}, attempts=[])
    if report['context'] != context:
        raise ValueError('Reprise incompatible')
    results = report['results']
    for field in ('single', *ANALYSIS_FIELDS):
        if field in results:
            continue
        instruction = prompt
        if field != 'single':
            instruction += f' Restreins la réponse à la liste "{field}". En cas de doute, retourne une liste vide.'
        start = time.monotonic()
        attempt = dict(field=field)
        try:
            response = session.post(API+'chat', json=dict(model=model, options=OPTIONS, stream=False,
                messages=chat_messages(instruction, payload)), timeout=(5, 600), allow_redirects=False)
            response.raise_for_status()
            data = response.json()
            attempt.update(input_tokens=data.get('prompt_eval_count'), output_tokens=data.get('eval_count'))
            if data.get('done') is not True or data.get('done_reason') == 'length':
                raise ValueError('Réponse incomplète')
            raw = data['message']['content']
            results[field] = (verified_analysis(raw, text, passages) if field == 'single'
                              else section_response(raw, field, text, passages))
            attempt['status'] = 'ok'
        except (requests.RequestException, ValueError, KeyError, TypeError) as exc:
            attempt['status'] = type(exc).__name__
        attempt['seconds'] = round(time.monotonic() - start, 3)
        report['attempts'].append(attempt)
        report['split_facts'] = consolidate(results)
        report['complete'] = len(results) == 5
        pending = state.with_suffix('.tmp')
        pending.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding='utf-8')
        pending.replace(state)
    review = folder / 'review.json'
    if report['complete'] and not review.exists():
        review.write_text(json.dumps({mode: dict(criteria=dict.fromkeys(grid, 'inconnu'),
            attribution='inconnu', hypotheses='inconnu', justification='')
            for mode in ('single', 'split')}, ensure_ascii=False, indent=2), encoding='utf-8')
    return state, report['complete']


def compare(folder):
    report = json.loads((folder / 'results.json').read_text(encoding='utf-8'))
    if not report['complete']:
        raise ValueError('Expérience incomplète')
    review = json.loads((folder / 'review.json').read_text(encoding='utf-8'))
    scores = {}
    for mode in ('single', 'split'):
        answers = review[mode]
        criteria = answers['criteria']
        if set(criteria) != set(report['context']['settings']['criteria']):
            raise ValueError('Grille de revue incompatible')
        verdicts = [*criteria.values(), answers['attribution'], answers['hypotheses']]
        if any(v not in ('étayé', 'contredit', 'inconnu', 'N/A') for v in verdicts):
            raise ValueError('Verdict inconnu')
        if 'contredit' in verdicts and not answers['justification'].strip():
            raise ValueError('Justification requise pour une contradiction')
        attempts = [a for a in report['attempts'] if (a['field'] == 'single') == (mode == 'single')]
        scores[mode] = dict(calls=len(attempts), seconds=sum(a['seconds'] for a in attempts),
            known_tokens=sum((a.get('input_tokens') or 0) + (a.get('output_tokens') or 0) for a in attempts),
            missing_usage=sum(a.get('output_tokens') is None or a.get('input_tokens') is None for a in attempts),
            evidence=sum(v == 'étayé' for v in criteria.values()),
            applicable=sum(v != 'N/A' for v in criteria.values()),
            unknown=sum(v == 'inconnu' for v in criteria.values()),
            contradictions=verdicts.count('contredit'), attribution=answers['attribution'],
            hypotheses=answers['hypotheses'])
    return scores


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--settings', type=Path, default=Path('config/rubriques.yaml'))
    parser.add_argument('--model')
    mode = parser.add_mutually_exclusive_group(required=True)
    mode.add_argument('--execute', action='store_true')
    mode.add_argument('--review', action='store_true')
    args = parser.parse_args()
    if args.review:
        try:
            print(json.dumps(compare(args.pdf), ensure_ascii=False, indent=2))
            return 0
        except (OSError, KeyError, ValueError, TypeError) as exc:
            parser.error(str(exc))
    if not args.model:
        parser.error('--model requis pour une génération')
    with requests.Session() as session:
        session.trust_env = False
        try:
            path, complete = run(args.pdf, yaml.safe_load(args.settings.read_text(encoding='utf-8')),
                                 args.model, session)
        except (OSError, KeyError, ValueError, TypeError, yaml.YAMLError) as exc:
            parser.error(str(exc))
        print(path)
        return int(not complete)


if __name__ == '__main__':
    raise SystemExit(main())
