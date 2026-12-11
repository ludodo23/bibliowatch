import json
from types import SimpleNamespace
from bibliowatch import documentary as d


def test_rotated_text_removed():
    def line(text, direction):
        return dict(dir=direction, bbox=(20, 40, 100, 60), spans=[dict(text=text)])
    page = SimpleNamespace(rect=SimpleNamespace(height=800),
                           get_text=lambda *a, **k: dict(blocks=[dict(lines=[
                               line('Scientific body text.', (1, 0)),
                               line('Press', (0, -1))])]))
    assert list(d.geometric_blocks(page)) == [['Scientific body text.']]


def test_abstract_and_references():
    pages = [(1, [['Abstract: This study proposes a new turbulence model.'],
                  ['1. Introduction'], ['Previous models require numerical validation.']]),
             (2, [['2. Methods'], ['The numerical solver uses a structured mesh.'],
                  ['3. Results'], ['The model reduces the baseline error by 20 percent.'],
                  ['ACKNOWLEDGMENTS'], ['This text must not be selected.']])]
    candidates = d.candidates_v3(pages)
    assert candidates[0][3] == 'abstract'
    text = d._pick_bw007_v2(candidates, 5000)
    assert '20 percent' in text
    assert 'must not' not in text
    assert len(text) <= 5000


def test_offline_trace_without_database(tmp_path, monkeypatch):
    paper = 'a' * 24
    folder = tmp_path / 'data' / 'pdf'
    folder.mkdir(parents=True)
    (folder / (paper + '.pdf')).write_bytes(b'fixture')
    monkeypatch.setitem(d.EXTRACTORS, 'bw007-v3',
                        lambda path, budget: ('[Page 1] A complete scientific sentence for testing.\n', 'partial'))
    dest = d.extract_local(tmp_path, {'max_text_chars': 5000}, paper,
                           extraction_profile='bw007-v3')
    trace = json.loads(dest.read_text(encoding='utf-8'))
    assert trace['profile'] == 'bw007-v3'
    assert len(trace['pdf_sha256']) == 64
    assert trace['passages']
    assert not (tmp_path / 'data' / 'watch.db').exists()
