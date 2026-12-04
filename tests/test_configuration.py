from copy import deepcopy
from unittest.mock import Mock
import sys

import pytest

from bibliowatch import cli
from bibliowatch.configuration import ConfigurationError, load_config, validate_config


@pytest.fixture
def valid():
    return {
        'logseq_pages': 'output/pages',
        'lookback_days': 30,
        'max_results_per_query': 2,
        'max_llm_calls_per_run': 30,
        'max_pdf_mb': 30,
        'max_text_chars': 12000,
        'zotero': {'pdf_naming': {'enabled': True, 'template': '{{ title }}'}},
        'topics': [{
            'id': 'cfd_piml', 'name': 'CFD PIML',
            'question': 'Comment améliorer la turbulence ?',
            'sources': ['openalex'], 'queries': ['CFD turbulence'],
            'threshold': 75, 'max_selected': 15,
            'inclusion': ['Turbulence'], 'exclusion': ['Sans CFD'],
        }],
    }


@pytest.mark.parametrize('path, value, fragment', [
    ('lookback_days', None, 'lookback_days'),
    ('max_pdf_mb', True, 'entier attendu'),
    ('max_llm_calls_per_run', 0, 'max_llm_calls_per_run'),
    ('logseq_pages', ' ', 'logseq_pages'),
    ('topics[0].threshold', 101, 'topics[0].threshold'),
    ('topics[0].sources', ['unknown'], 'topics[0].sources[0]'),
    ('topics[0].queries', [], 'topics[0].queries'),
    ('topics[0].enabled', 'false', 'topics[0].enabled'),
    ('topics[0].max_selected', False, 'topics[0].max_selected'),
    ('zotero.attachment_mode', 'webdav', 'zotero.attachment_mode'),
    ('zotero.pdf_naming.enabled', 'yes', 'zotero.pdf_naming'),
    ('zotero.pdf_naming.template', '{{ unknown }}', 'zotero.pdf_naming'),
])
def test_config_reports_precise_field(valid, path, value, fragment):
    config = deepcopy(valid)
    keys = path.replace('topics[0]', 'topics.0').split('.')
    target = config
    for key in keys[:-1]:
        target = target[int(key)] if key.isdigit() else target[key]
    target[keys[-1]] = value
    with pytest.raises(ConfigurationError, match=r'.*') as info:
        validate_config(config)
    assert fragment in str(info.value)


def test_config_rejects_duplicate_topics(valid):
    valid['topics'].append(dict(valid['topics'][0]))
    with pytest.raises(ConfigurationError, match='identifiant dupliqué'):
        validate_config(valid)


def test_optional_zotero_settings_can_be_absent(valid):
    valid.pop('zotero')
    assert validate_config(valid) is valid


@pytest.mark.parametrize('text, expected', [
    ('', 'objet YAML'),
    ('- foo', 'objet YAML'),
    ('topics: [', 'syntaxe YAML invalide'),
])
def test_load_config_rejects_invalid_yaml(tmp_path, text, expected):
    path = tmp_path / 'settings.yaml'
    path.write_text(text, encoding='utf-8')
    with pytest.raises(ConfigurationError, match=expected):
        load_config(path)


def test_cli_refuses_config_before_network(tmp_path, monkeypatch, capsys):
    config = tmp_path / 'config'
    config.mkdir()
    (config / 'settings.yaml').write_text('lookback_days: 14\n', encoding='utf-8')
    fake_run = Mock()
    fake_resume = Mock()
    fake_load_dotenv = Mock()
    monkeypatch.setattr(cli, 'run', fake_run)
    monkeypatch.setattr(cli, 'resume_digests', fake_resume)
    monkeypatch.setattr(cli, 'load_dotenv', fake_load_dotenv)
    monkeypatch.setattr(sys, 'argv', ['bibliowatch', 'run', '--root', str(tmp_path)])
    assert cli.main() == 2
    assert 'logseq_pages' in capsys.readouterr().err
    fake_run.assert_not_called()
    fake_resume.assert_not_called()
    fake_load_dotenv.assert_not_called()


def test_check_config_is_offline(tmp_path, valid, monkeypatch, capsys):
    import yaml
    config_dir = tmp_path / 'config'
    config_dir.mkdir()
    (config_dir / 'settings.yaml').write_text(yaml.safe_dump(valid), encoding='utf-8')
    fake_run = Mock()
    fake_load_dotenv = Mock()
    monkeypatch.setattr(cli, 'run', fake_run)
    monkeypatch.setattr(cli, 'load_dotenv', fake_load_dotenv)
    monkeypatch.setattr(sys, 'argv', ['bibliowatch', 'check-config', '--root', str(tmp_path)])
    assert cli.main() == 0
    assert 'Configuration valide' in capsys.readouterr().out
    fake_run.assert_not_called()
    fake_load_dotenv.assert_not_called()


@pytest.mark.parametrize('key, value', [
    ('score_max_tokens', 0),
    ('analysis_max_tokens', True),
    ('tokens_per_minute', -1),
    ('min_interval_seconds', 'slow'),
    ('min_interval_seconds', -1),
])
def test_llm_settings_reject_invalid_values(valid, key, value):
    valid['llm'] = {key: value}
    with pytest.raises(ConfigurationError, match='llm.' + key):
        validate_config(valid)


def test_llm_settings_accept_documented_options(valid):
    valid['llm'] = {
        'score_max_tokens': 640,
        'analysis_max_tokens': 4096,
        'tokens_per_minute': 8000,
        'min_interval_seconds': 3.0,
    }
    assert validate_config(valid) is valid
