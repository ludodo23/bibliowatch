"""Schéma d'analyse et rendu Logseq côté Python.

La présence littérale d'une citation vérifie sa provenance, pas la qualité
de son interprétation scientifique.
"""
import json
import re

ANALYSIS_INSTRUCTION = (
    "Analyse l'extrait uniquement et réponds en JSON, sans Markdown. "
    'Clés obligatoires : "objectif", "methode", "resultats", "limites", "pistes". '
    "Les quatre premières clés contiennent chacune une liste d'objets "
    '{"affirmation": "phrase", "citation": "identifiant P001 du passage justificatif"}. '
    '"pistes" est une liste de propositions de recherche (chaînes). '
    "N'affirme jamais l'absence d'une information dans l'article entier quand "
    "le texte est un extrait tronqué. Toute affirmation factuelle doit porter "
    "un identifiant de passage fourni (ex. P001) ; n'invente aucun identifiant. "
    "Pas de classification générique de niveau de preuve, ni randomisation "
    "clinique, ni citation ou page inventée. Distingue faits et hypothèses."
)
DIGEST_INSTRUCTION = (
    "Compare uniquement les informations vérifiées des fiches fournies, "
    "sans extrapoler au-delà des extraits. JSON uniquement, sans Markdown : "
    'clés "convergences", "divergences", "limites", "pistes" ; '
    "chaque clé est une liste d'objets "
    '{"affirmation": "phrase concise", "articles": ["identifiant de fiche"]}. '
    "Cite uniquement les identifiants exactement fournis, au moins un. "
    "Les pistes sont des hypothèses et non des résultats démontrés. "
    "N'invente aucun chiffre, référence ni absence de données."
)
ANALYSIS_FIELDS = ('objectif', 'methode', 'resultats', 'limites')
DIGEST_FIELDS = ('convergences', 'divergences', 'limites', 'pistes')
LABELS = {'objectif': 'Objectif', 'methode': 'Méthode', 'resultats': 'Résultats rapportés',
          'limites': 'Limites documentées', 'pistes': 'Pistes de recherche',
          'convergences': 'Convergences', 'divergences': 'Divergences'}


def _parse(raw, fields):
    if not isinstance(raw, str):
        raise ValueError('Réponse LLM scientifique non textuelle')
    raw = raw.strip()
    fence = chr(96) * 3
    if raw.startswith(fence):
        raw = re.sub(r'^' + re.escape(fence) + r'(?:json)?\s*', '', raw, flags=re.I)
        raw = re.sub(r'\s*' + re.escape(fence) + r'$', '', raw)
    try:
        obj = json.loads(raw)
    except json.JSONDecodeError as error:
        raise ValueError('Réponse LLM scientifique : JSON invalide') from error
    if not isinstance(obj, dict) or any(
        field not in obj or not isinstance(obj[field], list) for field in fields
    ):
        raise ValueError('Réponse LLM scientifique : schéma incomplet')
    return obj


def _safe(value):
    return re.sub(r'\s+', ' ', str(value)).replace('[[', '［［').replace(']]', '］］').strip()


