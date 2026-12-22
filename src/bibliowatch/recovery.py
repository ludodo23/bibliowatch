"""Récupération bornée des analyses scientifiques, sans fabriquer de preuve."""
import json
import re
from .scientific import ANALYSIS_FIELDS, verified_analysis


def repair(text):
    """Enlever uniquement les virgules finales hors des chaînes JSON."""
    tokens = re.compile(r'"(?:[^"\\]|\\.)*"|,(?=\s*[}\]])')
    return tokens.sub(lambda m: '' if m[0] == ',' else m[0], text)


def recover(raw, source, passages):
    if not isinstance(raw, str):
        raise ValueError('Analyse : réponse non textuelle')
    text = raw.strip().removeprefix('```json').removeprefix('```').removesuffix('```').strip()
    fixed = repair(text)
    reasons = ['virgule finale'] if fixed != text else []
    try:
        record = verified_analysis(fixed, source, passages)
    except ValueError as exc:
        if isinstance(exc.__cause__, json.JSONDecodeError) or 'aucune affirmation' in str(exc):
            raise
        # Une erreur de forme ne peut pas faire accepter une référence invalide.
        if 'dupliquée' in str(exc):
            raise
        obj = json.loads(fixed)
        if not isinstance(obj, dict) or set(obj) - {*ANALYSIS_FIELDS, 'pistes'}:
            raise
        clean = {}
        for field in ANALYSIS_FIELDS:
            entries = obj.get(field, [])
            if not isinstance(entries, list):
                entries = [entries]
            clean[field] = []
            for entry in entries:
                try:
                    verified_analysis(json.dumps({field: [entry]}), source, passages)
                except ValueError as error:
                    kind = 'preuve' if 'aucune affirmation' in str(error) else 'structure'
                    reasons.append(f'{field} : {kind}')
                else:
                    clean[field].append(entry)
        if not any(clean.values()):
            raise
        if isinstance(obj.get('pistes', []), list):
            clean['pistes'] = obj.get('pistes', [])
        else:
            reasons.append('pistes : structure')
        record = verified_analysis(json.dumps(clean), source, passages)
    for key in ('citations_rejetees', 'attributions_rejetees', 'pistes_rejetees'):
        if record.get(key):
            reasons.append(f'{key} ({record[key]})')
    if reasons:
        record.update(status='partial', recovery_reasons=reasons)
    return record


def analyze(llm, instruction, payload, source, passages):
    raw = llm.ask(instruction, payload)
    try:
        return recover(raw, source, passages)
    except ValueError as exc:
        if 'aucune affirmation' in str(exc) or llm.calls >= llm.limit:
            raise
        # L'appel repasse par les limites et la comptabilité normales.
        retry = dict(payload, format_correction='JSON invalide ou schéma incorrect. '
                     'Respecter strictement les types, sans ajouter de preuve.')
        record = recover(llm.ask(instruction, retry), source, passages)
        record['retried'] = True
        return record
