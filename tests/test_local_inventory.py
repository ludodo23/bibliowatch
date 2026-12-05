"""Inventaire local : tests sans réseau, sans LLM, sans modification de SQLite."""
import json
import sqlite3

import pytest

from bibliowatch.local_inventory import list_local_pdfs


def create_fixture(root):
    data = root / 'data'
    directory = data / 'pdf'
    directory.mkdir(parents=True)
    conn = sqlite3.connect(data / 'watch.db')
    conn.execute('CREATE TABLE papers(id TEXT PRIMARY KEY, payload TEXT)')
    ids = ['a' * 24, 'b' * 24, 'c' * 24]
    conn.executemany('INSERT INTO papers VALUES (?,?)', [
        (ids[0], json.dumps({'title': 'Fermeture RANS', 'doi': '10.1/rans'})),
        (ids[1], json.dumps({'title': 'Lois de paroi', 'doi': '10.1/wall'})),
        (ids[2], json.dumps({'title': 'Sans PDF'})),
    ])
    conn.commit()
    conn.close()
    for ident in ids[:2]:
        (directory / (ident + '.pdf')).write_bytes(b'%PDF-fixture')
    (directory / ('d' * 24 + '.pdf')).write_bytes(b'%PDF-orphan')
    (directory / 'unrelated.pdf').write_bytes(b'%PDF-other')
    return ids


def test_inventory_only_lists_known_locally_cached_pdf(tmp_path):
    ids = create_fixture(tmp_path)
    entries, orphans, absent = list_local_pdfs(tmp_path)
    assert [entry['id'] for entry in entries] == ids[:2]
    assert [entry['title'] for entry in entries] == ['Fermeture RANS', 'Lois de paroi']
    assert entries[0]['doi'] == '10.1/rans'
    assert orphans == ['d' * 24]
    assert absent == 1


def test_inventory_limit_and_read_only_database(tmp_path):
    create_fixture(tmp_path)
    db_path = tmp_path / 'data/watch.db'
    before = db_path.read_bytes()
    entries, _, _ = list_local_pdfs(tmp_path, limit=1)
    assert len(entries) == 1
    assert db_path.read_bytes() == before


def test_inventory_missing_database_has_clear_error(tmp_path):
    with pytest.raises(FileNotFoundError, match='data/watch.db'):
        list_local_pdfs(tmp_path)


def test_inventory_invalid_limit_is_rejected(tmp_path):
    with pytest.raises(ValueError, match='limit'):
        list_local_pdfs(tmp_path, limit=0)


def test_inventory_database_without_pdf_directory(tmp_path):
    path = tmp_path / 'data'
    path.mkdir()
    with sqlite3.connect(path / 'watch.db') as db:
        db.execute('CREATE TABLE papers(id TEXT PRIMARY KEY, payload TEXT)')
        db.execute('INSERT INTO papers VALUES (?,?)',
                   ('a' * 24, json.dumps({'title': 'Sans fichier'})))
    assert list_local_pdfs(tmp_path) == ([], [], 0)
