"""Recette sans Groq/OpenAlex/Zotero réel pour sync-pdfs."""
from contextlib import closing
from unittest.mock import Mock

import pytest

from bibliowatch import pipeline
from bibliowatch.core import Paper, connect


@pytest.fixture
def local_root(tmp_path):
    data = tmp_path / 'data'
    (data / 'pdf').mkdir(parents=True)
    papers = [Paper('Article A', doi='10.1/a'), Paper('Article B', doi='10.1/b')]
    with closing(connect(data / 'watch.db')) as db:
        for index, paper in enumerate(papers):
            db.execute('INSERT INTO papers (id, payload, zotero_key) VALUES (?, ?, ?)',
                       (paper.key, '{}', f'ZOT{index}'))
            (data / 'pdf' / (paper.key + '.pdf')).write_bytes(b'%PDF-test')
        db.commit()
    return tmp_path, papers


def test_sync_pdfs_recovers_pending_and_is_idempotent(local_root, monkeypatch):
    root, papers = local_root
    zotero = Mock()
    monkeypatch.setattr(pipeline, 'Zotero', Mock(return_value=zotero))
    # Sans LLM, OpenAlex, extraction de PDF ou synthèse.
    monkeypatch.setattr(pipeline, 'LLM', lambda *args: pytest.fail('LLM appelé'))
    monkeypatch.setattr(pipeline, 'fetch_pdf', lambda *args: pytest.fail('PDF téléchargé'))
    monkeypatch.setitem(
        pipeline.SOURCES, 'openalex', lambda *args: pytest.fail('OpenAlex appelé')
    )
    cfg = {'zotero': {'attachment_mode': 'local'}}
    assert pipeline.sync_pdfs(root, cfg) == 'success'
    assert zotero.attach.call_count == 2
    with closing(connect(root / 'data/watch.db')) as db:
        assert db.execute('SELECT count(*) FROM pdf_imports').fetchone()[0] == 2
        assert db.execute('SELECT count(*) FROM runs').fetchone()[0] == 0
    zotero.reset_mock()
    assert pipeline.sync_pdfs(root, cfg) == 'success'
    zotero.attach.assert_not_called()


def test_sync_pdfs_continues_after_attachment_failure(local_root, monkeypatch):
    root, papers = local_root
    zotero = Mock()
    zotero.attach.side_effect = [ConnectionError('Desktop fermé'), None]
    monkeypatch.setattr(pipeline, 'Zotero', Mock(return_value=zotero))
    cfg = {'zotero': {'attachment_mode': 'local'}}
    assert pipeline.sync_pdfs(root, cfg) == 'partial'
    with closing(connect(root / 'data/watch.db')) as db:
        rows = db.execute('SELECT paper_id FROM pdf_imports').fetchall()
        assert len(rows) == 1
        assert rows[0]['paper_id'] == papers[1].key
    zotero.attach.reset_mock()
    zotero.attach.side_effect = None
    assert pipeline.sync_pdfs(root, cfg) == 'success'
    zotero.attach.assert_called_once_with(
        'ZOT0', root / 'data/pdf' / (papers[0].key + '.pdf')
    )


def test_sync_pdfs_skips_missing_pdf_or_missing_zotero_key(local_root, monkeypatch):
    root, papers = local_root
    (root / 'data/pdf' / (papers[1].key + '.pdf')).unlink()
    with closing(connect(root / 'data/watch.db')) as db:
        db.execute('UPDATE papers SET zotero_key=NULL WHERE id=?', (papers[0].key,))
        db.commit()
    zotero_class = Mock()
    monkeypatch.setattr(pipeline, 'Zotero', zotero_class)
    assert pipeline.sync_pdfs(root, {'zotero': {'attachment_mode': 'local'}}) == 'success'
    zotero_class.assert_not_called()


@pytest.mark.parametrize('mode', ['remote', 'none'])
def test_sync_pdfs_requires_local_mode(local_root, monkeypatch, mode):
    root, _ = local_root
    zotero_class = Mock()
    monkeypatch.setattr(pipeline, 'Zotero', zotero_class)
    assert pipeline.sync_pdfs(root, {'zotero': {'attachment_mode': mode}}) == 'partial'
    zotero_class.assert_not_called()
    with closing(connect(root / 'data/watch.db')) as db:
        table = db.execute(
            "SELECT name FROM sqlite_master WHERE name='pdf_imports'"
        ).fetchone()
        assert table is None


def test_sync_pdfs_existing_attachment_verification_is_delegated(local_root, monkeypatch):
    """La méthode Zotero.attach vérifie déjà les enfants avant upload."""
    root, papers = local_root
    zotero = Mock()
    monkeypatch.setattr(pipeline, 'Zotero', Mock(return_value=zotero))
    assert pipeline.sync_pdfs(root, {'zotero': {'attachment_mode': 'local'}}) == 'success'
    assert {call.args[0] for call in zotero.attach.call_args_list} == {'ZOT0', 'ZOT1'}


def test_sync_pdfs_unavailable_zotero_preserves_files(local_root, monkeypatch):
    root, papers = local_root
    monkeypatch.setattr(pipeline, 'Zotero', Mock(side_effect=ConnectionError('offline')))
    assert pipeline.sync_pdfs(root, {'zotero': {'attachment_mode': 'local'}}) == 'partial'
    assert all((root / 'data/pdf' / (p.key + '.pdf')).is_file() for p in papers)
    with closing(connect(root / 'data/watch.db')) as db:
        assert db.execute('SELECT count(*) FROM pdf_imports').fetchone()[0] == 0
