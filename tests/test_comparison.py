import hashlib
import json
import sys

import pymupdf
import pytest

from bibliowatch import cli, comparison


@pytest.fixture
def corpus(tmp_path):
    paper = 'a' * 24
    folder = tmp_path / 'data/pdf'
    folder.mkdir(parents=True)
    path = folder / f'{paper}.pdf'
    evidence = []
    with pymupdf.open() as pdf:
        for i, (heading, quote) in enumerate([
            ('Abstract', 'This study proposes a symbolic turbulence closure for turbulent channel flows.'),
            ('Methods', 'The simpleFoam solver uses a structured mesh of 120 cells in each direction.'),
            ('Results', 'The proposed model improves the energy flux prediction by 20 percent.'),
            ('Conclusion', 'The model cannot reproduce the baseline velocity at higher Reynolds numbers.'),
        ], 1):
            page = pdf.new_page()
            page.insert_text((50, 80), heading)
            page.insert_text((50, 120), quote)
            evidence.append(dict(category=heading, page=i, quote=quote))
        pdf.save(path, no_new_id=True)
    manifest = tmp_path / 'corpus.json'
    manifest.write_text(json.dumps([dict(paper_id=paper, evidence=evidence,
                                         pdf_sha256=hashlib.sha256(path.read_bytes()).hexdigest())]))
    return manifest


def test_offline_comparison(tmp_path, corpus, monkeypatch, capsys):
    monkeypatch.setattr(cli, 'load_config', lambda _: {'max_text_chars': 1000})
    monkeypatch.setattr(sys, 'argv', ['bibliowatch', 'compare-extractions', '--root',
                                     str(tmp_path), '--corpus', corpus.name])
    assert cli.main() == 0
    report = json.loads(capsys.readouterr().out)
    assert report == comparison.compare_extractions(tmp_path, corpus, 1000)
    profiles = report['articles']['a' * 24]['profiles']
    assert profiles.keys() == comparison.EXTRACTORS.keys()
    assert all(p['selected_chars'] <= 1000 for p in profiles.values())
    assert profiles['baseline']['found'] == 4
    assert profiles['baseline']['pages'] == [1, 2, 3, 4]
    assert not (tmp_path / 'output').exists()


def test_only_exact_citable_evidence():
    text = '[Page 1] The result is 20 percent.\n[Page 2] The result is 10 percent.'
    evidence = [dict(category='results', page=1, quote=q)
                for q in ('20 percent.', '10 percent.', '20 Percent.', 'percent.\n[Page 2]')]
    result = comparison.measure(text, evidence)
    assert result['coverage']['results'] == {'found': 1, 'expected': 4}
    assert result['matches'][0]['passage_ids'] == ['P1']
    assert all(m['status'] == 'not_in_passages' for m in result['matches'][1:])


def test_pdf_changed(tmp_path, corpus):
    next((tmp_path / 'data/pdf').glob('*.pdf')).write_bytes(b'changed')
    with pytest.raises(ValueError, match='Empreinte'):
        comparison.compare_extractions(tmp_path, corpus, 1000)


def test_profile_failure_keeps_other_results(tmp_path, corpus, monkeypatch):
    def fail(path, budget):
        raise ValueError('aucun extrait')
    monkeypatch.setitem(comparison.EXTRACTORS, 'valid', comparison.EXTRACTORS['baseline'])
    monkeypatch.setitem(comparison.EXTRACTORS, 'baseline', fail)
    monkeypatch.setitem(comparison.EXTRACTORS, 'bw007', lambda *_: ('a' * 1001, 'partial'))
    report = comparison.compare_extractions(tmp_path, corpus, 1000)
    profiles = report['articles']['a' * 24]['profiles']
    assert profiles['baseline']['status'] == 'error'
    assert profiles['bw007']['status'] == 'over_budget'
    assert profiles['valid']['status'] == 'ok'
    assert report['summary']['baseline'] == dict(successful=0, attempted=1, found=0,
                                                expected=4, selected_chars=0)


@pytest.mark.parametrize('bad', [None, [], [{'paper_id': '../pdf'}],
                                [{'paper_id': 'a' * 24, 'evidence': []}]])
def test_invalid_manifest(tmp_path, bad):
    manifest = tmp_path / 'bad.json'
    manifest.write_text(json.dumps(bad))
    with pytest.raises(ValueError):
        comparison.compare_extractions(tmp_path, manifest, 1000)
