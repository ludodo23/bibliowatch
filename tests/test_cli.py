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
    (config / 'settings.yaml').write_text('lookback_days: 14\n', encoding='utf-8')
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

    run.assert_called_once_with(cli_root, {'lookback_days': 14}, '--dry-run' in flags)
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

    resume.assert_called_once_with(cli_root, {'lookback_days': 14})
    run.assert_not_called()
