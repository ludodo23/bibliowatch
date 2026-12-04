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

    with pytest.raises(services.LLMQuotaError, match='trois tentatives'):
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


def test_groq_scoring_uses_low_reasoning_and_token_cap(client, monkeypatch):
    monkeypatch.setenv('LLM_BASE_URL', 'https://api.groq.com/openai/v1')
    monkeypatch.setenv('LLM_MODEL', 'openai/gpt-oss-120b')
    client.return_value = completion('{"score": 85, "reason": "Concerne RANS"}')
    llm = services.LLM(limit=3)
    llm.configure({'tokens_per_minute': 0, 'min_interval_seconds': 0})
    from bibliowatch.core import Paper

    assert llm.score(Paper('RANS ML'), {'question': 'RANS ?', 'inclusion': []}) == (85, 'Concerne RANS')
    arguments = client.call_args.kwargs
    assert arguments['reasoning_effort'] == 'low'
    assert arguments['max_completion_tokens'] == 640
    assert arguments['response_format'] == {'type': 'json_object'}

    llm.ask('Analyse scientifique', {'text': 'Test'})
    assert client.call_args.kwargs['reasoning_effort'] == 'medium'
    assert client.call_args.kwargs['max_completion_tokens'] == 4096


def test_generic_openai_provider_receives_no_groq_options(client, monkeypatch):
    monkeypatch.setenv('LLM_BASE_URL', 'https://openai.example.test/v1')
    client.return_value = completion()
    llm = services.LLM(limit=3)
    llm.ask('instruction', {})
    assert set(client.call_args.kwargs) == {'model', 'messages'}


def test_usage_includes_reasoning_and_is_not_double_counted(client, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setenv('LLM_BASE_URL', 'https://api.groq.com/openai/v1')
    monkeypatch.setenv('LLM_MODEL', 'openai/gpt-oss-120b')
    response = completion('{"score": 75, "reason": "Pertinent"}')
    response.usage = SimpleNamespace(
        prompt_tokens=119, completion_tokens=288,
        completion_tokens_details=SimpleNamespace(reasoning_tokens=199),
    )
    client.return_value = response
    llm = services.LLM(limit=3)
    llm.configure({'tokens_per_minute': 0, 'min_interval_seconds': 0})
    assert llm.ask('instruction', {}) == '{"score": 75, "reason": "Pertinent"}'
    assert llm.usage == {
        'prompt_tokens': 119, 'completion_tokens': 288,
        'reasoning_tokens': 199, 'total_tokens': 407,
    }


def test_groq_paces_sequential_requests(client, monkeypatch):
    monkeypatch.setenv('LLM_BASE_URL', 'https://api.groq.com/openai/v1')
    monkeypatch.setenv('LLM_MODEL', 'openai/gpt-oss-120b')
    clock = [100.0]
    sleeps = []

    def advance(seconds):
        sleeps.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr('time.monotonic', lambda: clock[0])
    monkeypatch.setattr('time.sleep', advance)
    client.return_value = completion()
    llm = services.LLM(limit=3)
    llm.configure({'tokens_per_minute': 0, 'min_interval_seconds': 3})
    llm.ask('instruction', {})
    llm.ask('instruction', {})
    assert sleeps == [3.0]


def test_retry_after_over_bounded_wait_is_reported_without_sleep(client, monkeypatch):
    sleep = Mock()
    monkeypatch.setattr('time.sleep', sleep)
    client.side_effect = rate_limit('quota temporaire', 3600)
    llm = services.LLM(limit=3)
    with pytest.raises(services.LLMQuotaError, match='3600s'):
        llm.ask('instruction', {})
    client.assert_called_once()
    sleep.assert_not_called()


def test_groq_token_budget_delays_next_call(client, monkeypatch):
    from types import SimpleNamespace
    monkeypatch.setenv('LLM_BASE_URL', 'https://api.groq.com/openai/v1')
    monkeypatch.setenv('LLM_MODEL', 'openai/gpt-oss-120b')
    clock = [100.0]
    sleeps = []

    def advance(seconds):
        sleeps.append(seconds)
        clock[0] += seconds

    monkeypatch.setattr('time.monotonic', lambda: clock[0])
    monkeypatch.setattr('time.sleep', advance)
    response = completion()
    response.usage = SimpleNamespace(prompt_tokens=500, completion_tokens=600,
                                     completion_tokens_details=None)
    client.return_value = response
    llm = services.LLM(limit=3)
    llm.configure({'tokens_per_minute': 1250, 'min_interval_seconds': 0,
                   'score_max_tokens': 200})
    llm.ask('score', {'text': 'short'}, task='score')
    llm.ask('score', {'text': 'short'}, task='score')
    assert sleeps and sleeps[-1] >= 59
    assert client.call_count == 2


def test_empty_groq_response_is_not_valid_scoring(client, monkeypatch):
    monkeypatch.setenv('LLM_BASE_URL', 'https://api.groq.com/openai/v1')
    monkeypatch.setenv('LLM_MODEL', 'openai/gpt-oss-120b')
    client.return_value = completion('')
    llm = services.LLM(limit=3)
    llm.configure({'tokens_per_minute': 0, 'min_interval_seconds': 0})
    with pytest.raises(ValueError, match='Réponse LLM vide'):
        llm.ask('Score', {}, task='score')
