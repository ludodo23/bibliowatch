"""Experimental offline documentary extraction."""
import hashlib
import json
import re
from pathlib import Path
from datetime import datetime, timezone
from .excerpts import (BOILERPLATE, _v2_heading, _v2_join, _pick_bw007_v2,
                       extract_scientific_pdf, extract_bw007_pdf, extract_bw007_v2_pdf)
from .scientific import source_passages
from .selection import select_v5
from .selection_v6 import select_v6
from .selection_v7 import select_v7

_END = re.compile(r'^(?:\d+\.?\s+|[IVX]+\.\s+)?(?:references|bibliography|acknowledg(?:e)?ments?|data availability(?: statement)?|appendix\b.*)$', re.I)
_REF = re.compile(r'^\[\d+\]\s')
_ABSTRACT = re.compile(r'^abstract\b\s*[:.—-]?\s*', re.I)

def _text_blocks(page):
    # Le décodage des figures haute résolution peut dominer le coût du corpus.
    import pymupdf
    flags = pymupdf.TEXTFLAGS_DICT & ~pymupdf.TEXT_PRESERVE_IMAGES
    return page.get_text('dict', sort=True, flags=flags)['blocks']


def geometric_blocks(page):
    """Keep horizontal body lines; avoid interleaving rotated publisher text."""
    for block in _text_blocks(page):
        lines = []
        for line in block.get('lines', []):
            dx, dy = line.get('dir', (1, 0))
            if dx < .95 or abs(dy) > .1:
                continue
            x0, y0, x1, y1 = line['bbox']
            if y1 < page.rect.height * .025 or y0 > page.rect.height * .975:
                continue
            value = ''.join(s['text'] for s in line['spans']).strip()
            if value and not BOILERPLATE.search(value):
                lines.append(value)
        if lines:
            yield lines

def candidates_v3(pages):
    candidates = []
    role = 'front'
    for page, blocks in pages:
        for lines in blocks:
            pending = []
            def flush():
                prose = _v2_join(pending)
                pending.clear()
                # Protect common scientific abbreviations from sentence splitting.
                parts = re.split(r'(?<!Fig\.)(?<!Sec\.)(?<!Eq\.)(?<!et al\.)(?<=[.!?])\s+(?=[A-ZÀ-Ü])', prose)
                for sentence in parts:
                    if 35 <= len(sentence) <= 425 and sentence[0].isupper() and sentence.endswith(('.', '!', '?')):
                        candidates.append((len(candidates), page, sentence, role))
            for line in lines:
                line = line.strip()
                if _END.fullmatch(line) or (page > 3 and _REF.match(line)):
                    flush()
                    return candidates
                if _ABSTRACT.match(line):
                    flush()
                    role = 'abstract'
                    line = _ABSTRACT.sub('', line)
                    if not line:
                        continue
                else:
                    heading = _v2_heading(line)
                    if heading:
                        flush()
                        role = heading
                        continue
                if '@' in line or BOILERPLATE.search(line) or re.match(r'^(?:arxiv:|keywords:|fig(?:ure)?\.?\s+\d|table\s+[IVX\d]+\b)', line, re.I):
                    flush()
                    continue
                if role == 'front':
                    # Unlabelled abstract: substantial early prose, not a title.
                    if page <= 2 and len(_v2_join(lines)) >= 250 and re.search(r'\b(?:we|this study|this work|this paper|model|turbulence)\b', _v2_join(lines), re.I):
                        role = 'abstract'
                    else:
                        continue
                pending.append(line)
            flush()
    return candidates

def extract_bw007_v3_pdf(path, max_chars):
    import pymupdf
    with pymupdf.open(path) as doc:
        candidates = candidates_v3((i, geometric_blocks(page)) for i, page in enumerate(doc, 1))
    text = _pick_bw007_v2(candidates, max_chars)
    if len(text.strip()) < 50:
        raise ValueError('PDF local : aucun extrait exploitable')
    return text, 'extraits PDF sélectionnés (partiels)'

EXTRACTORS = {'baseline': extract_scientific_pdf, 'bw007': extract_bw007_pdf,
              'bw007-v2': extract_bw007_v2_pdf, 'bw007-v3': extract_bw007_v3_pdf}

