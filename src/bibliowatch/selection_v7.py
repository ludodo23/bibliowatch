"""Experimental contextual evidence selection on the unchanged V4 index."""
import re
import unicodedata
from .selection import _SPLIT, _PATTERNS, _words
from .selection_v6 import QUOTAS

SIGNALS = {
    'solver': r'\b(?:simpleFoam|OpenFOAM|DAFoam|DASimpleFoam|pseudo.spectral|solver)\b',
    'mesh': r'\b(?:mesh|grid|cells)\b',
    'wall': r'\by\s*\+|wall function|near.wall|first.cell',
    'regime': r'\b(?:Reynolds numbers?|Re\s*=|periodic boundary|viscosity)\b',
    'scheme': r'\b(?:discretiz\w*|discretis\w*|upwind|second.order|dealiasing)\b',
    'transfer': r'\b(?:backscatter|energy flux|dissipation)\b',
    'comparison': r'\b(?:outperform\w*|improv\w*|most accurat\w*|compared|underpredict\w*|overpredict\w*|reproduc\w*)\b',
    'structure': r'\b(?:dynamic field|additional field|decomposition|tensor|symbolic|regression|invariant\w*)\b',
    'limits': r'\b(?:non.uniqueness|non.unique|limitation\w*|deteriorat\w*|cannot|future work|linear approximation|unable)\b',
}
DEPENDENT = re.compile(r'^(?:It|They|This|These|Such|Both|The former|The latter|However|Consequently|As shown)\b',re.I)
def select_v7(index, budget):
    if budget < 100:
        raise ValueError('max_text_chars doit être au moins 100')
    groups = []
    for entry in index:
        prose, role = entry['text'], entry['role']
        if role == 'stop' or re.search(r'@|^arxiv:|^fig(?:ure)?\.?\s+\d|^table\s+[IVX\d]+\b',prose,re.I):
            continue
        if role == 'front':
            if entry['page'] > 2 or not re.search(r'\b(?:this (?:paper|study|work)|we (?:propose|introduce|present))\b',prose,re.I):
                continue
            role = 'abstract'
        if role == 'objectif':
            continue
        parts = _SPLIT.split(prose)
        rows = []
        for pos,s in enumerate(parts):
            n = unicodedata.normalize('NFKC',s)
            if not 35 <= len(s) <= 425 or not s[0].isupper() or not s.endswith(('.','!','?')) or any(ord(c)<32 for c in s):
                continue
            if re.search(r'∂|∇|[√].*[√]|(?:\d\s+){3,}\d',n) or re.match(r'^(?:Figure \d|Table [IVX\d]+|The remainder)',n,re.I):
                continue
            signals = {k for k,p in SIGNALS.items() if re.search(p,n,re.I)}
            if re.search(r'\b(?:spline|knot|averaged over all mesh cells|objective function)\b',n,re.I):
                signals.discard('mesh')
            if 'mesh' in signals and not re.search(r'\d|structured|resolution|refinement',n,re.I):
                signals.discard('mesh')
            features = {k for k,p in _PATTERNS.items() if p.search(n)}
            rows.append(dict(pos=pos,text=s,signals=signals,features=features))
        for i,row in enumerate(rows):
            for count in (1,2,3):
                subset=rows[i:i+count]
                if len(subset)!=count or subset[-1]['pos']-row['pos']!=count-1:
                    continue
                if role!='abstract' and DEPENDENT.match(row['text']):
                    continue
                sig=set().union(*(x['signals'] for x in subset))
                feat=set().union(*(x['features'] for x in subset))
                joined=' '.join(x['text'] for x in subset)
                numeric=bool(re.search(r'\d',joined))
                scores={}
                if role=='abstract':
                    if count==1:
                        scores['abstract']=100
                else:
                    setup=sig & {'solver','mesh','wall','regime','scheme'}
                    if setup:
                        scores['protocol']=5*len(setup)+3*numeric+3*('wall' in setup)
                    if 'structure' in sig or 'method' in feat:
                        scores['model']=4+2*len(sig & {'structure'})+2*('method' in feat)
                    if 'comparison' in sig or ('outcome' in feat and numeric):
                        scores['results']=5+4*numeric+7*('transfer' in sig and 'comparison' in sig)
                    if 'limits' in sig:
                        scores['limits']=7+3*(role=='conclusion')
                if scores:
                    groups.append(dict(entry=entry,rows=subset,signals=sig,scores=scores,order=len(groups)))
    selected=[]
    used=dict.fromkeys(QUOTAS,0)
    seen=set()
    covered={k:set() for k in QUOTAS}
    remaining=budget
    def cost(g):
        return sum(len(f"[Page {g['entry']['page']}] {r['text']}\n") for r in g['rows'])
    def eligible(g,allowance):
        return cost(g)<=min(allowance,remaining) and not any(r['text'] in seen for r in g['rows'])
    def rank(g,k):
        return (g['scores'][k]+3*len(g['signals']-covered[k])-0.004*cost(g),-g['order'])
    def take(g,k):
        nonlocal remaining
        selected.append((g,k))
        used[k]+=cost(g)
        remaining-=cost(g)
        seen.update(r['text'] for r in g['rows'])
        covered[k].update(g['signals'])
    for k,share in QUOTAS.items():
        while True:
            pool=[g for g in groups if k in g['scores'] and eligible(g,budget*share//100-used[k])]
            if not pool:
                break
            take(max(pool,key=lambda g:rank(g,k)),k)
    while True:
        pool=[(g,k) for g in groups for k in g['scores'] if eligible(g,remaining)]
        if not pool:
            break
        g,k=max(pool,key=lambda pair:rank(*pair))
        take(g,k)
    selected.sort(key=lambda pair:pair[0]['order'])
    trace=[]
    for number,(g,k) in enumerate(selected,1):
        for r in g['rows']:
            trace.append(dict(group_id=f'G{number}',index_id=g['entry']['id'],page=g['entry']['page'],
                              text=r['text'],category=k,features=sorted(r['features']),
                              protocol_features=sorted(r['signals'] & {'solver','mesh','wall','regime','scheme'}),
                              group_signals=sorted(g['signals'])))
    text=''.join(f"[Page {r['page']}] {r['text']}\n" for r in trace)
    if len(text.strip())<50:
        raise ValueError('PDF local : aucun extrait exploitable')
    return text,trace
