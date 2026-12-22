"""Chargement local des méthodes scientifiques, indépendant du client LLM."""
import json
import re
from dataclasses import dataclass
from pathlib import Path, PureWindowsPath

import yaml
from jsonschema import Draft202012Validator
from jsonschema.exceptions import SchemaError


class SkillError(ValueError):
    """Un skill absent ou invalide ne doit pas servir à une analyse."""


@dataclass(frozen=True)
class Skill:
    name: str
    version: str
    inputs: tuple[str, ...]
    outputs: tuple[str, ...]
    instructions: str
    schemas: dict[str, dict]
    resources: dict[str, str]


class _MetadataLoader(yaml.SafeLoader):
    def construct_mapping(self, node, deep=False):
        result = super().construct_mapping(node, deep)
        if len(result) != len(node.value):
            raise SkillError('clé YAML dupliquée')
        return result


_NAME = re.compile(r'[a-z0-9]+(?:-[a-z0-9]+)*')
_FIELD = re.compile(r'[a-zA-Z][a-zA-Z0-9_-]*')


def _metadata(markdown):
    lines = markdown.splitlines(keepends=True)
    if not lines or lines[0].strip() != '---':
        raise SkillError('en-tête YAML absent')
    end = next((i for i in range(1, len(lines)) if lines[i].rstrip() == '---'), None)
    if end is None:
        raise SkillError('en-tête YAML non fermé')
    try:
        meta = yaml.load(''.join(lines[1:end]), Loader=_MetadataLoader)
    except (yaml.YAMLError, RecursionError) as exc:
        raise SkillError('en-tête YAML invalide') from exc
    if not isinstance(meta, dict):
        raise SkillError('métadonnées attendues')
    unknown = meta.keys() - {'name', 'version', 'inputs', 'outputs', 'schemas', 'resources'}
    if unknown:
        raise SkillError(f'champ inconnu : {next(iter(unknown))}')
    instructions = ''.join(lines[end + 1:]).strip()
    if not instructions:
        raise SkillError('instructions Markdown absentes')
    return meta, instructions


def _fields(meta, key):
    fields = meta.get(key)
    if (not isinstance(fields, list) or not fields
            or not all(isinstance(f, str) and _FIELD.fullmatch(f) for f in fields)
            or len(set(fields)) != len(fields)):
        raise SkillError(f'{key} : liste non vide de noms distincts attendue')
    return tuple(fields)


def _read(directory, filename):
    # Même syntaxe sur Windows et Linux, y compris pour les chemins imbriqués.
    if not isinstance(filename, str) or any(
        not re.fullmatch(r'[A-Za-z0-9_-][A-Za-z0-9_.-]*', part)
        or part.endswith('.') or PureWindowsPath(part).is_reserved()
        for part in filename.split('/')
    ):
        raise SkillError(f'chemin relatif invalide : {filename!r}')
    path = (directory / filename).resolve()
    if not path.is_relative_to(directory) or not path.is_file():
        raise SkillError(f'fichier absent ou hors du skill : {filename}')
    try:
        return path.read_text(encoding='utf-8-sig')
    except (OSError, UnicodeError) as exc:
        raise SkillError(f'fichier UTF-8 illisible : {filename}') from exc


def _schema(text, filename):
    def invalid_number(value):
        raise SkillError(f'{filename} : nombre JSON invalide ({value})')

    def check_object(pairs):
        obj = dict(pairs)
        if len(obj) != len(pairs):
            raise SkillError(f'{filename} : clé JSON dupliquée')
        for keyword in ('$ref', '$dynamicRef'):
            if keyword in obj and not str(obj[keyword]).startswith('#'):
                raise SkillError(f'{filename} : référence externe interdite')
        return obj

    try:
        schema = json.loads(text, object_pairs_hook=check_object, parse_constant=invalid_number)
        if not isinstance(schema, dict):
            raise SkillError(f'{filename} : objet JSON Schema attendu')
        Draft202012Validator.check_schema(schema)
    except (json.JSONDecodeError, SchemaError, RecursionError) as exc:
        raise SkillError(f'{filename} : schéma JSON invalide') from exc
    return schema


class SkillLoader:
    """Lire les dossiers directs d'un répertoire de skills, sans cache ni réseau."""

    def __init__(self, root='skills'):
        self.root = Path(root).resolve()

    def load(self, name):
        if not isinstance(name, str) or not _NAME.fullmatch(name) or PureWindowsPath(name).is_reserved():
            raise SkillError('nom de skill invalide')
        try:
            directory = (self.root / name).resolve()
            if directory.parent != self.root or directory.name != name or not directory.is_dir():
                raise SkillError('dossier absent ou hors de la racine')
            meta, instructions = _metadata(_read(directory, 'SKILL.md'))
            if meta.get('name') != name:
                raise SkillError('name doit correspondre au dossier')
            version = meta.get('version')
            if not isinstance(version, str) or not re.fullmatch(r'[0-9]+\.[0-9]+\.[0-9]+', version):
                raise SkillError('version attendue au format X.Y.Z')
            inputs = _fields(meta, 'inputs')
            outputs = _fields(meta, 'outputs')
            schemas, resources = {}, {}
            for key, target in [('schemas', schemas), ('resources', resources)]:
                files = meta.get(key, {})
                if not isinstance(files, dict):
                    raise SkillError(f'{key} : correspondance nom et chemin attendue')
                for alias, filename in files.items():
                    if not isinstance(alias, str) or not _FIELD.fullmatch(alias):
                        raise SkillError(f'{key} : alias invalide')
                    text = _read(directory, filename)
                    target[alias] = _schema(text, filename) if key == 'schemas' else text
            return Skill(name, version, inputs, outputs, instructions, schemas, resources)
        except (SkillError, OSError, RuntimeError) as exc:
            raise SkillError(f'Skill {name} : {exc}') from exc

    def load_all(self):
        try:
            return {p.name: self.load(p.name) for p in sorted(self.root.iterdir())
                    if p.is_dir() and not p.name.startswith('.')}
        except OSError as exc:
            raise SkillError(f'Répertoire de skills absent ou illisible : {self.root}') from exc
