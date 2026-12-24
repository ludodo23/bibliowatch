"""Comparer le rappel de repères du corpus fixe BW-003 sans publier son texte."""
import argparse
import hashlib
import json
from pathlib import Path
import re
import unicodedata

import pymupdf
from bibliowatch.documentary import EXTRACTORS
from bibliowatch.scientific import source_passages

# Cooccurrences à vérifier dans un même passage de la page attendue.
TARGETS = {
    'les': {
        'method': (3, ['SPIDER']),
        'comparison': (22, ['NGM4', 'NGMR']),
        'transfer': (22, ['backscatter']),
        'limits': (25, ['forcing', 'filter']),
    },
    'rans': {
        'geometry': (21, ['five geometries']),
        'solver': (22, ['simpleFoam', 'OpenFOAM']),
        'mesh': (22, ['120', '130', 'cells']),
        'wall': (22, ['1.6', '0.8']),
        'limits': (30, ['correction', 'production']),
    },
}
HASHES = {'les': '53c3dcdf6d8c5eaf7cfd8a53a714c119add71945cfa2b22e30383cb224ec4744',
          'rans': '88c655d5f79edb58070b8f913057846dc0f80c80eb32e0e097228dd86d78052e'}


def measure(text, targets):
    passages = source_passages(text)
    found = {}
    for category, (page, markers) in targets.items():
        found[category] = []
        for passage in passages:
            prose = ' '.join(unicodedata.normalize('NFKC', passage['texte']).split())
            if passage['page'] == str(page) and all(
                    re.search(r'(?<!\w)' + re.escape(m) + r'(?!\w)', prose, re.I) for m in markers):
                found[category].append(passage['id'])
    return dict(chars=len(text), pages=sorted({int(p['page']) for p in passages if p['page']}),
                matches=found, found=sum(bool(ids) for ids in found.values()),
                expected=len(targets), not_in_passages=[k for k in found if not found[k]],
                incomplete_endings=sum(not p['texte'].rstrip().endswith(('.', '!', '?')) for p in passages))


def run(directory):
    results = []
    for key, targets in TARGETS.items():
        path = directory / (key + '.pdf')
        with path.open('rb') as pdf:
            if hashlib.file_digest(pdf, 'sha256').hexdigest() != HASHES[key]:
                raise ValueError(f'{key} : empreinte PDF différente')
        for budget in (3000, 5000, 7500, 10000):
            for name, extract in EXTRACTORS.items():
                row = dict(document=key, budget=budget, profile=name)
                try:
                    text, _ = extract(path, budget)
                    row.update(measure(text, targets), status='ok' if len(text) <= budget else 'over_budget')
                except ValueError:
                    row.update(status='extraction_error')
                results.append(row)
    return dict(pdf_sha256=HASHES, pymupdf=pymupdf.VersionBind, results=results)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory', type=Path)
    print(json.dumps(run(parser.parse_args().directory), indent=2))
