"""Sorties scientifiques structurées, citations vérifiables et rendu Logseq."""
import json
import re


class ScientificOutputError(ValueError):
    """Réponse scientifique invalide : ne pas publier une fiche non vérifiable."""


ANALYSIS_INSTRUCTION = """Analyse scientifique CFD, en français. Réponds UNIQUEMENT
avec JSON comprenant objective, methods, results, limitations et research_directions.
Les quatre premiers champs sont des listes de
{"statement": "affirmation", "quote": "citation exacte", "page": 1}.
Chaque affirmation doit citer un passage EXACT du texte fourni. Le champ page
doit contenir le numéro [Page N] réel, ou null pour un simple abstract.
Omettre tout élément ne disposant pas d'une citation exacte.
research_directions est une liste de chaînes présentant des HYPOTHÈSES,
pas des résultats établis. Ne donne pas de niveaux de preuve arbitraires ;
pour CFD, étudie les validations a priori/a posteriori, DNS/LES/RANS,
quantification, généralisation, reproductibilité seulement si sourcées.
Si le texte est tronqué, ne conclus pas qu'une information est absente
de l'article complet. Retourne exclusivement le JSON."""
DIGEST_INSTRUCTION = """Synthétise ces PLUSIEURS fiches scientifiques sans extrapoler.
Retourne uniquement un JSON avec convergences, divergences, limites et pistes.
Chaque champ est une liste de {"text": "constat", "article_ids": ["id"]}.
Utilise UNIQUEMENT les id fournis ; pour une convergence, cite au moins deux
articles. Distingue clairement information absente des extraits et limite
démontrée par les articles. Les pistes sont des hypothèses."""


def parse_json(raw):
    if not isinstance(raw, str):
        raise ScientificOutputError('Réponse non textuelle')
    clean = raw.strip()
    fence = chr(96) * 3
    if clean.startswith(fence):
        clean = re.sub(r'^' + fence + r'(?:json)?\s*', '', clean, flags=re.I)
        clean = re.sub(r'\s*' + fence + r'$', '', clean)
    try:
        value = json.loads(clean)
    except ValueError as exc:
        raise ScientificOutputError('JSON scientifique invalide') from exc
    if not isinstance(value, dict):
        raise ScientificOutputError('Objet JSON scientifique attendu')
    return value


def plain(value, limit=1200):
    if not isinstance(value, str) or not value.strip() or len(value) > limit:
        raise ScientificOutputError('Champ scientifique vide ou trop long')
    return ' '.join(value.split()).replace('\n', ' ')


def source_pages(text, basis):
    if basis.startswith('texte intégral'):
        markers = list(re.finditer(r'\[Page (\d+)\]\s*', text))
        return {int(m.group(1)): text[m.end():markers[i + 1].start()
                                     if i + 1 < len(markers) else len(text)]
                for i, m in enumerate(markers)}
    return {None: text}


def validate_analysis(raw, source, basis):
    obj = parse_json(raw)
    fields = ('objective', 'methods', 'results', 'limitations', 'research_directions')
    if set(obj) != set(fields):
        raise ScientificOutputError('Schéma de fiche invalide')
    pages = source_pages(source, basis)
    validated = {}
    for field in fields[:4]:
        entries = obj[field]
        if not isinstance(entries, list) or len(entries) > 10:
            raise ScientificOutputError('Liste scientifique invalide : ' + field)
        validated[field] = []
        for entry in entries:
            if not isinstance(entry, dict) or set(entry) != {'statement', 'quote', 'page'}:
                raise ScientificOutputError('Citation structurée obligatoire : ' + field)
            page = entry['page']
            quote = plain(entry['quote'], 400)
            if (page not in pages or (page is not None and type(page) is not int)
                    or ' '.join(quote.split()).casefold() not in
                    ' '.join(pages[page].split()).casefold()):
                raise ScientificOutputError('Citation ou page absente de l’extrait : ' + field)
            validated[field].append({'statement': plain(entry['statement']),
                                     'quote': quote, 'page': page})
    directions = obj['research_directions']
    if not isinstance(directions, list) or len(directions) > 6:
        raise ScientificOutputError('Pistes de recherche invalides')
    validated['research_directions'] = [plain(item) for item in directions]
    if not any(validated[field] for field in fields[:3]):
        raise ScientificOutputError('Aucune affirmation sourcée')
    return validated


def stored_analysis(value):
    """Les textes libres des anciens runs sont toujours lisibles."""
    if isinstance(value, dict) and 'objective' in value:
        return value
    if isinstance(value, str):
        try:
            candidate = json.loads(value)
            if isinstance(candidate, dict) and 'objective' in candidate:
                return candidate
        except ValueError:
            pass
    return None


