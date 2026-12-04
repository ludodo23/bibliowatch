import subprocess
import sys
from pathlib import Path
from unittest.mock import Mock

import pytest

from bibliowatch import cli


@pytest.fixture
def cli_root(tmp_path, monkeypatch):
    config = tmp_path / 'config'
    config.mkdir()
    (config / 'settings.yaml').write_text(
        'logseq_pages: pages\nlookback_days: 14\nmax_results_per_query: 2\n'
        'max_llm_calls_per_run: 10\nmax_pdf_mb: 5\nmax_text_chars: 1000\n'
        'topics:\n  - id: test\n    name: Test\n    question: Question ?\n'
        '    sources: [openalex]\n    queries: [CFD]\n'
        '    threshold: 70\n    max_selected: 2\n', encoding='utf-8'
    )
    monkeypatch.setattr(cli, 'load_dotenv', Mock())
    return tmp_path


@pytest.mark.parametrize('status, flags, expected_code', [
    ('success', [], 0),
    ('dry-run', ['--dry-run'], 0),
    ('partial', [], 1),
])
def test_cli_run_passes_config_and_returns_exit_code(
    cli_root, monkeypatch, status, flags, expected_code
):
    run = Mock(return_value=status)
    monkeypatch.setattr(cli, 'run', run)
    monkeypatch.setattr(sys, 'argv', ['bibliowatch', 'run', '--root', str(cli_root), *flags])

    assert cli.main() == expected_code

    assert run.call_args.args[0] == cli_root
    assert run.call_args.args[1]['lookback_days'] == 14
    assert run.call_args.args[2] == ('--dry-run' in flags)
    cli.load_dotenv.assert_called_once_with(cli_root / '.env')


def test_cli_dashboard_builds_local_streamlit_command(cli_root, monkeypatch):
    launch = Mock(return_value=7)
    run = Mock()
    monkeypatch.setattr(subprocess, 'call', launch)
    monkeypatch.setattr(cli, 'run', run)
    monkeypatch.setattr(sys, 'argv', ['bibliowatch', 'dashboard', '--root', str(cli_root)])

    assert cli.main() == 7

    launch.assert_called_once_with([
        sys.executable, '-m', 'streamlit', 'run', str(Path(cli.__file__).with_name('dashboard.py')),
        '--server.address=127.0.0.1', '--', str(cli_root),
    ])
    run.assert_not_called()

@pytest.mark.parametrize('status, expected_code', [('success', 0), ('partial', 1)])
def test_cli_resume_only_pending_digests(cli_root, monkeypatch, status, expected_code):
    resume = Mock(return_value=status)
    run = Mock()
    monkeypatch.setattr(cli, 'resume_digests', resume)
    monkeypatch.setattr(cli, 'run', run)
    monkeypatch.setattr(sys, 'argv', ['bibliowatch', 'resume', '--root', str(cli_root)])

    assert cli.main() == expected_code

    assert resume.call_args.args[0] == cli_root
    assert resume.call_args.args[1]['lookback_days'] == 14
    run.assert_not_called()

@pytest.mark.parametrize('status, expected', [('success', 0), ('partial', 1)])
def test_cli_sync_pdfs_has_no_llm_or_run(cli_root, monkeypatch, status, expected):
    sync = Mock(return_value=status)
    run = Mock()
    resume = Mock()
    monkeypatch.setattr(cli, 'sync_pdfs', sync)
    monkeypatch.setattr(cli, 'run', run)
    monkeypatch.setattr(cli, 'resume_digests', resume)
    monkeypatch.setattr(sys, 'argv', ['bibliowatch', 'sync-pdfs', '--root', str(cli_root)])

    assert cli.main() == expected
    assert sync.call_args.args[0] == cli_root
    assert sync.call_args.args[1]['lookback_days'] == 14
    run.assert_not_called()
    resume.assert_not_called()
