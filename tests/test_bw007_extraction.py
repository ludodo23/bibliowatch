from bibliowatch.excerpts import _bw007_role, _pick_bw007
from bibliowatch.reanalysis import reanalyze
import inspect


def test_heading_roles():
    assert _bw007_role('II. Methods') == 'methode'
    assert _bw007_role('3. Results') == 'resultats'
    assert _bw007_role('4. Discussion') == 'conclusion'
    assert _bw007_role('References') == 'stop'
    assert _bw007_role('The results are discussed below.') is None


def test_selection_budget_and_provenance():
    candidates = [
        (i, i + 1, 'Scientific source fragment ' + str(i) + ' ' + 'x' * 40, role)
        for i, role in enumerate(['objectif', 'methode', 'resultats', 'conclusion'])
    ]
    text = _pick_bw007(candidates, 1000)
    assert len(text) <= 1000
    assert text == _pick_bw007(candidates, 1000)
    for i, page, chunk, role in candidates:
        assert f'[Page {page}] {chunk}' in text


def test_default_unchanged():
    params = inspect.signature(reanalyze).parameters
    assert params['extraction_profile'].default == 'baseline'
    assert params['trace_passages'].default is False
