"""Experimental deterministic selection, independent of PDF indexing."""
import re
import unicodedata

FEATURES = {
    'mesh': r'\b(?:mesh|computational grid|grid resolution|near.wall|wall function|y\s*\+|y⁺)\b',
    'solver': r'\b(?:solver|pseudo.spectral|finite.volume|finite.difference|discretization|discretisation)\b',
    'method': r'\b(?:regression|inference|adjoint|training|algorithm|framework|symbolic|equivariant)\b',
    'validation': r'\b(?:a priori|a posteriori|benchmark|validation|reference|DNS|experiment)\b',
    'outcome': r'\b(?:improv\w*|outperform\w*|accurac\w*|error|predict\w*|backscatter|reattachment|agreement)\b',
    'limit': r'\b(?:limitation\w*|deteriorat\w*|fail\w*|non.uniqueness|overpredict\w*|underpredict\w*|unable|cannot|future work)\b',
    'physics': r'\b(?:closure|stress|energy|invariant\w*|symmetr\w*|production|dissipation|forcing)\b',
}
_PATTERNS = {k: re.compile(v, re.I) for k,v in FEATURES.items()}
_SPLIT = re.compile(r'(?<!Fig\.)(?<!Sec\.)(?<!Eq\.)(?<!et al\.)(?<=[.!?])\s+(?=[A-ZÀ-Ü])')

def _words(text):
    return set(re.findall(r'\w+', unicodedata.normalize('NFKC', text).lower()))

def select_v5(index, budget):
    if budget < 100:
        raise ValueError('max_text_chars doit être au moins 100')
    candidates = []
    for entry in index:
        prose = entry['text']
        role = entry['role']
        if role == 'stop' or re.search(r'@|^arxiv:|^fig(?:ure)?\.?\s+\d|^table\s+[IVX\d]+\b', prose, re.I):
            continue
        if role == 'front':
            if entry['page'] > 2 or len(prose) < 250:
                continue
            role = 'abstract'
        for sentence in _SPLIT.split(prose):
            if not 35 <= len(sentence) <= 425 or not sentence[0].isupper() or not sentence.endswith(('.', '!', '?')):
                continue
            if re.match(r'^(?:The remainder|The profiles are scaled|Parameter range|This approach, however)', sentence):
                continue
            normalized = unicodedata.normalize('NFKC', sentence)
            features = {k for k,p in _PATTERNS.items() if p.search(normalized)}
            if re.search(r'\b(?:spline|knot|edge function)\b', normalized, re.I):
                features.discard('mesh')
            if not features and role != 'abstract':
                continue
            score = 2*len(features) + 3*('outcome' in features) + 3*('limit' in features)
            if re.search(r'\d', sentence) and features & {'mesh','solver','outcome','validation'}:
                score += 3
            if role == 'objectif':
                score -= 5
            if re.match(r'^(?:This|These|Such|It|They|There|Consequently|However)\b', sentence):
                score -= 2
            candidates.append(dict(order=len(candidates), index_id=entry['id'], page=entry['page'],
                                   sentence=sentence, role=role, features=features, score=score,
                                   words=_words(sentence)))
    selected = []
    remaining = budget
    counts = dict.fromkeys(FEATURES, 0)
    def take(c):
        nonlocal remaining
        item = f"[Page {c['page']}] {c['sentence']}\n"
        if len(item) > remaining:
            return False
        if any(len(c['words'] & s['words']) / max(1,len(c['words'] | s['words'])) >= .72 for s in selected):
            return False
        selected.append(c)
        remaining -= len(item)
        for feature in c['features']:
            counts[feature] += 1
        return True
    for c in candidates:
        if c['role'] == 'abstract' and budget-remaining < budget*.35:
            take(c)
    pool = [c for c in candidates if c['role'] != 'abstract']
    while pool:
        c = max(pool, key=lambda x: (x['score'] + sum(5/(1+counts[f]) for f in x['features']), -x['order']))
        pool.remove(c)
        take(c)
    for c in candidates:
        if c['role'] == 'abstract':
            take(c)
    selected.sort(key=lambda c:c['order'])
    text = ''.join(f"[Page {c['page']}] {c['sentence']}\n" for c in selected)
    if len(text.strip()) < 50:
        raise ValueError('PDF local : aucun extrait exploitable')
    trace = [dict(index_id=c['index_id'], page=c['page'], text=c['sentence'],
                  features=sorted(c['features'])) for c in selected]
    return text, trace
