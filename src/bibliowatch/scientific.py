"""Schéma d'analyse et rendu Logseq côté Python.

La présence littérale d'une citation vérifie sa provenance, pas la qualité
de son interprétation scientifique.
"""
import json
import re

ANALYSIS_INSTRUCTION = (
    "Tu analyses une publication CFD/PIML à partir d'extraits PDF partiels et paginés. "
    "Réponds uniquement en JSON français selon le format "
    '{"objectif": [], "methode": [], "resultats": [], "limites": [], "pistes": []}. '
    'Pour objectif, methode et resultats, chaque fait est un objet '
    '{"affirmation": "phrase courte", "passage_id": "P1"}. '
    'Pour limites, chaque fait doit en plus contenir "cible" (une des valeurs '
    '"modele", "comparateurs", "protocole") et "indice_cible" (un bout de texte '
    'LITTÉRAL du même passage, 8 caractères minimum, nommant le sujet concerné). '
    'PISTES : toujours une liste de chaînes JSON, par exemple '
    '["Explorer le transfert vers RANS."], jamais une liste d\'objets. '
    "N'utilise que les identifiants P... présents et dont le passage JUSTIFIE "
    "directement la phrase. Une référence de passage ne dispense pas de "
    "vérifier le sens de ce passage. Ne copie pas les extraits. "
    "OBJECTIF : la contribution spécifique des auteurs, PAS une définition "
    "générale de LES/RANS. METHODE : données, modèles, inférence et validation "
    "réellement décrits ; ne laisse vide que si l'extrait est insuffisant. "
    "RESULTATS : lorsque les passages le permettent, rapporter d'abord la "
    "contribution évaluée et les comparaisons de performance : référence, "
    "cas d'essai, métrique et direction du résultat. Si seul un constat "
    "structurel est disponible, le décrire comme tel, sans inventer de gain. "
    "Limiter chaque affirmation au périmètre réellement évalué ; pas de "
    "chiffres inventés. Distinguer une amélioration LES démontrée d'une "
    "ressemblance structurelle avec RANS : cette ressemblance ne constitue "
    "pas une validation RANS ni une amélioration en CFD pariétale. "
    "LIMITES : n'en proposer que si une faiblesse, une restriction ou "
    "une réserve est réellement formulée dans le passage. Il ne suffit pas "
    "qu'un passage décrive une comparaison, un benchmark ou une différence. "
    "Pour chaque limite, désigner son sujet dans indice_cible : un fragment "
    "exact du texte fourni. cible=modele UNIQUEMENT quand la citation "
    "attribue explicitement la limite au nouveau modèle ; "
    "cible=comparateurs pour les autres modèles ; "
    "cible=protocole pour une restriction de l'évaluation. "
    "Exemple : une difficulté générale de backscatter pour les modèles LES "
    "ne démontre pas une défaillance propre du nouveau modèle. "
    "Une comparaison avec sept architectures n'est pas automatiquement une "
    "limite, pas plus qu'une liste de benchmarks ne prouve l'absence de "
    "validation RANS. Si la cible ou la limitation est ambiguë, retourne "
    "limites=[] : abstention préférable à une attribution inventée. "
    "L'absence d'une information dans les extraits n'est pas une limitation "
    "documentée de l'étude complète. "
    "PISTES : séparer strictement hypothèses LES vers "
    "RANS/paroi des résultats démontrés, sans répéter une méthode déjà réalisée. "
    "Utilise la terminologie LES, contraintes sous-maille, DNS, a priori, "
    "a posteriori, RANS sans traductions approximatives. "
    "Ne fabrique ni citation, ni page, ni niveau de preuve clinique."
)
BW006_ANALYSIS_INSTRUCTION = ANALYSIS_INSTRUCTION + (
    " GRILLE BW006 : avant de répondre, parcourir tous les passages et inventorier "
    "les faits distincts disponibles pour chaque rubrique. Ne pas se limiter à un "
    "fait par rubrique. Ne pas imposer de quota si les preuves manquent. "
    "METHODE : rechercher explicitement famille de fermeture, terme corrigé, "
    "données, variables d'entrée, géométries d'entraînement et de validation, "
    "Reynolds, solveur, maillage, y+, contraintes physiques et méthode d'inférence. "
    "RESULTATS : distinguer chaque modèle et son comparateur, validation a priori "
    "et a posteriori, grandeur prédite et terme corrigé. Restituer les valeurs "
    "numériques disponibles avec leur signification et leur périmètre. "
    "LIMITES : vérifier que le passage démontre la faiblesse du sujet nommé ; "
    "une équation isolée ou une difficulté générale ne suffit pas. Ne pas "
    "transformer une baisse de précision en absence de gain sans preuve. "
    "Si aucune limite n'est étayée, laisser la liste vide. "
    "Avant émission, vérifier chaque affirmation contre son passage exact, "
    "supprimer les doublons et les affirmations non étayées. Conserver les "
    "termes scientifiques usuels : énergie cinétique turbulente (TKE), "
    "extraction symbolique, simulation des grandes échelles (LES), "
    "contraintes sous-maille (SGS), gradients adjoints. "
    "Respecter strictement les types JSON demandés ; aucun commentaire hors JSON."
)

