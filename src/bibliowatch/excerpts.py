"""Sélection locale et traçable des extraits scientifiques d'un PDF.

Ce module ne fait aucun appel réseau. Les extraits sont des morceaux textuels
du PDF (normalisés uniquement pour les espaces) ; les pages sont conservées.
La sélection de sections est heuristique, et ne remplace pas la lecture du PDF.
"""
import re
from pathlib import Path

# Les motifs repèrent des parties susceptibles d'apporter méthodes et résultats.
SECTIONS = {
    'objectif': re.compile(r'\b(abstract|introduction|objective|aim|purpose|motivation)\b', re.I),
    'methode': re.compile(
        r'\b(methods?|methodology|approach|model formulation|training|'
        r'implementation|regression|dataset|data-driven|equivarian|'
        r'inference|numerical setup|simulation setup|governing equations)\b', re.I),
    'resultats': re.compile(
        r'\b(results?|validation|benchmark|comparison|compared|'
        r'performance|a posteriori|a priori|prediction|evaluation|'
        r'accuracy|error|improvement)\b', re.I),
    'conclusion': re.compile(
        r'\b(conclusion|discussion|limitation|outlook|future work|'
        r'generalization|limitations)\b', re.I),
}
BOILERPLATE = re.compile(
    r'(published online by|doi\.org/|creative commons|'
    r'original article is properly cited|copyright|all rights reserved|'
    r'cambridge university press|terms of use|downloaded from)',
    re.I,
)


def _clean_block(block):
    """Retirer les lignes éditoriales évidentes, sans interpréter les résultats."""
    lines = [line.strip() for line in block.splitlines()]
    lines = [line for line in lines if line and not BOILERPLATE.search(line)]
    text = ' '.join(lines)
    return re.sub(r'\s+', ' ', text).strip()