def extract_local(root, cfg, paper_id, output_dir=None, *, extraction_profile='baseline', full_index=False):
    if not re.fullmatch(r'[0-9a-f]{24}', paper_id):
        raise ValueError('paper-id invalide')
    root = Path(root)
    path = root / 'data' / 'pdf' / (paper_id + '.pdf')
    if not path.is_file():
        raise FileNotFoundError(f'PDF local absent : {paper_id}')
    if extraction_profile not in EXTRACTORS:
        raise ValueError('Profil extraction inconnu')
    if full_index and extraction_profile not in ('bw007-v4', 'bw007-v5', 'bw007-v6', 'bw007-v7'):
        raise ValueError('full-index requiert bw007-v4, bw007-v5, bw007-v6 ou bw007-v7')
    index = build_index_v4(path) if extraction_profile in ('bw007-v4', 'bw007-v5', 'bw007-v6', 'bw007-v7') else None
    selection_trace = None
    if extraction_profile == 'bw007-v7':
        text, selection_trace = select_v7(index, cfg['max_text_chars'])
        basis = 'extraits PDF sélectionnés (partiels)'
    elif extraction_profile == 'bw007-v6':
        text, selection_trace = select_v6(index, cfg['max_text_chars'])
        basis = 'extraits PDF sélectionnés (partiels)'
    elif extraction_profile == 'bw007-v5':
        text, selection_trace = select_v5(index, cfg['max_text_chars'])
        basis = 'extraits PDF sélectionnés (partiels)'
    else:
        text, basis = select_index_v4(index, cfg['max_text_chars']) if index is not None else EXTRACTORS[extraction_profile](path, cfg['max_text_chars'])
    folder = root / (output_dir or 'output/extraction')
    folder.mkdir(parents=True, exist_ok=True)
    stamp = datetime.now(timezone.utc).strftime('%Y%m%d-%H%M%S-%f')
    destination = folder / f'{paper_id}-{stamp}-passages.json'
    trace = dict(profile=extraction_profile, paper_id=paper_id,
                 max_text_chars=cfg['max_text_chars'], selected_chars=len(text),
                 sha256=hashlib.sha256(text.encode('utf-8')).hexdigest(),
                 pdf_sha256=hashlib.sha256(path.read_bytes()).hexdigest(),
                 basis=basis, passages=source_passages(text))
    if index is not None:
        trace['index_count'] = len(index)
        trace['index_sha256'] = hashlib.sha256(json.dumps(index, ensure_ascii=False, sort_keys=True).encode('utf-8')).hexdigest()
        if full_index:
            trace['full_index'] = index
    if selection_trace is not None:
        trace['selection_trace'] = selection_trace
    destination.write_text(json.dumps(trace, ensure_ascii=False, indent=2), encoding='utf-8')
    return destination


def build_index_v4(path):
    """Unbudgeted page-level index; retain raw geometry and reconstructed prose."""
    import pymupdf
    entries = []
    role = 'front'
    with pymupdf.open(path) as doc:
        for number, page in enumerate(doc, 1):
            pending = []
            boxes = []
            def flush():
                if not pending:
                    return
                entries.append(dict(id=f'I{len(entries)+1}', page=number, role=role,
                                    text=_v2_join(pending), lines=list(pending),
                                    boxes=list(boxes)))
                pending.clear()
                boxes.clear()
            for block in _text_blocks(page):
                for line in block.get('lines', []):
                    dx, dy = line.get('dir', (1, 0))
                    if dx < .95 or abs(dy) > .1:
                        continue
                    box = list(line['bbox'])
                    if box[3] < page.rect.height * .025 or box[1] > page.rect.height * .975:
                        continue
                    value = ''.join(s['text'] for s in line['spans']).strip()
                    if not value or BOILERPLATE.search(value):
                        continue
                    heading = _v2_heading(value)
                    if _ABSTRACT.match(value):
                        heading = 'abstract'
                    if _END.fullmatch(value):
                        heading = 'stop'
                    if heading:
                        flush()
                        role = heading
                        if heading == 'abstract':
                            value = _ABSTRACT.sub('', value)
                            if not value:
                                continue
                        else:
                            continue
                    # Keep front matter and bibliography in audit index, not selection.
                    if pending and (box[1] - boxes[-1][3] > 12 or box[1] < boxes[-1][1] - 3):
                        flush()
                    pending.append(value)
                    boxes.append(box)
            flush()
    return entries


def select_index_v4(index, max_chars):
    candidates = []
    seen = set()
    for entry in index:
        role = entry['role']
        prose = entry['text']
        if role == 'stop':
            continue
        if role == 'front':
            if entry['page'] > 2 or not re.search(r'\b(?:we|this study|this paper|data-driven|turbulence)\b', prose, re.I):
                continue
            role = 'abstract'
        if re.search(r'@|^arxiv:|^fig(?:ure)?\.?\s+\d|^table\s+[IVX\d]+\b', prose, re.I):
            continue
        for sentence in re.split(r'(?<!Fig\.)(?<!Sec\.)(?<!Eq\.)(?<!et al\.)(?<=[.!?])\s+(?=[A-ZÀ-Ü])', prose):
            if not 35 <= len(sentence) <= 425 or not sentence[0].isupper() or not sentence.endswith(('.', '!', '?')):
                continue
            if re.match(r'^(?:The profiles are scaled|The remainder of the paper|Selected functions are shown|This approach, however, presents)', sentence):
                continue
            if sentence in seen:
                continue
            seen.add(sentence)
            candidates.append((len(candidates), entry['page'], sentence, role))
    text = _pick_bw007_v2(candidates, max_chars)
    if len(text.strip()) < 50:
        raise ValueError('PDF local : aucun extrait exploitable')
    return text, 'extraits PDF sélectionnés (partiels)'


def extract_bw007_v4_pdf(path, max_chars):
    return select_index_v4(build_index_v4(path), max_chars)


EXTRACTORS['bw007-v4'] = extract_bw007_v4_pdf


def extract_bw007_v5_pdf(path, max_chars):
    text, _ = select_v5(build_index_v4(path), max_chars)
    return text, 'extraits PDF sélectionnés (partiels)'

EXTRACTORS['bw007-v5'] = extract_bw007_v5_pdf


def extract_bw007_v6_pdf(path, max_chars):
    text, _ = select_v6(build_index_v4(path), max_chars)
    return text, 'extraits PDF sélectionnés (partiels)'

EXTRACTORS['bw007-v6'] = extract_bw007_v6_pdf


def extract_bw007_v7_pdf(path, max_chars):
    text, _ = select_v7(build_index_v4(path), max_chars)
    return text, 'extraits PDF sélectionnés (partiels)'

EXTRACTORS['bw007-v7'] = extract_bw007_v7_pdf
