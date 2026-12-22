import pytest
from bibliowatch.excerpts import _bw007_role, _pick_bw007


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


def test_extract_cli_without_network(tmp_path, monkeypatch):
    import json
    import sys
    import pymupdf
    from bibliowatch import cli

    paper = 'a' * 24
    folder = tmp_path / 'data/pdf'
    folder.mkdir(parents=True)
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((50, 80), 'Abstract')
        page.insert_text((50, 120), 'This study proposes a symbolic turbulence closure for turbulent channel flows.')
        pdf.save(folder / (paper + '.pdf'))
    monkeypatch.setattr(cli, 'load_config', lambda _: {'max_text_chars': 1000})
    monkeypatch.setattr(cli, 'load_dotenv', lambda *_: pytest.fail('Accès aux secrets'))
    monkeypatch.setattr(sys, 'argv', ['bibliowatch', 'extract', '--root', str(tmp_path),
                                     '--paper-id', paper, '--extraction-profile', 'bw007-v7',
                                     '--full-index'])
    assert cli.main() == 0
    trace = json.loads(next(tmp_path.rglob('*-passages.json')).read_text(encoding='utf-8'))
    assert trace['profile'] == 'bw007-v7'
    assert trace['selection_trace'][0]['page'] == 1
    assert trace['full_index']
    assert not (tmp_path / 'data/watch.db').exists()
