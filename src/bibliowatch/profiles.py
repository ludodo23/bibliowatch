"""Profils scientifiques locaux associés aux thèmes de veille."""
import re
from pathlib import Path
import yaml

LISTS = ('terminology', 'benchmarks', 'queries', 'inclusion', 'exclusion', 'synthesis')


def load_profile(root, name):
    if not isinstance(name, str) or not re.fullmatch('[a-z0-9]+(?:-[a-z0-9]+)*', name):
        raise ValueError('nom de profil invalide')
    root = Path(root).resolve()
    path = (root / name / 'profile.yaml').resolve()
    if not path.is_relative_to(root):
        raise ValueError('profil hors du répertoire')
    try:
        data = yaml.safe_load(path.read_text(encoding='utf-8-sig'))
    except (OSError, yaml.YAMLError, UnicodeError) as exc:
        raise ValueError(f'profil {name} absent ou illisible') from exc
    if not isinstance(data, dict) or data.get('name') != name:
        raise ValueError('name incohérent')
    if set(data) - {'name', 'version', 'scope', *LISTS}:
        raise ValueError('champ de profil inconnu')
    if not isinstance(data.get('version'), str) or not re.fullmatch(r'\d+\.\d+\.\d+', data['version']):
        raise ValueError('version invalide')
    if not isinstance(data.get('scope'), str) or not data['scope'].strip():
        raise ValueError('scope absent')
    for key in LISTS:
        values = data.get(key)
        if not isinstance(values, list) or not values or not all(isinstance(v, str) and v.strip() for v in values):
            raise ValueError(f'{key} : liste de textes non vide attendue')
    return data


def apply_profiles(config, root):
    if not isinstance(config, dict) or not isinstance(config.get('topics'), list):
        return config
    for topic in config['topics']:
        if not isinstance(topic, dict):
            continue
        if 'profile_context' in topic:
            raise ValueError('profile_context est réservé au chargeur')
        if 'profile' in topic:
            profile = load_profile(root, topic['profile'])
            topic['profile_context'] = profile.copy()
            for key in ('queries', 'inclusion', 'exclusion'):
                topic.setdefault(key, profile[key].copy())
                topic['profile_context'][key] = topic[key]
    return config