def render_article(paper, key, basis, score, analysis):
    lines = [
        'type:: article-scientifique',
        'analyse-version:: 2',
        '',
        '- ' + plain(paper.title),
        '  - DOI : ' + (paper.doi or 'non renseigné'),
        '  - Zotero : zotero://select/library/items/' + key,
        '  - Score thématique : ' + str(score) + '/100',
        '  - Source analysée : ' + basis,
        '  - **Périmètre** : seules les informations de la source transmise au modèle sont évaluées.',
    ]
    if 'tronqué' in basis or basis.startswith('abstract'):
        lines.append('  - **Attention : analyse partielle.** Non documenté dans '
                     'l’extrait ne signifie pas absent de l’article complet.')
    for field, heading in (('objective', 'Objectif'), ('methods', 'Méthodes'),
                           ('results', 'Résultats rapportés'), ('limitations', 'Limites documentées')):
        lines.append('- **' + heading + '**')
        if not analysis[field]:
            lines.append('  - Non documenté dans l’extrait.')
        for item in analysis[field]:
            position = 'p. ' + str(item['page']) if item['page'] is not None else 'résumé'
            lines.append('  - ' + item['statement'] + ' — Preuve (' +
                         position + ') : « ' + item['quote'] + ' »')
    lines.append('- **Pistes de recherche — hypothèses, non résultats établis**')
    for item in analysis['research_directions']:
        lines.append('  - ' + item)
    lines.append('- **Validation CFD à vérifier**')
    lines.append('  - A priori/a posteriori, DNS/LES/RANS, métriques, coût, '
                 'généralisation et reproductibilité, selon les éléments du texte complet.')
    return '\n'.join(lines) + '\n'


def validate_digest(raw, notes):
    value = parse_json(raw)
    fields = ('convergences', 'divergences', 'limites', 'pistes')
    if set(value) != set(fields):
        raise ScientificOutputError('Schéma de synthèse invalide')
    allowed = {n['id'] for n in notes}
    validated = {}
    for field in fields:
        entries = value[field]
        if not isinstance(entries, list) or len(entries) > 12:
            raise ScientificOutputError('Liste de synthèse invalide')
        validated[field] = []
        for item in entries:
            if not isinstance(item, dict) or set(item) != {'text', 'article_ids'}:
                raise ScientificOutputError('Références de synthèse invalides')
            ids = item['article_ids']
            if (not isinstance(ids, list) or not ids or any(not isinstance(i, str) for i in ids)
                    or len(ids) != len(set(ids)) or not set(ids) <= allowed
                    or (field == 'convergences' and len(ids) < 2)):
                raise ScientificOutputError('Synthèse : références non vérifiables')
            validated[field].append({'text': plain(item['text']), 'article_ids': ids})
    return validated


def render_digest(topic, notes, digest=None):
    lines = ['- Thème : ' + plain(topic), '- Articles analysés : ' + str(len(notes))]
    if not notes:
        return '\n'.join(lines + ['- Aucune publication analysée dans cette exécution.']) + '\n'
    if len(notes) == 1:
        note = notes[0]
        lines.extend(['- **Synthèse individuelle — un seul article**',
                      '  - [[' + note['id'] + ']] — ' + plain(note['title'])])
        if 'tronqué' in note.get('basis', ''):
            lines.append('  - Source partielle : le texte PDF disponible est tronqué.')
        data = stored_analysis(note.get('analysis'))
        if data:
            for field, heading in (('objective', 'Objectif'), ('results', 'Résultats rapportés'),
                                   ('limitations', 'Limites documentées')):
                lines.append('  - **' + heading + '**')
                for item in data.get(field, []):
                    lines.append('    - ' + item['statement'])
            lines.append('  - **Pistes de recherche (hypothèses)**')
            for item in data.get('research_directions', []):
                lines.append('    - ' + item)
        else:
            lines.append('  - Fiche historique en texte libre : consulter l’article ; '
                         'aucune nouvelle conclusion scientifique n’est produite.')
        lines.append('  - Pas de comparaison inter-articles avec une seule étude.')
    else:
        if digest is None:
            raise ScientificOutputError('Synthèse transversale manquante')
        lines.append('- **Synthèse transversale — plusieurs articles**')
        for field, heading in (('convergences', 'Convergences'),
                               ('divergences', 'Divergences'),
                               ('limites', 'Limites et lacunes'),
                               ('pistes', 'Pistes de recherche')):
            lines.append('  - **' + heading + '**')
            for item in digest[field]:
                links = ', '.join('[[' + ref + ']]' for ref in item['article_ids'])
                lines.append('    - ' + item['text'] + ' — Sources : ' + links)
        lines.append('  - Ces interprétations doivent être vérifiées dans les articles complets.')
        lines.append('  - **Références**')
        for note in notes:
            lines.append('    - [[' + note['id'] + ']] — ' + plain(note['title']))
    return '\n'.join(lines) + '\n'
