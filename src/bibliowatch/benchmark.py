"""Recette scientifique locale via l'API native d'Ollama."""
import argparse
import hashlib
import json
import sys
import time
from datetime import datetime, timezone
from pathlib import Path

import requests

from .experiment_options import ANALYSIS_PROMPTS, EXTRACTORS, analysis_payload
from .scientific import (ANALYSIS_FIELDS, render_article,
                         source_passages, verified_analysis)
from .services import chat_messages

API = 'http://127.0.0.1:11434/api/'
OPTIONS = dict(num_ctx=8192, num_predict=2048, temperature=0.2)


def digest(text):
    return hashlib.sha256(text.encode()).hexdigest()


def local_model(session, name):
    response = session.get(API + 'tags', timeout=5, allow_redirects=False)
    response.raise_for_status()
    for model in response.json()['models']:
        if model['name'] == name and not model.get('remote_host') and 'cloud' not in name:
            return model['digest']
    raise ValueError(f'Modèle local absent : {name}. Vérifier ollama list.')


def trial(session, model, messages, text, passages, title, basis, destination):
    started = time.monotonic()
    row = {}
    try:
        response = session.post(API + 'chat', timeout=(5, 600), allow_redirects=False,
                                json=dict(model=model, messages=messages, stream=False,
                                          options=OPTIONS))
        response.raise_for_status()
        data = response.json()
        row.update(prompt_tokens=data.get('prompt_eval_count'),
                   completion_tokens=data.get('eval_count'),
                   finish_reason=data.get('done_reason'))
        if data.get('done_reason') == 'length':
            row['status'] = 'truncated'
        elif data.get('done') is not True:
            row['status'] = 'incomplete'
        else:
            raw = data['message']['content']
            try:
                record = verified_analysis(raw, text, passages)
            except ValueError as exc:
                if isinstance(exc.__cause__, json.JSONDecodeError):
                    row['status'] = 'invalid_json'
                elif 'aucune affirmation étayée' in str(exc):
                    row['status'] = 'no_evidence'
                else:
                    row['status'] = 'invalid_schema'
            else:
                note = render_article(title, '', 'non-renseigne', basis, record)
                destination.write_text(note, encoding='utf-8')
                row.update(status='ok', note=destination.name,
                           counts={key: len(record[key]) for key in ANALYSIS_FIELDS},
                           rejected={key: record[key] for key in
                                     ('citations_rejetees', 'attributions_rejetees', 'pistes_rejetees')})
    except requests.RequestException as exc:
        row['status'] = type(exc).__name__
    except (KeyError, TypeError, AttributeError):
        row['status'] = 'invalid_response'
    row['seconds'] = round(time.monotonic() - started, 3)
    return row


def save_report(folder, report):
    trials = report['trials']
    report['successes'] = sum(t['status'] == 'ok' for t in trials)
    (folder / 'rapport.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    lines = ['# Recette Ollama', '', f"Modèle `{report['model']}` · Profil `{report['profile']}` · Consigne `{report['analysis_prompt']}`",
             '', f"Fiches générées avec au moins une référence valide : {report['successes']}/{len(trials)}",
             '', '| Caractères max. | Essai | État | Secondes | Tokens entrée / sortie | Fiche |',
             '|---:|---:|---|---:|---|---|']
    for t in trials:
        link = f"[Lire]({t['note']})" if 'note' in t else '—'
        lines.append(f"| {t['budget']} | {t['repeat']} | {t['status']} | {t['seconds']} | "
                     f"{t.get('prompt_tokens') or '—'} / {t.get('completion_tokens') or '—'} | {link} |")
    lines += ['', '## Relecture scientifique', '',
              'Pour chaque fiche, vérifier les chiffres et le sens des comparaisons dans le PDF. '
              'Contrôler le solveur, le maillage, la valeur de y+ et la cible des limites. '
              'Distinguer validation LES et extrapolation RANS. Une citation peut être mal interprétée.']
    (folder / 'rapport.md').write_text('\n'.join(lines) + '\n', encoding='utf-8')


def run(args, session, *, destination=None, alias=None):
    with args.pdf.open('rb') as pdf:
        pdf_hash = hashlib.file_digest(pdf, 'sha256').hexdigest()
    model_hash = local_model(session, args.model)
    folder = destination or Path('output/benchmark') / datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    folder.mkdir(parents=True)
    print(folder, flush=True)
    instruction = ANALYSIS_PROMPTS[args.analysis_prompt]
    report = dict(analysis_prompt=args.analysis_prompt, model=alias or args.model, model_digest=model_hash, pdf_sha256=pdf_hash,
                  profile=args.profile, options=OPTIONS, prompt_sha256=digest(instruction),
                  budgets=args.budgets, repeats=args.repeat, trials=[])
    for budget in args.budgets:
        try:
            text, basis = EXTRACTORS[args.profile](args.pdf, budget)
            if len(text) > budget:
                raise ValueError('Budget dépassé')
        except ValueError:
            report['trials'].append(dict(budget=budget, repeat=0, status='extraction_error', seconds=0))
            save_report(folder, report)
            continue
        passages = source_passages(text)
        messages = chat_messages(instruction, analysis_payload(args.title, basis, passages))
        for index in range(1, args.repeat + 1):
            row = trial(session, args.model, messages, text, passages, args.title, basis,
                        folder / f'fiche-{budget}-{index}.md')
            row.update(budget=budget, repeat=index, selected_chars=len(text),
                       text_sha256=digest(text), messages_sha256=digest(json.dumps(messages)))
            report['trials'].append(row)
            save_report(folder, report)
            print(budget, index, row['status'], flush=True)
    return int(report['successes'] != len(args.budgets) * args.repeat)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('pdf', type=Path)
    parser.add_argument('--title', default='Article local')
    parser.add_argument('--model', default='qwen2.5:7b')
    parser.add_argument('--analysis-prompt', choices=ANALYSIS_PROMPTS, default='baseline')
    parser.add_argument('--profile', choices=EXTRACTORS, default='baseline')
    parser.add_argument('--budgets', type=int, nargs='+', default=[3000],
                        choices=[3000, 5000, 7500, 10000])
    parser.add_argument('--repeat', type=int, choices=[1, 2, 3], default=1)
    args = parser.parse_args(argv)
    if len(set(args.budgets)) != len(args.budgets):
        parser.error('Budgets dupliqués')
    with requests.Session() as session:
        session.trust_env = False
        try:
            return run(args, session)
        except requests.RequestException:
            print('Ollama indisponible sur 127.0.0.1:11434. Vérifier ollama list.', file=sys.stderr)
        except (OSError, ValueError, RuntimeError) as exc:
            print(f'Recette impossible : {exc}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    raise SystemExit(main())
