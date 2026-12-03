from dataclasses import dataclass, asdict
from pathlib import Path
import hashlib, re, json, sqlite3, os
from datetime import datetime, timezone

@dataclass
class Paper:
    title: str
    doi: str = ''
    uid: str = ''
    abstract: str = ''
    authors: list = None
    date: str = ''
    journal: str = ''
    url: str = ''
    pdf: str = ''
    source: str = ''
    @property
    def key(self):
        value = normalize_doi(self.doi) or re.sub(r'\W+', '', self.title.casefold())
        return hashlib.sha256(value.encode()).hexdigest()[:24]

def normalize_doi(s):
    return re.sub(r'^(https?://(dx\.)?doi\.org/|doi:\s*)', '', (s or '').strip(), flags=re.I).lower()

def dedup(papers):
    result = {}
    titles = {}
    for p in papers:
        title = re.sub(r'\W+', '', p.title.casefold())
        key = p.key
        oldkey = titles.get(title)
        if oldkey and oldkey != key and (not p.doi or not result[oldkey].doi):
            old = result.pop(oldkey)
            if not p.doi: p, old = old, p
            for f in ('abstract','pdf','doi','authors','journal','url'):
                if not getattr(p,f): setattr(p,f,getattr(old,f))
            key = p.key
        if key in result:
            old = result[key]
            for f in ('abstract','pdf','authors','journal','url'):
                if not getattr(old,f): setattr(old,f,getattr(p,f))
        else: result[key] = p
        titles[title] = key
    return list(result.values())

def now(): return datetime.now(timezone.utc).isoformat()

def connect(path):
    Path(path).parent.mkdir(parents=True,exist_ok=True)
    db=sqlite3.connect(path,timeout=30)
    db.row_factory=sqlite3.Row
    db.executescript('''PRAGMA journal_mode=WAL;
    CREATE TABLE IF NOT EXISTS runs(id INTEGER PRIMARY KEY, started TEXT, ended TEXT, status TEXT, error TEXT);
    CREATE TABLE IF NOT EXISTS papers(id TEXT PRIMARY KEY, payload TEXT, zotero_key TEXT, analysis TEXT, basis TEXT);
    CREATE TABLE IF NOT EXISTS decisions(run_id INTEGER, topic TEXT, paper_id TEXT, score INTEGER, reason TEXT, status TEXT, error TEXT, PRIMARY KEY(run_id,topic,paper_id));
    CREATE TABLE IF NOT EXISTS events(run_id INTEGER, at TEXT, message TEXT);
    CREATE TABLE IF NOT EXISTS digests(run_id INTEGER, topic TEXT, path TEXT, PRIMARY KEY(run_id,topic));
    CREATE TABLE IF NOT EXISTS pending_digests(
        run_id INTEGER, topic TEXT, topic_name TEXT, notes_json TEXT,
        PRIMARY KEY(run_id,topic)
    );''')
    return db

def write_note(directory, name, content):
    directory=Path(directory); directory.mkdir(parents=True,exist_ok=True)
    path=directory/(name+'.md')
    # Never overwrite an existing note, including user edits.
    if path.exists(): return path
    tmp=path.with_suffix('.tmp'); tmp.write_text(content,encoding='utf-8'); os.replace(tmp,path)
    return path

def bullets(text):
    return '\n'.join('- '+line.strip().lstrip('- ').strip() for line in text.splitlines() if line.strip())
