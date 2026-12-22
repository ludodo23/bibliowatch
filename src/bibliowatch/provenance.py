"""Instantané des méthodes réellement sélectionnées pour une veille."""
import hashlib
import json
from pathlib import Path
from .skills import SkillError, SkillLoader
from .core import now


def fingerprint(value):
    return hashlib.sha256(json.dumps(value, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def methods(root):
    local = Path(root) / 'skills'
    bundled = Path(__file__).parent / 'resources/skills'
    prompts, versions = {}, {}
    for key in ('screening', 'article-analysis', 'weekly-review'):
        name = 'scientific-' + key
        directory = local if (local / name).exists() else bundled
        if directory == bundled and not bundled.exists():
            continue  # installation V1 sans catalogue intégré
        skill = SkillLoader(directory).load(name)
        template = skill.resources.get('prompt', '').strip()
        if not template:
            raise SkillError(f'{name} : modèle prompt absent ou vide')
        prompts[key] = skill.instructions + ' ' + template
        versions[name] = dict(version=skill.version, sha256=fingerprint(prompts[key]))
    return prompts, versions


def snapshot(db, run_id, topic, versions, stage):
    profile = topic.get('profile_context')
    manifest = {'skills': versions, 'profile': None}
    if profile:
        manifest['profile'] = dict(name=profile['name'], version=profile['version'],
                                   sha256=fingerprint(profile))
    db.execute('''CREATE TABLE IF NOT EXISTS method_history(
        run_id INTEGER, topic TEXT, stage TEXT, recorded_at TEXT, manifest TEXT)''')
    db.execute('INSERT INTO method_history VALUES (?,?,?,?,?)',
               (run_id, topic['id'], stage, now(), json.dumps(manifest, sort_keys=True)))
    db.commit()
    return manifest
