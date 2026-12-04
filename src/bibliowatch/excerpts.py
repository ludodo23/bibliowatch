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


def _pick_fragments(candidates, max_chars):
    """Réserver un extrait pour chaque famille lorsqu'elle est attestée."""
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

    # L'abstract et la première partie donnent le contexte ; les autres
    # régions sont choisies en priorité pour éviter un extrait = introduction.
    for section in ('objectif', 'methode', 'resultats', 'conclusion'):
        ranked = sorted(
            (c for c in candidates if SECTIONS[section].search(c[2]) and c[0] not in used),
            key=lambda c: (c[1] > 2 if section == 'objectif' else False,
                           -len(SECTIONS[section].findall(c[2])), c[0]),
        )
        for candidate in ranked:
            if append(candidate):
                break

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
