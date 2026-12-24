"""Contrôle hors ligne des fichiers privés d'une campagne BW-003."""
import hashlib
from pathlib import Path
import sys

import pymupdf
import yaml


def check_documents(manifest, directory):
    data = yaml.safe_load(Path(manifest).read_text(encoding='utf-8'))
    for key in ('les', 'rans'):
        ref = data['documents'][key]
        path = Path(directory) / (key + '.pdf')
        with path.open('rb') as stream:
            if hashlib.file_digest(stream, 'sha256').hexdigest() != ref['sha256']:
                raise ValueError(f'{key} : empreinte différente')
        with pymupdf.open(path) as pdf:
            if len(pdf) != ref['pages'] or not all(1 <= row['page'] <= len(pdf)
                                                   for row in ref['expected']):
                raise ValueError(f'{key} : pagination incohérente')
    return data['review']


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('directory')
    parser.add_argument('--manifest', default='corpus/bw003/reference.yaml')
    args = parser.parse_args()
    try:
        print(check_documents(args.manifest, args.directory))
    except (ValueError, KeyError, OSError, yaml.YAMLError) as exc:
        sys.exit(f'Contrôle impossible : {exc}')