def _split_sentences(text, target=360):
    """Produire des fragments proches de phrases, sans tronquer en plein mot."""
    sentences = re.split(r'(?<=[.!?])\s+(?=[A-ZÀ-Ü(])', text)
    chunks = []
    current = ''
    for sentence in sentences:
        if not sentence:
            continue
        if current and len(current) + len(sentence) + 1 > target:
            chunks.append(current)
            current = ''
        while len(sentence) > target:
            cut = sentence.rfind(' ', target // 2, target + 1)
            if cut < 1:
                cut = target
            if current:
                chunks.append(current)
                current = ''
            chunks.append(sentence[:cut].strip())
            sentence = sentence[cut:].strip()
        current = (current + ' ' + sentence).strip() if current else sentence
    if current:
        chunks.append(current)
    return [chunk for chunk in chunks if len(chunk) >= 30]


# Une mention générique de benchmark n'est pas équivalente à une comparaison
# de performance effectivement rapportée. Ce sont des indices lexicaux, pas
# une preuve : le LLM et la relecture humaine doivent garder les nuances.
OUTCOME = re.compile(
    r'\b(substantially improves?|outperforms?|improv(?:es|ed|ement)|'
    r'more accurate|accurate predictions?|lower errors?|reduc(?:es|ed|tion)|'
    r'predict(?:s|ion)?|fluxes|stresses|better agreement|'
    r'performance gains?|quantitative|relative error)\b', re.I,
)
COMPARISON = re.compile(
    r'\b(compared (?:to|with)|comparison (?:with|to)|relative to|'
    r'baseline|reference (?:models?|solutions?)|'
    r'conventional|existing|widely used|benchmark (?:models?|flows?))\b', re.I,
)
# Les analogies entre modèles ne sont pas un résultat de performance.
ANALOGY = re.compile(r'\b(similar to|resembles?|structurally|structure)\b', re.I)


def _result_priority(text):
    """Indice déterministe de pertinence, jamais un score de validité scientifique."""
    score = 5 * bool(OUTCOME.search(text)) + 3 * bool(COMPARISON.search(text))
    score += 1 * bool(SECTIONS['resultats'].search(text))
    if ANALOGY.search(text) and not OUTCOME.search(text):
        score -= 2
    return score


def _pick_fragments(candidates, max_chars):
    """Réserver méthode, résultat principal et autre résultat avant remplissage.

    La sélection reste bornée et respecte le texte source original nettoyé.
    La présence d'un résultat quantitatif est un indice, pas une validation.
    """
    if max_chars < 100:
        raise ValueError('max_text_chars doit être au moins 100')
    selected = []
    used = set()
    budget = max_chars

    def append(candidate):
        nonlocal budget
        index, page, text = candidate
        item = f'[Page {page}] {text}\n'
        if index in used or len(item) > budget:
            return False
        selected.append((index, item))
        used.add(index)
        budget -= len(item)
        return True

    def choose(section, *, outcomes=False):
        candidates_for_section = [
            c for c in candidates
            if c[0] not in used and SECTIONS[section].search(c[2])
        ]
        if outcomes:
            candidates_for_section.sort(
                key=lambda c: (-_result_priority(c[2]), c[0])
            )
        else:
            candidates_for_section.sort(
                key=lambda c: (c[1] > 2 if section == 'objectif' else False,
                               -len(SECTIONS[section].findall(c[2])), c[0])
            )
        for candidate in candidates_for_section:
            if append(candidate):
                return True
        return False

    # L'objectif et la méthode restent prioritaires, puis on réserve deux
    # constats de résultats si l'article le permet : un gain et une évaluation.
    choose('objectif')
    choose('methode')
    choose('resultats', outcomes=True)
    choose('conclusion')
    choose('resultats', outcomes=True)

    for candidate in candidates:
        append(candidate)
    return ''.join(item for _, item in sorted(selected))


def extract_scientific_pdf(path, max_chars):
    """Sélectionner des extraits de plusieurs pages du PDF déjà présent.

    Renvoie (texte transmis au modèle, base documentaire). Une exception est
    levée pour un PDF absent/inexploitable, sans retour silencieux à un abstract.
    """
    import pymupdf

    path = Path(path)
    if not path.is_file():
        raise FileNotFoundError(f'PDF local absent : {path.name}')
    candidates = []
    with pymupdf.open(path) as doc:
        for page_number, page in enumerate(doc, 1):
            blocks = page.get_text('blocks')
            for block in blocks:
                if len(block) < 5 or not isinstance(block[4], str):
                    continue
                text = _clean_block(block[4])
                if not text:
                    continue
                for chunk in _split_sentences(text):
                    candidates.append((len(candidates), page_number, chunk))

    if not candidates:
        raise ValueError('PDF local sans texte scientifique extractible')
    text = _pick_fragments(candidates, max_chars)
    if len(text.strip()) < 50:
        raise ValueError('PDF local : aucun extrait exploitable sous le budget configuré')
    return text, 'extraits PDF sélectionnés (partiels)'


# BW007: section headings, not incidental keywords in prose.
_HEADING = re.compile(r'^\s*(?:(?:\d+(?:\.\d+)*|[IVX]+|[A-Z])\.?\s+)?(abstract|introduction|methods?|methodology|model formulation|numerical (?:methods?|setup)|training|results?|validation|discussion|conclusions?|limitations|references|bibliography)\b', re.I)

def _bw007_role(line):
    if len(line.split()) > 14:
        return None
    match = _HEADING.match(line)
    if not match:
        return None
    word = match.group(1).lower()
    if word in ('references', 'bibliography'):
        return 'stop'
    if word in ('abstract', 'introduction'):
        return 'objectif'
    if word in ('discussion', 'conclusion', 'conclusions', 'limitations'):
        return 'conclusion'
    if word in ('result', 'results', 'validation'):
        return 'resultats'
    return 'methode'


def _pick_bw007(candidates, max_chars):
    """Candidates: (index, page, source text, section role)."""
    if max_chars < 100:
        raise ValueError('max_text_chars doit être au moins 100')
    selected = {}
    remaining = max_chars
    def take(items, quota):
        nonlocal remaining
        for index, page, chunk, role in items:
            item = f'[Page {page}] {chunk}\n'
            size = len(item)
            if index not in selected and size <= min(quota, remaining):
                selected[index] = item
                remaining -= size
                quota -= size
    ranked = []
    for role, share in [('objectif', .1), ('methode', .3),
                        ('resultats', .4), ('conclusion', .2)]:
        items = [c for c in candidates if c[3] == role]
        if role == 'resultats':
            items.sort(key=lambda c: (-_result_priority(c[2]), c[0]))
        elif role == 'methode':
            items.sort(key=lambda c: (-len(SECTIONS[role].findall(c[2])), c[0]))
        elif role == 'conclusion':
            items.sort(key=lambda c: (-len(SECTIONS[role].findall(c[2])), c[0]))
        ranked.extend(items)
        take(items, int(max_chars * share))
    take([c for c in ranked if c[3] != 'objectif'], remaining)
    take(ranked, remaining)
    return ''.join(selected[i] for i in sorted(selected))


def extract_bw007_pdf(path, max_chars):
    import pymupdf
    candidates = []
    role = 'objectif'
    with pymupdf.open(path) as doc:
        for page_number, page in enumerate(doc, 1):
            for block in page.get_text('blocks', sort=True):
                if len(block) < 5 or not isinstance(block[4], str):
                    continue
                lines = block[4].splitlines()
                pending = []
                def flush():
                    for chunk in _split_sentences(_clean_block('\n'.join(pending))):
                        candidates.append((len(candidates), page_number, chunk, role))
                    pending.clear()
                for line in lines:
                    heading = _bw007_role(line.strip())
                    if heading:
                        flush()
                        role = heading
                    if role == 'stop':
                        break
                    pending.append(line)
                flush()
                if role == 'stop':
                    break
            if role == 'stop':
                break
    text = _pick_bw007(candidates, max_chars)
    if len(text.strip()) < 50:
        raise ValueError('PDF local : aucun extrait exploitable sous le budget configuré')
    return text, 'extraits PDF sélectionnés (partiels)'


# BW007-v2: reconstruct continuous prose before selecting evidence.
_V2_META = re.compile(r'@|^arxiv:|^contact author|^corresponding author|^fig(?:ure)?\.?\s+\d|^table\s+[IVX\d]+\b', re.I)
_V2_SETUP = re.compile(r'\b(mesh|grid|solver|boundary conditions?|reynolds|openfoam|wall|cells|resolution|numerical setup)\b', re.I)

def _v2_join(lines):
    text = ' '.join(line.strip() for line in lines if line.strip())
    # Remove discretionary hyphens only at actual line boundaries.
    text = '\n'.join(line.strip() for line in lines if line.strip())
    text = re.sub(r'(?<=[a-z])-\n(?=[a-z])', '', text)
    return re.sub(r'\s+', ' ', text).strip()


def _v2_heading(line):
    line = line.strip()
    if re.fullmatch(r'(?:\d+(?:\.\d+)*\.?\s+|[IVX]+\.\s+)?(?:references|bibliography)', line, re.I):
        return 'stop'
    if re.fullmatch(r'abstract', line, re.I):
        return 'abstract'
    if re.fullmatch(r'(?:\d+(?:\.\d+)*\.?\s+|[IVX]+\.\s+)?introduction', line, re.I):
        return 'objectif'
    if re.match(r'^(?:\d+(?:\.\d+)*\.?|[IVX]+\.|[A-Z]\.)\s+', line) and len(line.split()) <= 14:
        if re.search(r'\b(conclusions?|discussion|limitations)\b', line, re.I):
            return 'conclusion'
        if re.search(r'\b(results?|validation|generalization|performance)\b', line, re.I):
            return 'resultats'
        if re.search(r'\b(methods?|methodology|framework|formulation|setup|training|model|numerical)\b', line, re.I):
            return 'methode'
    if re.fullmatch(r'(?:methods?|methodology|results?|discussion|conclusions?)', line, re.I):
        return _bw007_role(line)
    return None


def _v2_candidates(pages):
    candidates = []
    role = 'front'
    for page, lines in pages:
        pending = []
        def flush():
            prose = _v2_join(pending)
            pending.clear()
            for sentence in re.split(r'(?<=[.!?])\s+(?=[A-ZÀ-Ü])', prose):
                # Skip incomplete page-edge fragments and oversized evidence.
                if 35 <= len(sentence) <= 425 and re.search(r'[.!?]$', sentence):
                    if sentence[0].isupper() and not _V2_META.search(sentence):
                        candidates.append((len(candidates), page, sentence, role))
        for line in lines:
            line = line.strip()
            heading = _v2_heading(line)
            if heading:
                flush()
                role = heading
                if role == 'stop':
                    return candidates
                continue
            if not line or BOILERPLATE.search(line) or _V2_META.search(line) or line.isdigit():
                flush()
                continue
            # Some preprints have an unlabelled abstract on page two.
            if role == 'front':
                if page <= 2 and re.match(r'^(This (?:paper|study|work)|We |Data-driven |In this )', line):
                    role = 'abstract'
                else:
                    continue
            pending.append(line)
        flush()
    return candidates


def _pick_bw007_v2(candidates, max_chars):
    if max_chars < 100:
        raise ValueError('max_text_chars doit être au moins 100')
    selected = {}
    remaining = max_chars
    def take(items, quota):
        nonlocal remaining
        for index, page, chunk, role in items:
            item = f'[Page {page}] {chunk}\n'
            if index not in selected and len(item) <= min(quota, remaining):
                selected[index] = item
                quota -= len(item)
                remaining -= len(item)
    ranked = []
    for role, share in [('abstract', .35), ('methode', .25),
                        ('resultats', .25), ('conclusion', .15)]:
        items = [c for c in candidates if c[3] == role]
        if role == 'methode':
            items.sort(key=lambda c: (-len(_V2_SETUP.findall(c[2])), -len(SECTIONS[role].findall(c[2])), c[0]))
        elif role == 'resultats':
            items.sort(key=lambda c: (-_result_priority(c[2]), -bool(re.search(r'\d', c[2])), c[0]))
        elif role == 'conclusion':
            items.sort(key=lambda c: (-len(SECTIONS[role].findall(c[2])), c[0]))
        ranked.extend(items)
        take(items, int(max_chars * share))
    take(ranked, remaining)
    take([c for c in candidates if c[3] == 'objectif'], remaining)
    return ''.join(selected[i] for i in sorted(selected))


def extract_bw007_v2_pdf(path, max_chars):
    import pymupdf
    with pymupdf.open(path) as doc:
        pages = [(i, page.get_text('text', sort=True).splitlines())
                 for i, page in enumerate(doc, 1)]
    text = _pick_bw007_v2(_v2_candidates(pages), max_chars)
    if len(text.strip()) < 50:
        raise ValueError('PDF local : aucun extrait exploitable sous le budget configuré')
    return text, 'extraits PDF sélectionnés (partiels)'
