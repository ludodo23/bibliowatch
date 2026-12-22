import json
from unittest.mock import Mock

import pymupdf
import pytest
import requests

from bibliowatch import benchmark as b


def response(**data):
    result = Mock()
    result.json.return_value = data
    return result


@pytest.fixture
def local(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setenv('LLM_BASE_URL', 'https://external.invalid')
    with pymupdf.open() as pdf:
        page = pdf.new_page()
        page.insert_text((50, 80), 'This study proposes a symbolic turbulence closure for turbulent channel flows.')
        pdf.save('test.pdf')
    session = Mock()
    session.get.return_value = response(models=[dict(name='qwen2.5:7b', digest='abc')])
    monkeypatch.setattr(requests.Session, '__enter__', lambda self: session)
    return session


def completion(raw, reason='stop'):
    return response(done=True, done_reason=reason, message={'content': raw},
                    prompt_eval_count=1080, eval_count=75)


def test_matrix(local, tmp_path):
    local.post.return_value = completion(json.dumps(dict(
        objectif=[dict(affirmation='Proposer une fermeture.', passage_id='P1')],
        methode=[dict(affirmation='Test rejeté', passage_id='P99')])))
    assert b.main(['test.pdf', '--repeat', '3', '--budgets', '3000', '5000', '7500', '10000']) == 0
    assert local.post.call_count == 12
    assert local.post.call_args.args == ('http://127.0.0.1:11434/api/chat',)
    assert local.post.call_args.kwargs['allow_redirects'] is False
    assert local.trust_env is False
    folder = next((tmp_path / 'output/benchmark').iterdir())
    report = json.loads((folder / 'rapport.json').read_text())
    assert report['successes'] == 12
    assert len(list(folder.glob('fiche*.md'))) == 12
    assert report['trials'][0]['rejected']['citations_rejetees'] == 1
    assert '12/12' in (folder / 'rapport.md').read_text(encoding='utf-8')
    assert not (tmp_path / 'data').exists()


@pytest.mark.parametrize('raw, reason, status', [
    ('{', 'length', 'truncated'),
    ('{', 'stop', 'invalid_json'),
    ('{"methode":["bad"]}', 'stop', 'invalid_schema'),
    ('{"objectif":[{"affirmation":"A","passage_id":"P99"}]}', 'stop', 'no_evidence'),
])
def test_failure(local, tmp_path, raw, reason, status):
    local.post.side_effect = [completion(raw, reason), requests.Timeout()]
    assert b.main(['test.pdf', '--repeat', '2']) == 1
    report = json.loads(next(tmp_path.rglob('rapport.json')).read_text())
    assert [r['status'] for r in report['trials']] == [status, 'Timeout']
    assert report['trials'][0]['completion_tokens'] == 75
    assert not list(tmp_path.rglob('fiche*.md'))


def test_unknown_model(local):
    assert b.main(['test.pdf', '--model', 'absent']) == 1
    local.post.assert_not_called()


def test_combined_scientific_profiles(local, tmp_path, monkeypatch):
    monkeypatch.setitem(b.EXTRACTORS, 'test-profile', b.EXTRACTORS['baseline'])
    monkeypatch.setitem(b.ANALYSIS_PROMPTS, 'test-prompt', 'Consigne de test')
    local.post.return_value = completion(json.dumps(dict(
        objectif=[dict(affirmation='Proposer une fermeture.', passage_id='P1')])))
    assert b.main(['test.pdf', '--profile', 'test-profile', '--analysis-prompt', 'test-prompt']) == 0
    report = json.loads(next(tmp_path.rglob('rapport.json')).read_text())
    assert report['analysis_prompt'] == 'test-prompt'
    assert report['profile'] == 'test-profile'
    system = local.post.call_args.kwargs['json']['messages'][0]['content']
    assert system.startswith(b.ANALYSIS_PROMPTS['test-prompt'])
