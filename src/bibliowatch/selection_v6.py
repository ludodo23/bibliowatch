"""Experimental quota-based selector; preserves the V4 index verbatim."""
import re
import unicodedata
from .selection import _SPLIT, _PATTERNS, _words

QUOTAS = {'abstract': 30, 'model': 15, 'protocol': 20, 'results': 25, 'limits': 10}
_SETUP = {
    'wall': r'\by\s*\+|near.wall|wall function|first.cell',
    'mesh': r'\b(?:mesh|computational grid|grid resolution|cells)\b',
    'solver': r'\b(?:solver|simpleFoam|OpenFOAM|pseudo.spectral|finite.volume|finite.difference)\b',
    'regime': r'\b(?:Reynolds|Re\s*=|periodic|boundary conditions?|viscosity)\b',
}
def select_v6(index, budget):
    if budget < 100:
        raise ValueError('max_text_chars doit être au moins 100')
    candidates = []
    for entry in index:
        prose = entry['text']
        role = entry['role']
        norm = unicodedata.normalize('NFKC', prose)
        if role == 'stop' or re.search(r'@|^arxiv:|^fig(?:ure)?\.?\s+\d|^table\s+[IVX\d]+\b', prose, re.I):
            continue
        if role == 'front':
            if entry['page'] > 2 or not re.search(r'\b(?:this (?:paper|study|work)|we (?:propose|introduce|present))\b', norm, re.I):
                continue
            role = 'abstract'
        for sentence in _SPLIT.split(prose):
            if not 35 <= len(sentence) <= 425 or not sentence[0].isupper() or not sentence.endswith(('.', '!', '?')):
                continue
            if any(ord(ch) < 32 for ch in sentence):
                continue
            n = unicodedata.normalize('NFKC', sentence)
            if re.match(r'^(?:A priori benchmarks for|Ensemble.averaged .*benchmarks for|The remainder|We do not view such)', n, re.I):
                continue
            features = {k for k,p in _PATTERNS.items() if p.search(n)}
            setup = {k for k,p in _SETUP.items() if re.search(p,n,re.I)}
            if re.search(r'\b(?:spline|knot|edge function|averaged over all mesh cells)\b', n, re.I):
                setup.discard('mesh')
            numeric = bool(re.search(r'\d', n))
            scores = {}
            if role == 'abstract':
                scores['abstract'] = 100
            elif role != 'objectif':
                if setup:
                    scores['protocol'] = 3*len(setup)+4*numeric+5*('wall' in setup)
                    if re.search(r'\b(?:DNS|direct numerical simulation)\b', n,re.I) and not re.search(r'\b(?:RANS|LES)\b', n,re.I):
                        scores['protocol'] -= 3
                if features & {'method','physics'}:
                    scores['model'] = 3*len(features & {'method','physics'}) + 2*bool(re.search(r'\b(?:proposed|inferred|constructed|consists|framework)\b',n,re.I))
                if 'outcome' in features:
                    scores['results'] = 4+4*numeric+2*('validation' in features)
                if 'limit' in features:
                    scores['limits'] = 5+2*(role=='conclusion')+2*numeric
            if scores:
                candidates.append(dict(order=len(candidates),index_id=entry['id'],page=entry['page'],sentence=sentence,
                                       features=features,setup=setup,scores=scores,words=_words(sentence)))
    selected = []
    remaining = budget
    used = dict.fromkeys(QUOTAS,0)
    seen_setup = set()
    def cost(c):
        return len(f"[Page {c['page']}] {c['sentence']}\n")
    def take(c, category, allowance):
        nonlocal remaining
        size = cost(c)
        if size > min(remaining,allowance) or any(c is s for s,_ in selected):
            return False
        if any(c['sentence']==s['sentence'] for s,_ in selected):
            return False
        selected.append((c,category))
        remaining -= size
        used[category] += size
        if category == 'protocol':
            seen_setup.update(c['setup'])
        return True
    for category, share in QUOTAS.items():
        pool = [c for c in candidates if category in c['scores']]
        while pool:
            c = max(pool,key=lambda x:(x['scores'][category]+(4*len(x['setup']-seen_setup) if category=='protocol' else 0),-x['order']))
            pool.remove(c)
            take(c,category,budget*share//100-used[category])
    pool = [(c,k) for c in candidates for k in c['scores']]
    for c,k in sorted(pool,key=lambda x:(-x[0]['scores'][x[1]],x[0]['order'])):
        take(c,k,remaining)
    selected.sort(key=lambda x:x[0]['order'])
    text = ''.join(f"[Page {c['page']}] {c['sentence']}\n" for c,_ in selected)
    if len(text.strip()) < 50:
        raise ValueError('PDF local : aucun extrait exploitable')
    return text,[dict(index_id=c['index_id'],page=c['page'],text=c['sentence'],category=k,
                      features=sorted(c['features']),protocol_features=sorted(c['setup'])) for c,k in selected]
