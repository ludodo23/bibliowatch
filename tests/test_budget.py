from concurrent.futures import ThreadPoolExecutor
from datetime import datetime
from pathlib import Path
from threading import Event
from types import SimpleNamespace
from unittest.mock import Mock

import httpx
import openai
import pytest

from bibliowatch import budget
from bibliowatch.configuration import ConfigurationError, load_config, validate_config
from bibliowatch.services import LLM


@pytest.fixture
def client(tmp_path, monkeypatch):
    monkeypatch.setenv('LLM_API_KEY', 'dummy')
    monkeypatch.setenv('LLM_MODEL', 'modele')
    monkeypatch.setenv('LLM_BASE_URL', 'http://localhost:8000/v1')
    create = Mock()
    monkeypatch.setattr(openai, 'OpenAI', lambda **kw: Mock(chat=Mock(completions=Mock(create=create))))
    cfg = dict(score_max_tokens=10, analysis_max_tokens=20,
               budget=dict(run_usd=0.00014, month_usd=0.0002,
                           models={'modele': dict(input_usd=1, output_usd=2, context_tokens=100)}))

    def start():
        llm = LLM(20)
        llm.diagnostics_dir = tmp_path / 'llm'
        llm.configure(cfg)
        return llm

    create.return_value = answer()
    return start, create, cfg


def answer():
    usage = SimpleNamespace(prompt_tokens=50, completion_tokens=10,
                            completion_tokens_details=SimpleNamespace(reasoning_tokens=6))
    return SimpleNamespace(usage=usage, choices=[SimpleNamespace(message=SimpleNamespace(content='OK'))])


def test_reservation_before_http(client):
    start, create, cfg = client
    cfg['budget']['run_usd'] = 0.000139999
    with pytest.raises(RuntimeError, match='exécution'):
        start().ask('question', {})
    create.assert_not_called()


def test_per_run_and_month_across_clients(client):
    start, create, cfg = client
    llm = start()
    assert llm.ask('question', {}) == 'OK'
    with pytest.raises(RuntimeError, match='exécution'):
        llm.ask('question', {})
    with pytest.raises(RuntimeError, match='mois'):
        start().ask('question', {})
    assert create.call_count == 1


def settings(llm):
    cfg = load_config(Path(__file__).parents[1] / 'config/settings.yaml')
    return dict(cfg, llm=llm)


@pytest.mark.parametrize('value', [-1, True, '1', None, float('inf'), float('nan')])
def test_invalid_prices(client, value):
    _, _, cfg = client
    validate_config(settings(cfg))
    cfg['budget']['models']['modele']['input_usd'] = value
    with pytest.raises(ConfigurationError, match='input_usd'):
        validate_config(settings(cfg))


def test_missing_rate_or_output_bound(client):
    start, create, cfg = client
    cfg['budget']['models'].clear()
    with pytest.raises(budget.BudgetError, match='tarif'):
        start().ask('question', {})
    create.assert_not_called()
    del cfg['analysis_max_tokens']
    with pytest.raises(ConfigurationError, match='analysis_max_tokens'):
        validate_config(settings(cfg))


def test_parallel_and_rollover(client, monkeypatch):
    start, create, cfg = client
    entered, release = Event(), Event()

    def wait(**kw):
        entered.set()
        assert release.wait(5)
        return answer()

    create.side_effect = wait
    clock = Mock()
    monkeypatch.setattr(budget, 'datetime', clock)
    clock.now.return_value = datetime(2026, 12, 31)
    a, b = start(), start()
    with ThreadPoolExecutor() as pool:
        first = pool.submit(a.ask, 'question', {})
        try:
            assert entered.wait(5)
            with pytest.raises(budget.BudgetError, match='mois'):
                b.ask('question', {})
        finally:
            release.set()
        assert first.result() == 'OK'
    clock.now.return_value = datetime(2027, 1, 1)
    assert b.ask('question', {}) == 'OK'
    with pytest.raises(budget.BudgetError, match='exécution'):
        a.ask('question', {})
    assert [r['mois'] for r in budget.summary(a.budget.path)] == ['2027-01', '2026-12']


@pytest.mark.parametrize('unknown', ['timeout', 'missing', 'invalid'])
def test_uncertain_usage_keeps_reservation(client, unknown):
    start, create, _ = client
    llm = start()
    if unknown == 'timeout':
        create.side_effect = TimeoutError
        with pytest.raises(TimeoutError):
            llm.ask('question', {})
    else:
        create.return_value.usage = None if unknown == 'missing' else SimpleNamespace(
            prompt_tokens=-1, completion_tokens=0)
        llm.ask('question', {})
    with pytest.raises(budget.BudgetError):
        start().ask('question', {})
    row, = budget.summary(llm.budget.path)
    assert (row['incertaines'], row['USD']) == (1, 0.00014)
    assert create.call_count == 1


def test_retry_and_truncation(client, monkeypatch):
    start, create, _ = client
    monkeypatch.setattr('time.sleep', Mock())
    response = httpx.Response(429, request=httpx.Request('POST', 'https://test.invalid/chat'))
    truncated = answer()
    truncated.choices[0].finish_reason = 'length'
    create.side_effect = [openai.RateLimitError('429', response=response, body=None), truncated]
    llm = start()
    with pytest.raises(ValueError, match='tronquée'):
        llm.ask('question', {}, task='score')
    assert create.call_count == 2
    row, = budget.summary(llm.budget.path)
    assert (row['entrée'], row['sortie'], row['USD'], row['incertaines']) == (50, 10, 0.00007, 0)


def test_incorrect_bound_recorded_before_stop(client):
    start, create, cfg = client
    cfg['budget']['models']['modele']['context_tokens'] = 5
    llm = start()
    with pytest.raises(budget.BudgetError, match='supérieure'):
        llm.ask('question', {})
    assert budget.summary(llm.budget.path)[0]['USD'] == 0.00007


def test_without_budget_and_unavailable_ledger(client, tmp_path):
    start, create, cfg = client
    enabled = start()
    enabled.budget.path.mkdir()
    with pytest.raises(budget.BudgetError, match='registre'):
        enabled.ask('question', {})
    create.assert_not_called()
    assert budget.summary(enabled.budget.path) == []
    del cfg['budget']
    assert start().ask('question', {}) == 'OK'


def test_month_shared_across_models(client, monkeypatch):
    start, create, cfg = client
    del cfg['budget']['run_usd']
    first = start()
    first.ask('question', {})
    monkeypatch.setenv('LLM_MODEL', 'autre')
    cfg['budget']['models']['autre'] = cfg['budget']['models']['modele']
    second = start()
    with pytest.raises(budget.BudgetError, match='mois'):
        second.ask('question', {})
    # Le score demande une réserve plus petite et reste possible.
    assert second.ask('question', {}, task='score') == 'OK'
    assert {r['modèle'] for r in budget.summary(first.budget.path)} == {'modele', 'autre'}
