from unittest.mock import Mock

import httpx
import openai
import pytest

from bibliowatch import services


def rate_limit(message, retry_after=None):
    headers = {'retry-after': str(retry_after)} if retry_after is not None else {}
    response = httpx.Response(429, request=httpx.Request('POST', 'https://test.invalid/chat'), headers=headers)
    return openai.RateLimitError(message, response=response, body=None)


@pytest.fixture
def client(monkeypatch):
    chat = Mock()
    monkeypatch.setattr(openai, 'OpenAI', Mock(return_value=chat))
    monkeypatch.setenv('LLM_API_KEY', 'dummy')
    monkeypatch.setenv('LLM_MODEL', 'fake-model')
    return chat.chat.completions.create


def completion(text='OK'):
    answer = Mock()
    answer.choices = [Mock(message=Mock(content=text))]
    return answer


def test_retries_429_with_retry_after(client, monkeypatch):
    sleep = Mock()
    monkeypatch.setattr('time.sleep', sleep)
    client.side_effect = [rate_limit('429 rate limit', 0.2), completion()]
    llm = services.LLM(limit=1)

    assert llm.ask('instruction', {'title': 'Paper'}) == 'OK'
    assert client.call_count == 2
    sleep.assert_called_once_with(0.2)
    assert llm.calls == 1
    assert openai.OpenAI.call_args.kwargs['max_retries'] == 0


def test_429_retry_text_and_bounded_attempts(client, monkeypatch):
    sleep = Mock()
    monkeypatch.setattr('time.sleep', sleep)
    client.side_effect = rate_limit('Please try again in 4.97s')
    llm = services.LLM(limit=2)

    with pytest.raises(services.LLMQuotaError, match='réessais épuisés'):
        llm.ask('instruction', {})

    assert client.call_count == 3
    assert sleep.call_args_list[0].args[0] == pytest.approx(4.97)
    assert sleep.call_count == 2
    assert llm.calls == 1


@pytest.mark.parametrize('message, error_cls, expected', [
    ('insufficient_quota: billing exhausted', services.LLMQuotaError, 'Quota LLM épuisé'),
    ('Rate limit: Limit 8000, Used 0, Requested 9000', services.LLMPromptTooLarge, 'trop volumineuse'),
])
def test_no_retry_for_non_transient_429(client, monkeypatch, message, error_cls, expected):
    sleep = Mock()
    monkeypatch.setattr('time.sleep', sleep)
    client.side_effect = rate_limit(message)
    llm = services.LLM(limit=1)

    with pytest.raises(error_cls, match=expected):
        llm.ask('instruction', {})

    client.assert_called_once()
    sleep.assert_not_called()


def test_logical_call_cap_is_preserved(client):
    client.return_value = completion()
    llm = services.LLM(limit=1)
    assert llm.ask('instruction', {}) == 'OK'
    with pytest.raises(services.LLMQuotaError, match='Plafond'):
        llm.ask('instruction', {})
    client.assert_called_once()
