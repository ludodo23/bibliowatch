"""Comparaison hors ligne de la couverture de citations annotées (BW-007)."""
import hashlib
import json
import re
from collections import Counter
from pathlib import Path

from .experiment_options import EXTRACTORS
from .scientific import source_passages


def _validate_article(article):
    paper_id = article.get('paper_id') if isinstance(article, dict) else None
    if not isinstance(paper_id, str) or not re.fullmatch(r'[0-9a-f]{24}', paper_id):
        raise ValueError('paper_id invalide')
    annotations = article.get('evidence')
    if not isinstance(annotations, list) or not annotations:
        raise ValueError('Liste evidence vide ou invalide')
    seen = set()
    for item in annotations:
        if (not isinstance(item, dict)
                or type(item.get('page')) is not int or item['page'] < 1
                or any(not isinstance(item.get(key), str) or not item[key].strip()
                       for key in ('category', 'quote'))):
            raise ValueError('Annotation invalide (page, category, quote)')
        key = item['page'], item['quote']
        if key in seen:
            raise ValueError('Citation dupliquée sur la même page')
        seen.add(key)


def measure(text, evidence):
    """Une citation doit tenir intégralement dans un passage de la bonne page."""
    passages = source_passages(text)
    hits = Counter()
    matches = []
    for number, item in enumerate(evidence, 1):
        ids = [p['id'] for p in passages
               if p['page'] == str(item['page'])
               and item['quote'] in re.sub(r'^\[Page \d+\] ', '', p['texte'])]
        if ids:
            hits[item['category']] += 1
        matches.append(dict(annotation=number, passage_ids=ids,
                            status='found' if ids else 'not_in_passages'))
    totals = Counter(item['category'] for item in evidence)
    return dict(selected_chars=len(text), sha256=hashlib.sha256(text.encode()).hexdigest(),
                pages=sorted({int(p['page']) for p in passages if p['page']}),
                passage_count=len(passages), found=sum(hits.values()), expected=len(evidence),
                coverage={k: dict(found=hits[k], expected=v) for k, v in totals.items()},
                matches=matches)


def compare_extractions(root, manifest, budget):
    import pymupdf

    raw = Path(manifest).read_bytes()
    articles = json.loads(raw)
    if not isinstance(articles, list) or not articles:
        raise ValueError('Corpus vide ou invalide')
    results = {}
    for article in articles:
        _validate_article(article)
        paper_id = article['paper_id']
        if paper_id in results:
            raise ValueError(f'Article dupliqué : {paper_id}')
        path = Path(root) / 'data' / 'pdf' / f'{paper_id}.pdf'
        with path.open('rb') as pdf:
            digest = hashlib.file_digest(pdf, 'sha256').hexdigest()
        if digest != article.get('pdf_sha256'):
            raise ValueError(f'Empreinte PDF absente ou incorrecte : {paper_id}')
        profiles = {}
        for name, extract in EXTRACTORS.items():
            try:
                text, _ = extract(path, budget)
            except ValueError as exc:
                profiles[name] = dict(status='error', error=str(exc))
                continue
            status = 'ok' if len(text) <= budget else 'over_budget'
            profiles[name] = dict(status=status, **measure(text, article['evidence']))
        results[paper_id] = dict(pdf_sha256=digest, profiles=profiles)
    # Un échec ne doit pas améliorer artificiellement la couverture du corpus.
    expected = sum(len(article['evidence']) for article in articles)
    summary = {}
    for name in EXTRACTORS:
        valid = [a['profiles'][name] for a in results.values()
                 if a['profiles'][name]['status'] == 'ok']
        summary[name] = dict(successful=len(valid), attempted=len(results),
                             found=sum(p['found'] for p in valid), expected=expected,
                             selected_chars=sum(p['selected_chars'] for p in valid))
    return dict(summary=summary, manifest_sha256=hashlib.sha256(raw).hexdigest(),
                pymupdf=pymupdf.VersionBind, max_text_chars=budget, articles=results)
