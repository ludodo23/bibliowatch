"""Inventaire strictement local des PDF disponibles pour la recette scientifique."""
import json
import re
import sqlite3
from pathlib import Path


def list_local_pdfs(root, limit=30):
    """Retourner (articles avec PDF, PDF sans métadonnées, nombre sans PDF).

    Aucun client externe n'est créé. La base SQLite est ouverte en lecture seule.
    """
    if type(limit) is not int or limit < 1:
        raise ValueError('limit doit être un entier strictement positif')
    root = Path(root)
    db_path = root / 'data' / 'watch.db'
    pdf_dir = root / 'data' / 'pdf'
    if not db_path.is_file():
        raise FileNotFoundError('Base locale absente : data/watch.db')
    if not pdf_dir.is_dir():
        return [], [], 0
    files = sorted(
        p for p in pdf_dir.glob('*.pdf')
        if re.fullmatch(r'[0-9a-f]{24}', p.stem) and p.is_file()
    )
    existing_ids = {p.stem for p in files}
    try:
        # URI SQLite en mode lecture seule pour ne pas modifier la recette.
        with sqlite3.connect(db_path.resolve().as_uri() + '?mode=ro', uri=True) as db:
            rows = db.execute('SELECT id,payload FROM papers ORDER BY id').fetchall()
    except sqlite3.DatabaseError as exc:
        raise ValueError('Base locale SQLite inaccessible ou invalide') from exc
    available = []
    without_pdf = 0
    known_ids = set()
    for paper_id, payload in rows:
        known_ids.add(paper_id)
        if paper_id not in existing_ids:
            without_pdf += 1
            continue
        try:
            metadata = json.loads(payload)
            if not isinstance(metadata, dict):
                metadata = {}
        except (ValueError, TypeError):
            metadata = {}
        available.append({
            'id': paper_id,
            'title': str(metadata.get('title') or 'Titre non renseigné'),
            'doi': str(metadata.get('doi') or ''),
        })
    orphans = sorted(existing_ids - known_ids)
    return available[:limit], orphans, without_pdf
