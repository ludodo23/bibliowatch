from unittest.mock import Mock
import pytest
from bibliowatch.recovery import recover, analyze, repair
from bibliowatch.scientific import render_article, source_passages

SOURCE = '[Page 1] The model reproduces a turbulent flow.'
PASSAGES = source_passages(SOURCE)
GOOD = '{"affirmation":"Un fait","passage_id":"P1"}'


def test_syntax_does_not_change_strings():
    assert repair('{"a":",]",}') == '{"a":",]"}'
    result = recover('{"objectif":[' + GOOD + ',]}', SOURCE, PASSAGES)
    assert result['status'] == 'partial'
    assert 'virgule finale' in render_article('Test', '', 'A', 'PDF', result)


def test_partial_is_visible():
    record = recover('{"objectif":[' + GOOD + ',123]}', SOURCE, PASSAGES)
    assert len(record['objectif']) == 1
    assert record['recovery_reasons'] == ['objectif : structure']
    assert 'Réponse partielle' in render_article('Test', '', 'A', 'PDF', record)


def test_one_retry_only():
    llm = Mock(calls=1, limit=2)
    llm.ask.side_effect = ['{', '{"objectif":[' + GOOD + ']}']
    assert analyze(llm, 'task', {}, SOURCE, PASSAGES)['retried']
    assert llm.ask.call_count == 2
    llm.ask.side_effect = ['{', '{']
    with pytest.raises(ValueError):
        analyze(llm, 'task', {}, SOURCE, PASSAGES)
    assert llm.ask.call_count == 4


@pytest.mark.parametrize('raw,limit', [('{', 1), ('{"objectif":[' + GOOD.replace('P1','P9') + ']}', 2)])
def test_no_retry_without_budget_or_evidence(raw, limit):
    llm = Mock(calls=1, limit=limit)
    llm.ask.return_value = raw
    with pytest.raises(ValueError):
        analyze(llm, 'task', {}, SOURCE, PASSAGES)
    llm.ask.assert_called_once()


def test_rejected_format_cached_and_counted(monkeypatch, tmp_path):
    import httpx
    import openai
    from bibliowatch.services import LLM
    monkeypatch.setenv('LLM_API_KEY', 'dummy')
    monkeypatch.setenv('LLM_MODEL', 'fake')
    monkeypatch.setenv('LLM_RESPONSE_FORMAT', 'json_object')
    client = Mock()
    monkeypatch.setattr(openai, 'OpenAI', lambda **kw: client)
    llm = LLM(3)
    llm.diagnostics_dir = tmp_path
    response = httpx.Response(400, request=httpx.Request('POST', 'https://test.invalid'))
    reject = openai.BadRequestError('response_format not supported', response=response, body=None)
    ok = Mock(choices=[Mock(message=Mock(content='{}'))])
    create = client.chat.completions.create
    create.side_effect = [reject, ok, ok]
    assert llm.ask('instruction', {}) == '{}'
    assert llm.ask('instruction', {}) == '{}'
    assert llm.calls == 3
    assert ['response_format' in c.kwargs for c in create.call_args_list] == [True, False, False]
