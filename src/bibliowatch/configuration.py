"""Validation explicite de config/settings.yaml, sans appel réseau."""

from pathlib import Path
import re
import math

import yaml

from .naming import naming_settings
from .sources import SOURCES


class ConfigurationError(ValueError):
    """Paramètre de configuration manquant ou invalide."""


def _fail(path, reason):
    raise ConfigurationError(f'{path} : {reason}')


def _mapping(value, path):
    if not isinstance(value, dict):
        _fail(path, 'objet YAML attendu')
    return value


def _text(value, path):
    if not isinstance(value, str) or not value.strip():
        _fail(path, 'texte non vide attendu')
    return value


def _amount(value, path):
    if type(value) not in (int, float) or value < 0 or (type(value) is float and not math.isfinite(value)):
        _fail(path, 'montant positif ou nul en USD attendu')


def _number(value, path, *, minimum=0, maximum=None):
    if type(value) is not int:
        _fail(path, 'entier attendu')
    if value < minimum or (maximum is not None and value > maximum):
        interval = f'{minimum} à {maximum}' if maximum is not None else f'au moins {minimum}'
        _fail(path, f'entier attendu : {interval}')
    return value


def _string_list(value, path, *, required=False):
    if not isinstance(value, list):
        _fail(path, 'liste attendue')
    if required and not value:
        _fail(path, 'liste non vide attendue')
    for index, item in enumerate(value):
        _text(item, f'{path}[{index}]')
    return value


def validate_config(config):
    """Valider les champs utilisés par pipeline, CLI et Zotero.

    Ne modifie pas le YAML fourni : les valeurs optionnelles restent prises
    en charge par les valeurs par défaut déjà codées dans les services.
    """
    cfg = _mapping(config, 'config/settings.yaml')
    _text(cfg.get('logseq_pages'), 'logseq_pages')
    for key in ('lookback_days', 'max_results_per_query', 'max_llm_calls_per_run',
                'max_pdf_mb', 'max_text_chars'):
        _number(cfg.get(key), key, minimum=1)

    if 'llm' in cfg:
        llm = _mapping(cfg['llm'], 'llm')
        for key in ('score_max_tokens', 'analysis_max_tokens'):
            if key in llm:
                _number(llm[key], f'llm.{key}', minimum=1, maximum=65536)
        if 'budget' in llm:
            budget = _mapping(llm['budget'], 'llm.budget')
            for key in ('analysis_max_tokens', 'score_max_tokens'):
                if key not in llm:
                    _fail('llm.' + key, 'obligatoire avec un budget')
            limits = {'run_usd', 'month_usd'} & budget.keys()
            if not limits or budget.keys() - {'models', 'run_usd', 'month_usd'}:
                _fail('llm.budget', 'models et plafond run_usd ou month_usd attendus')
            models = _mapping(budget.get('models'), 'llm.budget.models')
            if not models:
                _fail('llm.budget.models', 'tarif manquant')
            for model, rate in models.items():
                path = 'llm.budget.models.' + _text(model, 'llm.budget.models')
                _mapping(rate, path)
                _number(rate.get('context_tokens'), path + '.context_tokens', minimum=1)
                for key in ('input_usd', 'output_usd'):
                    _amount(rate.get(key), path + '.' + key)
            for key in limits:
                _amount(budget[key], 'llm.budget.' + key)
        if 'tokens_per_minute' in llm:
            _number(llm['tokens_per_minute'], 'llm.tokens_per_minute',
                    minimum=0, maximum=10000000)
        if 'min_interval_seconds' in llm:
            value = llm['min_interval_seconds']
            if type(value) not in (int, float) or not 0 <= value <= 3600:
                _fail('llm.min_interval_seconds', 'nombre entre 0 et 3600 attendu')

    topics = cfg.get('topics')
    if not isinstance(topics, list) or not topics:
        _fail('topics', 'liste non vide attendue')
    seen = set()
    for i, raw in enumerate(topics):
        path = f'topics[{i}]'
        topic = _mapping(raw, path)
        topic_id = _text(topic.get('id'), f'{path}.id')
        if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_-]*', topic_id):
            _fail(f'{path}.id', 'utiliser uniquement lettres, chiffres, _ ou -')
        if topic_id in seen:
            _fail(f'{path}.id', f'identifiant dupliqué : {topic_id}')
        seen.add(topic_id)
        _text(topic.get('name'), f'{path}.name')
        _text(topic.get('question'), f'{path}.question')
        if type(topic.get('enabled', True)) is not bool:
            _fail(f'{path}.enabled', 'booléen attendu')
        sources = _string_list(topic.get('sources'), f'{path}.sources', required=True)
        for j, source in enumerate(sources):
            if source not in SOURCES:
                _fail(f'{path}.sources[{j}]',
                      'source inconnue (possibles : ' + ', '.join(sorted(SOURCES)) + ')')
        _string_list(topic.get('queries'), f'{path}.queries', required=True)
        _number(topic.get('threshold'), f'{path}.threshold', minimum=0, maximum=100)
        _number(topic.get('max_selected'), f'{path}.max_selected', minimum=1)
        for key in ('inclusion', 'exclusion'):
            if key in topic:
                _string_list(topic[key], f'{path}.{key}')

    if 'zotero' in cfg:
        zotero = _mapping(cfg['zotero'], 'zotero')
        if 'attachment_mode' in zotero and zotero['attachment_mode'] not in (
            'remote', 'local', 'none'
        ):
            _fail('zotero.attachment_mode', 'valeur attendue : remote, local ou none')
        try:
            naming_settings(zotero)
        except (ValueError, TypeError, AttributeError) as exc:
            _fail('zotero.pdf_naming', str(exc))
    return cfg


def load_config(path):
    """Charger et valider le YAML, avec un message localisable en cas d'erreur."""
    path = Path(path)
    try:
        data = yaml.safe_load(path.read_text(encoding='utf-8'))
    except OSError as exc:
        raise ConfigurationError(f'{path} : fichier introuvable ou inaccessible') from exc
    except yaml.YAMLError as exc:
        location = getattr(exc, 'problem_mark', None)
        line = f' ligne {location.line + 1}' if location else ''
        raise ConfigurationError(f'{path} : syntaxe YAML invalide{line}') from exc
    from .profiles import apply_profiles
    try:
        apply_profiles(data, path.parent.parent / 'profiles')
    except (ValueError, RuntimeError) as exc:
        raise ConfigurationError(f'profile : {exc}') from exc
    return validate_config(data)
