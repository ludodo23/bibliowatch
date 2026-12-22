import inspect
import sys

import pytest

from bibliowatch import cli, reanalysis
from bibliowatch.scientific import ANALYSIS_INSTRUCTION
from bibliowatch.experiment_options import ANALYSIS_PROMPTS


def test_baseline_unchanged():
    assert ANALYSIS_PROMPTS['baseline'] == ANALYSIS_INSTRUCTION
    assert inspect.signature(reanalysis.reanalyze).parameters['analysis_prompt'].default == 'baseline'



def test_unknown_prompt_rejected_before_io(tmp_path):
    with pytest.raises(ValueError, match='Variante de prompt inconnue'):
        reanalysis.reanalyze(tmp_path, {}, '0' * 24, analysis_prompt='unknown')


def test_cli_rejects_prompt_for_run(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['bibliowatch', 'run', '--analysis-prompt', 'baseline'])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


@pytest.mark.parametrize('variant', [None, 'baseline', 'bw006'])
def test_cli_forwards_prompt(monkeypatch, variant):
    monkeypatch.setitem(ANALYSIS_PROMPTS, "bw006", "Test")
    argv = ['bibliowatch', 'reanalyze', '--paper-id', '0' * 24]
    if variant:
        argv += ['--analysis-prompt', variant]
    monkeypatch.setattr(sys, 'argv', argv)
    monkeypatch.setattr(cli, 'load_config', lambda path: {})
    monkeypatch.setattr(cli, 'load_dotenv', lambda path: None)
    calls = []
    def fake(*args, **kwargs):
        calls.append(kwargs)
        return 'note.md', dict(prompt_tokens=1, completion_tokens=1, total_tokens=2)
    monkeypatch.setattr(cli, 'reanalyze', fake)
    assert cli.main() == 0
    assert calls == ([{'analysis_prompt': variant}] if variant else [{}])


def test_default_extraction_unchanged():
    params = inspect.signature(reanalysis.reanalyze).parameters
    assert params['extraction_profile'].default == 'baseline'
    assert params['trace_passages'].default is False


def test_trace_contains_both_selected_profiles(tmp_path, monkeypatch):
    import json
    from unittest.mock import Mock
    from bibliowatch.core import connect

    paper = 'b' * 24
    folder = tmp_path / 'data/pdf'
    folder.mkdir(parents=True)
    (folder / (paper + '.pdf')).touch()
    with connect(tmp_path / 'data/watch.db') as db:
        db.execute('INSERT INTO papers (id, payload) VALUES (?, ?)', (paper, '{"title":"Test"}'))
    monkeypatch.setitem(ANALYSIS_PROMPTS, 'custom', 'Consigne personnalisée')
    extractor = Mock(return_value=('[Page 3] The structured mesh contains 100 cells.', 'PDF partiel'))
    monkeypatch.setitem(reanalysis.EXTRACTORS, 'test', extractor)
    llm = Mock(usage={})
    llm.ask.return_value = '{"methode":[{"affirmation":"Maillage","passage_id":"P1"}]}'
    monkeypatch.setattr(reanalysis, 'LLM', lambda _: llm)
    reanalysis.reanalyze(tmp_path, dict(max_llm_calls_per_run=1, max_text_chars=1000),
                         paper, extraction_profile='test', analysis_prompt='custom',
                         trace_passages=True)
    extractor.assert_called_once_with(folder / (paper + '.pdf'), 1000)
    assert llm.ask.call_args.args[0] == 'Consigne personnalisée'
    trace = json.loads(next(tmp_path.rglob('*-passages.json')).read_text(encoding='utf-8'))
    assert trace['profile'] == 'test'
    assert trace['analysis_prompt'] == 'custom'
    assert trace['passages'][0]['page'] == '3'
