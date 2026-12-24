import os
from types import SimpleNamespace
from unittest.mock import Mock
import pytest
import openai
from bibliowatch.services import LLM


@pytest.mark.parametrize('content, reason, category', [
    ('{', 'length', 'truncated'), ('{', 'stop', 'json'),
    ('{"methode":["bad"]}', 'stop', 'schema'),
    ('{"methode":[{"affirmation":"Test","passage_id":"P9"}]}', 'stop', 'evidence'),
])
def test_failure_usage(monkeypatch, tmp_path, content, reason, category):
    monkeypatch.delenv('BIBLIOWATCH_CAPTURE_LLM', raising=False)
    monkeypatch.setenv('LLM_API_KEY', 'private-value')
    monkeypatch.setenv('LLM_MODEL', 'fake')
    chat = Mock()
    monkeypatch.setattr(openai, 'OpenAI', lambda **kw: chat)
    model = LLM(2)
    model.diagnostics_dir = tmp_path
    response = chat.chat.completions.create.return_value
    response.choices = [Mock(message=Mock(content=content), finish_reason=reason)]
    response.usage = SimpleNamespace(prompt_tokens=5, completion_tokens=7)
    for capture in [False, True]:
        if capture:
            monkeypatch.setenv('BIBLIOWATCH_CAPTURE_LLM', '1')
        try:
            model.ask('private-value', {'passages':[{'id':'P1','texte':'[Page 1] A long scientific statement.'}]})
        except ValueError:
            assert reason == 'length'
        assert model.last_diagnostic['usage']['total_tokens'] == 12
        assert model.last_diagnostic['category'] == category
        assert len(list(tmp_path.glob('*-raw.json'))) == int(capture)
    assert model.usage['total_tokens'] == 24
    assert all('private-value' not in f.read_text(encoding='utf-8') for f in tmp_path.iterdir())


def test_retention(tmp_path):
    from bibliowatch.diagnostics import save
    old = tmp_path / ('bw-' + 'a'*32 + '-raw.json')
    old.touch()
    os.utime(old, (1, 1))
    save(tmp_path, {'call_id':'b'*32}, [], '')
    assert not old.exists()


def test_rate_limit_has_own_attempt_without_secret(monkeypatch, tmp_path):
    import httpx
    monkeypatch.setenv('LLM_API_KEY', 'private-value')
    monkeypatch.setenv('LLM_MODEL', 'fake')
    chat = Mock()
    monkeypatch.setattr(openai, 'OpenAI', lambda **kw: chat)
    model = LLM(1)
    model.diagnostics_dir = tmp_path
    response = httpx.Response(429, request=httpx.Request('POST', 'https://test.invalid'))
    chat.chat.completions.create.side_effect = openai.RateLimitError(
        'insufficient_quota private-value', response=response, body=None)
    with pytest.raises(RuntimeError):
        model.ask('private-value', {})
    assert model.last_diagnostic['category'] == 'rate_limit'
    assert model.last_diagnostic['http_status'] == 429
    assert 'private-value' not in str(model.last_diagnostic)
