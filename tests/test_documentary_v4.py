import json
from bibliowatch import documentary as d


def test_v4_selection():
    index = [
        dict(page=2, role='front', text='Data-driven turbulence models can improve predictions.'),
        dict(page=4, role='methode', text='The numerical solver uses a structured mesh.'),
        dict(page=5, role='resultats', text='The model reduces the baseline error by 20 percent.'),
        dict(page=6, role='stop', text='This bibliography entry must never be selected.'),
    ]
    text, basis = d.select_index_v4(index, 5000)
    assert '[Page 2] Data-driven' in text
    assert 'structured mesh' in text
    assert '20 percent' in text
    assert 'bibliography' not in text
    assert len(text) <= 5000
    assert (text, basis) == d.select_index_v4(index, 5000)


def test_full_index_export(tmp_path, monkeypatch):
    paper = 'a' * 24
    folder = tmp_path / 'data' / 'pdf'
    folder.mkdir(parents=True)
    (folder / (paper + '.pdf')).write_bytes(b'fixture')
    index = [dict(id='I1', page=1, role='abstract',
                  text='This study proposes a new turbulence model for numerical simulations.',
                  lines=[], boxes=[])]
    monkeypatch.setattr(d, 'build_index_v4', lambda path: index)
    dest = d.extract_local(tmp_path, {'max_text_chars': 5000}, paper,
                           extraction_profile='bw007-v4', full_index=True)
    trace = json.loads(dest.read_text(encoding='utf-8'))
    assert trace['full_index'] == index
    assert trace['index_count'] == 1
    assert len(trace['index_sha256']) == 64
    assert trace['passages']
