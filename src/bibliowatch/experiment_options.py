"""Profils scientifiques disponibles dans cette installation."""
from importlib.util import find_spec

from . import scientific
from .excerpts import extract_scientific_pdf

ANALYSIS_PROMPTS = getattr(scientific, 'ANALYSIS_PROMPTS', {'baseline': scientific.ANALYSIS_INSTRUCTION})
if find_spec('bibliowatch.documentary'):
    from .documentary import EXTRACTORS
else:
    EXTRACTORS = {'baseline': extract_scientific_pdf}


def analysis_payload(title, basis, excerpts):
    return {
        'title': title,
        'basis': basis,
        'passages': [{'id': p['id'], 'texte': p['texte']} for p in excerpts],
        'partial_source': True,
    }
