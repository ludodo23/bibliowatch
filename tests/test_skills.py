import json

import pytest

from bibliowatch.skills import SkillError, SkillLoader


VALID = """---
name: demo
version: "1.0.0"
inputs: [title, abstract]
outputs: [score]
schemas:
  decision: schemas/decision.json
resources:
  prompt: templates/prompt.txt
---
Évaluer le titre.
"""


@pytest.fixture
def folder(tmp_path):
    root = tmp_path / 'skills' / 'demo'
    (root / 'schemas').mkdir(parents=True)
    (root / 'templates').mkdir()
    (root / 'SKILL.md').write_text(VALID, encoding='utf-8-sig')
    (root / 'schemas/decision.json').write_text('{"type":"integer"}')
    (root / 'templates/prompt.txt').write_text('Titre : {{ title }}', encoding='utf-8')
    return root


def test_discovery_relative_to_root_and_reload(folder, monkeypatch):
    monkeypatch.chdir(folder.parent.parent)
    loader = SkillLoader()
    monkeypatch.chdir(folder)
    skill = loader.load_all()['demo']
    assert (skill.name, skill.version) == ('demo', '1.0.0')
    assert skill.inputs == ('title', 'abstract')
    assert skill.outputs == ('score',)
    assert skill.instructions == 'Évaluer le titre.'
    assert skill.schemas == {'decision': {'type': 'integer'}}
    assert skill.resources == {'prompt': 'Titre : {{ title }}'}
    (folder / 'templates/prompt.txt').write_text('Nouvelle consigne')
    assert loader.load('demo').resources['prompt'] == 'Nouvelle consigne'


def test_added_skill_without_optional_files(folder):
    new = folder.parent / 'other'
    new.mkdir()
    (new / 'SKILL.md').write_text('---\nname: other\nversion: 2.0.0\ninputs: [a]\noutputs: [b]\n---\nTest')
    skills = SkillLoader(folder.parent).load_all()
    assert list(skills) == ['demo', 'other']
    assert skills['other'].resources == skills['other'].schemas == {}


@pytest.mark.parametrize('before, after, error', [
    ('---\nname:', 'name:', 'absent'),
    ('---\nÉvaluer', 'Évaluer', 'non fermé'),
    ('name: demo', 'name: other', 'name'),
    ('name: demo', 'name: demo\nname: demo', 'dupliquée'),
    ('name: demo', 'name: [', 'YAML invalide'),
    ('1.0.0', 'latest', 'version'),
    ('[score]', '[]', 'outputs'),
    ('[title, abstract]', '[title, title]', 'inputs'),
    ('[title, abstract]', 'text', 'inputs'),
    ('resources:', 'ressources:', 'inconnu'),
    ('Évaluer le titre.', '', 'instructions'),
    ('templates/prompt.txt', '../secret', 'chemin'),
    ('templates/prompt.txt', 'C:/secret', 'chemin'),
    ('templates/prompt.txt', '/etc/hosts', 'chemin'),
    ('templates/prompt.txt', r'..\secret', 'chemin'),
    ('templates/prompt.txt', 'aux.txt', 'chemin'),
    ('templates/prompt.txt', 'https://example.org', 'chemin'),
])
def test_invalid_metadata(folder, before, after, error):
    (folder / 'SKILL.md').write_text(VALID.replace(before, after), encoding='utf-8')
    with pytest.raises(SkillError, match='demo.*' + error):
        SkillLoader(folder.parent).load_all()


@pytest.mark.parametrize('name', ['../demo', 'a/b', '', 'absent', 'CON'])
def test_bad_name_or_missing_skill(folder, name):
    with pytest.raises(SkillError):
        SkillLoader(folder.parent).load(name)


@pytest.mark.parametrize('path', ['SKILL.md', 'templates/prompt.txt', 'schemas/decision.json'])
def test_missing_file(folder, path):
    (folder / path).unlink()
    with pytest.raises(SkillError, match=path):
        SkillLoader(folder.parent).load('demo')


@pytest.mark.parametrize('schema', ['{', '[]', '{"type":"wrong"}',
                                    '{"$ref":"https://example.org/schema"}'])
def test_invalid_schema(folder, schema):
    (folder / 'schemas/decision.json').write_text(schema)
    with pytest.raises(SkillError, match='decision.json'):
        SkillLoader(folder.parent).load('demo')


def test_no_execution(folder):
    marker = folder / 'executed'
    code = "open('executed', 'w').close()"
    template = folder / 'templates/prompt.txt'
    template.write_text(code)
    assert SkillLoader(folder.parent).load('demo').resources['prompt'] == code
    tag = '!!python/object/apply:builtins.open ' + json.dumps([str(marker), 'w'])
    (folder / 'SKILL.md').write_text(VALID.replace('demo', tag), encoding='utf-8')
    with pytest.raises(SkillError, match='YAML invalide'):
        SkillLoader(folder.parent).load('demo')
    assert not marker.exists()


def test_symlink_escape(folder):
    target = folder.parent / 'private'
    target.write_text('secret')
    link = folder / 'templates/prompt.txt'
    link.unlink()
    try:
        link.symlink_to(target)
    except OSError:
        pytest.skip('Création de liens symboliques indisponible')
    with pytest.raises(SkillError, match='hors du skill'):
        SkillLoader(folder.parent).load('demo')


def test_missing_root(tmp_path):
    with pytest.raises(SkillError, match='Répertoire'):
        SkillLoader(tmp_path / 'absent').load_all()


def test_non_utf8_resource(folder):
    (folder / 'templates/prompt.txt').write_bytes(b'\xff')
    with pytest.raises(SkillError, match='UTF-8'):
        SkillLoader(folder.parent).load('demo')


@pytest.mark.parametrize('metadata', ['[]', 'resources: []', 'schemas: {"bad name": resource}'])
def test_bad_structure(folder, metadata):
    text = VALID.split('schemas:')[0] + metadata + '\n---\nTest'
    if metadata == '[]':
        text = '---\n[]\n---\nTest'
    (folder / 'SKILL.md').write_text(text, encoding='utf-8')
    with pytest.raises(SkillError, match='demo'):
        SkillLoader(folder.parent).load('demo')


@pytest.mark.parametrize('schema', ['{"type":"string","type":"number"}', '{"minimum":NaN}'])
def test_non_standard_json(folder, schema):
    (folder / 'schemas/decision.json').write_text(schema)
    with pytest.raises(SkillError, match='decision.json'):
        SkillLoader(folder.parent).load('demo')