ANALYSIS_PROMPTS = {
    'baseline': ANALYSIS_INSTRUCTION,
    'bw006': BW006_ANALYSIS_INSTRUCTION,
}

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
LIMIT_TARGETS = ('modele', 'comparateurs', 'protocole')
LIMIT_TITLES = {
    'modele': 'Limites du modèle étudié',
    'comparateurs': 'Limites des modèles comparés',
    'protocole': "Limites du protocole d’évaluation",
}
LABELS = {'objectif': 'Objectif', 'methode': 'Méthode', 'resultats': 'Résultats rapportés',
          'limites': 'Limites documentées', 'pistes': 'Pistes de recherche',
          'convergences': 'Convergences', 'divergences': 'Divergences'}


def _parse(raw, fields, *, partial=False):
    """Normalisation conservatrice du JSON : aucune preuve n'est créée ici."""
    if not isinstance(raw, str):
        raise ValueError('Réponse LLM scientifique non textuelle')
    raw = raw.strip()
    fence = chr(96) * 3
    if raw.startswith(fence):
        raw = re.sub(r'^' + re.escape(fence) + r'(?:json)?\s*', '', raw, flags=re.I)
        raw = re.sub(r'\s*' + re.escape(fence) + r'$', '', raw)
    try:
        from .contracts import strict_object
        obj = json.loads(raw, object_pairs_hook=strict_object)
    except json.JSONDecodeError as error:
        raise ValueError('Réponse LLM scientifique : JSON invalide') from error
    if not isinstance(obj, dict):
        raise ValueError('Réponse LLM scientifique : objet JSON attendu')

    # Seules les analyses acceptent une rubrique absente ou un constat singleton.
    # L'absence de preuve valide reste bloquante dans verified_analysis.
    if partial:
        present = [field for field in fields if field in obj]
        if not present:
            keys = ', '.join(sorted(str(key)[:40] for key in obj)[:10])
            raise ValueError('Réponse LLM scientifique : aucune rubrique reconnue '
                             f'(clés reçues : {keys or "aucune"})')
        if obj.keys() - set(fields):
            raise ValueError('Analyse : rubrique inattendue')
        bad = []
        normalized = {}
        for field in fields:
            value = obj.get(field)
            if value is None:
                normalized[field] = []
            elif isinstance(value, list):
                normalized[field] = value
            elif isinstance(value, dict) and field != 'pistes':
                normalized[field] = [value]
            else:
                bad.append(f'{field}:{type(value).__name__}')
        if bad:
            raise ValueError('Réponse LLM scientifique : types de rubriques invalides '
                             '(' + ', '.join(bad) + ')')
        return normalized

    bad = [field for field in fields if field not in obj or not isinstance(obj[field], list)]
    if bad:
        raise ValueError('Réponse LLM scientifique : schéma de synthèse incomplet '
                         '(' + ', '.join(bad) + ')')
    return obj


def _safe(value):
    return re.sub(r'\s+', ' ', str(value)).replace('[[', '［［').replace(']]', '］］').strip()


def _page(source, quote):
    before = source.split(quote, 1)[0]
    hits = re.findall(r'\[Page (\d+)\]', before)
    return hits[-1] if hits else None


