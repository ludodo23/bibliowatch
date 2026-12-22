from pathlib import Path
from unittest.mock import Mock
import pytest
import yaml
import openai
from bibliowatch.configuration import load_config, ConfigurationError
from bibliowatch.services import LLM
from bibliowatch.profiles import load_profile

ROOT = Path(__file__).parents[1]


def test_profile_defaults_and_explicit_queries(tmp_path):
    import shutil
    shutil.copytree(ROOT / 'profiles', tmp_path / 'profiles')
    cfg = yaml.safe_load((ROOT / 'config/settings.yaml').read_text(encoding='utf-8'))
    topic = cfg['topics'][0]
    topic.update(profile='cfd-piml', queries=['custom'])
    topic.pop('inclusion', None)
    path = tmp_path / 'config/settings.yaml'
    path.parent.mkdir()
    path.write_text(yaml.safe_dump(cfg))
    result = load_config(path)['topics'][0]
    assert result['queries'] == ['custom']
    assert result['profile_context']['queries'] == ['custom']
    assert result['inclusion'] == result['profile_context']['inclusion']
    topic['profile'] = '../other'
    path.write_text(yaml.safe_dump(cfg))
    with pytest.raises(ConfigurationError, match='profile'):
        load_config(path)


@pytest.mark.parametrize('bad', ['name', 'version', 'scope', 'terminology', 'synthesis'])
def test_invalid_profile(tmp_path, bad):
    data = load_profile(ROOT / 'profiles', 'cfd-piml')
    data[bad] = None
    (tmp_path / 'cfd-piml').mkdir()
    (tmp_path / 'cfd-piml/profile.yaml').write_text(yaml.safe_dump(data))
    with pytest.raises(ValueError, match=bad):
        load_profile(tmp_path, 'cfd-piml')


def test_profile_context_for_all_tasks(monkeypatch):
    client = Mock()
    monkeypatch.setattr(openai, 'OpenAI', lambda **kw: client)
    monkeypatch.setenv('LLM_API_KEY', 'dummy')
    monkeypatch.setenv('LLM_MODEL', 'fake')
    model = LLM(4)
    model.profile = load_profile(ROOT / 'profiles', 'cfd-piml')
    create = client.chat.completions.create
    create.return_value.choices = [Mock(message=Mock(content='{}'))]
    for task, payload in [('score', {}), ('analysis', {}), ('analysis', [])]:
        model.ask('Test', payload, task=task)
        assert 'periodic hills' in create.call_args.kwargs['messages'][0]['content']
    model.profile = None
    model.ask('Test', {})
    assert 'periodic hills' not in create.call_args.kwargs['messages'][0]['content']