def source_passages(source, max_chars=450):
    """Découper le texte en blocs repérés, sans demander au LLM de le recopier."""
    passages = []
    pos = 0
    while pos < len(source):
        end = min(len(source), pos + max_chars)
        if end < len(source):
            boundary = source.rfind(' ', pos + max_chars // 2, end)
            if boundary > pos:
                end = boundary + 1
        segment = source[pos:end]
        if segment.strip():
            passages.append({'id': f'P{len(passages) + 1:03d}',
                             'text': segment.strip(), 'offset': pos})
        pos = end
    return passages


def _page(source, quote):
    position = source.find(quote)
    if position < 0:
        return None
    # Une balise [Page N] peut être contenue dans le passage lui-même.
    hits = re.findall(r'\[Page (\d+)\]', source[:position + len(quote)])
    return hits[-1] if hits else None


def verified_analysis(raw, source):
    """Refuser les affirmations sans extrait littéralement retrouvé."""
    obj = _parse(raw, (*ANALYSIS_FIELDS, 'pistes'))
    result = {field: [] for field in (*ANALYSIS_FIELDS, 'pistes')}
    rejected = 0
    passages = source_passages(source)
    for field in ANALYSIS_FIELDS:
        for entry in obj[field]:
            if not isinstance(entry, dict):
                raise ValueError('Analyse : entrée non structurée')
            claim, quote = entry.get('affirmation'), entry.get('citation')
            if not isinstance(claim, str) or not claim.strip():
                raise ValueError('Analyse : affirmation invalide')
            if not isinstance(quote, str):
                rejected += 1
                continue
            quote = quote.strip()
            # Nouveau contrat : choisir un identifiant créé par Python.
            matching = next((p for p in passages if p['id'] == quote), None)
            if matching:
                excerpt = matching['text'][:350]
                page = _page(source[:matching['offset'] + len(matching['text'])], excerpt)
            else:
                # Compatibilité : citation littérale, avec normalisation des
                # seuls espaces / retours ligne (jamais de correspondance floue).
                parts = quote.split()
                found = (re.search(r'\s+'.join(re.escape(part) for part in parts), source)
                         if len(quote) >= 12 and parts else None)
                if not found:
                    rejected += 1
                    continue
                excerpt = found.group(0)[:350]
                page = _page(source, found.group(0))
            result[field].append({'affirmation': _safe(claim), 'citation': _safe(excerpt),
                                  'page': page})
    for idea in obj['pistes']:
        if not isinstance(idea, str):
            raise ValueError('Analyse : piste invalide')
        if idea.strip():
            result['pistes'].append(_safe(idea))
    if not any(result[field] for field in ANALYSIS_FIELDS):
        raise ValueError('Analyse : aucune affirmation étayée par la source fournie')
    result['citations_rejetees'] = rejected
    return result


def _notice(basis):
    if 'tronqué' in basis or 'abstract' in basis.lower():
        return ('Analyse partielle : une information non mentionnée dans cet '
                'extrait peut être présente dans l’article complet.')
    return ('Analyse basée sur le texte extrait ; vérifier les interprétations '
            'dans la publication originale.')


def render_article(title, doi, zotero_key, basis, record):
    lines = ['type:: article-scientifique', '',
             f'- **Titre** : {_safe(title)}', f'- **DOI** : {_safe(doi) if doi else "non disponible"}',
             f'- **Zotero** : zotero://select/library/items/{zotero_key}',
             f'- **Source** : {_safe(basis)}', f'- **Prudence** : {_notice(basis)}',
             '- **Provenance** : citations retrouvées dans le texte fourni ; '
             'leur interprétation scientifique reste à vérifier.']
    for field in ANALYSIS_FIELDS:
        lines.append(f'- **{LABELS[field]}**')
        if not record[field]:
            lines.append('  - Aucun constat étayé par un extrait source.')
        for entry in record[field]:
            where = f'page {entry["page"]}' if entry['page'] else 'extrait source'
            lines.append(f'  - {_safe(entry["affirmation"])}')
            lines.append(f'    - Citation ({where}) : « {_safe(entry["citation"])} »')
    lines.append('- **Pistes de recherche (hypothèses)**')
    if not record['pistes']:
        lines.append('  - Aucune piste proposée.')
    for item in record['pistes']:
        lines.append(f'  - {_safe(item)}')
    if record['citations_rejetees']:
        lines.append(f'- **Provenance** : {record["citations_rejetees"]} '
                     'affirmation(s) écartée(s), citation absente du texte transmis.')
    return '\n'.join(lines) + '\n'


def parse_digest(raw, notes):
    obj = _parse(raw, DIGEST_FIELDS)
    available = {note['id'] for note in notes}
    data = {field: [] for field in DIGEST_FIELDS}
    for field in DIGEST_FIELDS:
        for entry in obj[field]:
            if not isinstance(entry, dict) or not isinstance(entry.get('affirmation'), str):
                raise ValueError('Synthèse : affirmation invalide')
            ids = entry.get('articles')
            if not isinstance(ids, list) or not ids or any(
                not isinstance(item, str) or item not in available for item in ids
            ):
                raise ValueError('Synthèse : identifiant article absent ou inconnu')
            if entry['affirmation'].strip():
                data[field].append({'affirmation': _safe(entry['affirmation']),
                                    'articles': list(dict.fromkeys(ids))})
    return data


def render_digest(topic, notes, structured=None):
    """Rendu déterministe, y compris pour zéro ou un seul article."""
    lines = [f'- **Thème** : {_safe(topic)}', f'- **Articles analysés** : {len(notes)}']
    if not notes:
        lines.append('- Aucun article analysé lors de cette exécution.')
    elif len(notes) == 1:
        note = notes[0]
        lines.extend([
            '- **Synthèse individuelle — un seul article**',
            f'  - [[{note["id"]}]] — {_safe(note["title"])}',
            f'  - **Source** : {_safe(note.get("basis", "non précisée"))}',
            f'  - **Prudence** : {_notice(note.get("basis", ""))}',
            '  - Consulter la fiche liée pour les méthodes, résultats, limites et citations.',
            '  - Aucune convergence ou divergence entre études ne peut être établie.',
        ])
    else:
        if structured is None:
            raise ValueError('Synthèse multi-articles : schéma manquant')
        lines.extend(['- **Synthèse transversale**',
                      '  - Les comparaisons proposées par le LLM doivent être vérifiées dans les fiches.'])
        for field in DIGEST_FIELDS:
            lines.append(f'  - **{LABELS[field]}**')
            if not structured[field]:
                lines.append('    - Non établi à partir des fiches.')
            for entry in structured[field]:
                refs = ', '.join(f'[[{item}]]' for item in entry['articles'])
                lines.append(f'    - {_safe(entry["affirmation"])} — {refs}')
        lines.append('  - **Fiches sources**')
        for note in notes:
            lines.append(f'    - [[{note["id"]}]] — {_safe(note["title"])}')
    return '\n'.join(lines) + '\n'
