from pathlib import Path
import json
import runpy
from bibliowatch.scientific import source_passages, verified_analysis

measure = runpy.run_path(str(Path(__file__).parents[1] / 'experiments/bw007_coverage.py'))['measure']


def test_cooccurrence_with_correct_page():
    text = '[Page 1] The model uses 120 cells.\n[Page 2] The mesh uses 130 cells.'
    row = measure(text, {'mesh': (1, ['120','130']), 'solver': (2, ['120']), 'cells': (2, ['130'])})
    assert row['found'] == 1
    assert row['not_in_passages'] == ['mesh','solver']
    assert row['matches']['cells'] == ['P2']


def test_full_passage_not_cut_at_400():
    quote = 'This model ' + 'uses ' * 79 + 'a wall function.'
    text = '[Page 1] ' + quote
    raw = json.dumps({'methode':[dict(affirmation='Modèle', passage_id='P1')]})
    assert verified_analysis(raw, text, source_passages(text))['methode'][0]['citation'] == quote
