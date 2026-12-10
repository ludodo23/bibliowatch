import inspect
import sys

import pytest

from bibliowatch import cli, reanalysis
from bibliowatch.scientific import ANALYSIS_INSTRUCTION, ANALYSIS_PROMPTS


def test_baseline_unchanged():
    assert ANALYSIS_PROMPTS['baseline'] == ANALYSIS_INSTRUCTION
    assert inspect.signature(reanalysis.reanalyze).parameters['analysis_prompt'].default == 'baseline'


def test_experimental_prompt_extends_baseline():
    assert ANALYSIS_PROMPTS['bw006'].startswith(ANALYSIS_INSTRUCTION)
    assert ANALYSIS_PROMPTS['bw006'] != ANALYSIS_INSTRUCTION


def test_unknown_prompt_rejected_before_io(tmp_path):
    with pytest.raises(ValueError, match='Variante de prompt inconnue'):
        reanalysis.reanalyze(tmp_path, {}, '0' * 24, analysis_prompt='unknown')


def test_cli_rejects_prompt_for_run(monkeypatch):
    monkeypatch.setattr(sys, 'argv', ['bibliowatch', 'run', '--analysis-prompt', 'bw006'])
    with pytest.raises(SystemExit) as exc:
        cli.main()
    assert exc.value.code == 2


@pytest.mark.parametrize('variant', [None, 'baseline', 'bw006'])
def test_cli_forwards_prompt(monkeypatch, variant):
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