def source_passages(source, max_chars=440):
    """Découper le texte source en morceaux citables sans en modifier les caractères.

    Chaque passage conserve une sous-chaîne exacte du texte extrait du PDF.
    """
    if not isinstance(source, str):
        raise ValueError('Texte source non disponible')
    parts = []
    position = 0
    while position < len(source):
        limit = min(position + max_chars, len(source))
        stop = limit
        # Préférer une fin de phrase ; conserver la chaîne source inchangée.
        if limit < len(source):
            sentence_break = list(re.finditer(r'[.!?][ \n]+(?=[A-ZÀ-Ü])',
                                              source[position + max_chars // 2:limit]))
            if sentence_break:
                stop = position + max_chars // 2 + sentence_break[-1].end()
            else:
                boundary = max(source.rfind(' ', position + max_chars // 2, limit),
                               source.rfind('\n', position + max_chars // 2, limit))
                if boundary > position:
                    stop = boundary + 1
        # Ne jamais citer ensemble deux morceaux issus de pages différentes.
        next_page = source.find('[Page ', position + 1, stop)
        if next_page != -1:
            stop = next_page
        segment = source[position:stop]
        if segment.strip():
            before = source[:position]
            marks = re.findall(r'\[Page (\d+)\]', before + segment)
            parts.append({
                'id': f'P{len(parts) + 1}',
                'texte': segment,
                'page': marks[-1] if marks else None,
            })
        position = stop
    return parts


def verified_analysis(raw, source, passages=None):
    """N'accepter que des preuves appartenant à des extraits réellement transmis.

    Un identifiant exact fournit la provenance du passage; il ne constitue PAS
    une vérification sémantique de l'interprétation par le modèle.
    Les anciennes réponses avec citation littérale restent prises en charge
    seulement si aucun catalogue de passages n'est fourni.
    """
    obj = _parse(raw, (*ANALYSIS_FIELDS, 'pistes'), partial=True)
    from .contracts import ArticleAnalysis, Limitation, validate
    # Compatibilité V1 : compter les hypothèses et cibles mal typées,
    # sans les intégrer au contrat strict ni perdre les faits valides.
    valid_limits = []
    for entry in obj['limites']:
        try:
            Limitation.model_validate(entry)
        except ValueError:
            continue
        valid_limits.append(entry)
    valid_ideas = [x for x in obj['pistes'] if isinstance(x, str) and x.strip()]
    validate(ArticleAnalysis, {**obj, 'limites': valid_limits, 'pistes': valid_ideas},
             'Analyse : schéma invalide')
    invalid_limits = len(obj['limites']) - len(valid_limits)
    obj['limites'] = valid_limits
    result = {field: [] for field in (*ANALYSIS_FIELDS, 'pistes')}
    catalog = {item['id']: item for item in passages} if passages is not None else None
    rejected = 0
    rejected_targets = invalid_limits
    for field in ANALYSIS_FIELDS:
        for entry in obj[field]:
            if not isinstance(entry, dict):
                raise ValueError('Analyse : entrée non structurée')
            claim = entry.get('affirmation')
            if not isinstance(claim, str) or not claim.strip():
                raise ValueError('Analyse : affirmation invalide')
            if catalog is not None:
                passage_id = entry.get('passage_id')
                if not isinstance(passage_id, str) or passage_id not in catalog:
                    rejected += 1
                    continue
                segment = catalog[passage_id]
                quote = re.sub(r'^\[Page \d+\]\s*', '', segment['texte'].strip()).strip()
                if len(quote) < 12:
                    rejected += 1
                    continue
                page = segment['page']
            else:
                quote = entry.get('citation')
                if not isinstance(quote, str) or len(quote.strip()) < 12 or quote.strip() not in source:
                    rejected += 1
                    continue
                quote = quote.strip()
                page = _page(source, quote)
            proof = {'affirmation': _safe(claim),
                     'citation': _safe(quote[:400]), 'page': page}
            if field == 'limites':
                target = entry.get('cible')
                hint = entry.get('indice_cible')
                # Les limitations mal attribuées ne deviennent jamais
                # des constats simplement parce que passage_id existe.
                if (target not in LIMIT_TARGETS
                        or not isinstance(hint, str)
                        or len(hint.strip()) < 8
                        or hint.strip().casefold() not in quote.casefold()):
                    rejected_targets += 1
                    continue
                proof['cible'] = target
            result[field].append(proof)
    rejected_ideas = 0
    for idea in obj['pistes']:
        # Les pistes sont des hypothèses, pas des constats factuels.
        # Une forme erronée ne doit pas faire perdre les faits sourcés ;
        # ne jamais convertir silencieusement un dict en chaîne.
        if not isinstance(idea, str) or not idea.strip():
            rejected_ideas += 1
            continue
        result['pistes'].append(_safe(idea))
    if not any(result[field] for field in ANALYSIS_FIELDS):
        raise ValueError(f'Analyse : aucune affirmation étayée par la source fournie '
                         f'({rejected} preuve(s) rejetée(s) ; pas de nouvel appel LLM)')
    result['citations_rejetees'] = rejected
    result['attributions_rejetees'] = rejected_targets
    result['pistes_rejetees'] = rejected_ideas
    return result


def _notice(basis):
    if 'tronqué' in basis or 'partiel' in basis.lower() or 'abstract' in basis.lower():
        return ('Analyse partielle : une information non mentionnée dans cet '
                'extrait peut être présente dans l’article complet.')
    return ('Analyse basée sur le texte extrait ; vérifier les interprétations '
            'dans la publication originale.')


def render_article(title, doi, zotero_key, basis, record):
    lines = ['type:: article-scientifique', '',
             f'- **Titre** : {_safe(title)}', f'- **DOI** : {_safe(doi) if doi else "non disponible"}',
             f'- **Zotero** : zotero://select/library/items/{zotero_key}',
             f'- **Source** : {_safe(basis)}', f'- **Prudence** : {_notice(basis)}',
             '- **Provenance** : références de passages retrouvées dans le texte fourni ; '
             'leur interprétation scientifique reste à vérifier.']
    for field in ('objectif', 'methode', 'resultats'):
        lines.append(f'- **{LABELS[field]}**')
        if not record[field]:
            lines.append('  - Aucun constat étayé par un extrait source.')
        for entry in record[field]:
            where = f'page {entry["page"]}' if entry['page'] else 'extrait source'
            lines.append(f'  - {_safe(entry["affirmation"])}')
            lines.append(f'    - Citation ({where}) : « {_safe(entry["citation"])} »')
    for target in LIMIT_TARGETS:
        lines.append(f'- **{LIMIT_TITLES[target]}**')
        entries = [item for item in record['limites'] if item.get('cible') == target]
        if not entries:
            lines.append('  - Aucune limite directement attribuée dans les extraits transmis.')
        for entry in entries:
            where = f'page {entry["page"]}' if entry['page'] else 'extrait source'
            lines.append(f'  - {_safe(entry["affirmation"])}')
            lines.append(f'    - Citation ({where}) : « {_safe(entry["citation"])} »')
    lines.append('- **Points non vérifiables avec les extraits disponibles**')
    lines.append('  - Les extraits sont partiels ; une absence de preuve ne démontre '
                 'pas une absence de validation ou de résultat dans l’article complet.')
    if record.get('attributions_rejetees', 0):
        lines.append(f'  - {record["attributions_rejetees"]} limitation(s) '
                     'non retenue(s), faute d’indice littéral permettant '
                     'd’identifier leur cible dans le passage.')
    lines.append('- **Pistes de recherche (hypothèses)**')
    if not record['pistes']:
        lines.append('  - Aucune piste proposée.')
    for item in record['pistes']:
        lines.append(f'  - {_safe(item)}')
    if record['citations_rejetees']:
        lines.append(f'- **Provenance** : {record["citations_rejetees"]} '
                     'affirmation(s) écartée(s), référence de passage absente du texte transmis.')
    if record.get('pistes_rejetees', 0):
        lines.append(f'- **Contrôle des pistes** : {record["pistes_rejetees"]} '
                     'piste(s) ignorée(s) : format non textuel ou vide.')
    return '\n'.join(lines) + '\n'


def parse_digest(raw, notes):
    obj = _parse(raw, DIGEST_FIELDS)
    from .contracts import WeeklyReview, validate
    validate(WeeklyReview, obj, 'Synthèse : schéma ou identifiant invalide')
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
