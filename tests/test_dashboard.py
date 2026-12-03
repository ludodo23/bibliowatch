import runpy
import sys
from contextlib import closing, nullcontext
from unittest.mock import Mock

import pytest

from bibliowatch.core import connect


@pytest.fixture
def render_dashboard(tmp_path, monkeypatch):
    def render(page):
        ui = Mock()
        ui.sidebar.radio.return_value = page
        ui.columns.side_effect = lambda count: [Mock() for _ in range(count)]
        ui.expander.side_effect = lambda label: nullcontext()
        monkeypatch.setitem(sys.modules, 'streamlit', ui)
        monkeypatch.setattr(sys, 'argv', ['dashboard.py', str(tmp_path)])
        runpy.run_module('bibliowatch.dashboard', run_name='__main__')
        return ui

    return render


def test_dashboard_shows_empty_overview(render_dashboard):
    ui = render_dashboard('Vue globale')

    ui.info.assert_called_once_with('Aucune exécution. Lancez bibliowatch run.')
    ui.columns.assert_called_once_with(4)
    ui.dataframe.assert_not_called()


def test_dashboard_shows_latest_run_with_its_decisions(tmp_path, render_dashboard):
    with closing(connect(tmp_path / 'data' / 'watch.db')) as db:
        db.executemany('INSERT INTO runs (id, status) VALUES (?, ?)', [(1, 'partial'), (2, 'success')])
        db.executemany(
            'INSERT INTO decisions (run_id, topic, paper_id, status) VALUES (?, ?, ?, ?)',
            [(1, 'veille', 'old', 'error'), (2, 'veille', 'new', 'done')],
        )
        db.commit()

    ui = render_dashboard('Vue globale')

    label, run = ui.write.call_args.args
    assert label == 'Dernière exécution'
    assert (run['id'], run['status']) == (2, 'success')
    ui.dataframe.assert_called_once_with([{'status': 'done', 'nombre': 1}])


@pytest.mark.parametrize('content', [None, '# Synthèse de veille'])
def test_dashboard_shows_digest_or_missing_file_message(tmp_path, render_dashboard, content):
    path = tmp_path / 'digest.md'
    if content is not None:
        path.write_text(content, encoding='utf-8')
    with closing(connect(tmp_path / 'data' / 'watch.db')) as db:
        db.execute('INSERT INTO digests VALUES (?, ?, ?)', (1, 'veille', str(path)))
        db.commit()

    ui = render_dashboard('Synthèses')

    ui.expander.assert_called_once_with('veille — exécution 1')
    ui.markdown.assert_called_once_with(content if content is not None else 'Fichier absent')

def test_dashboard_displays_logo_without_exposing_return_value(tmp_path, render_dashboard):
    assets = tmp_path / 'assets'
    assets.mkdir()
    logo = assets / 'bibliowatch-logo.svg'
    logo.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding='utf-8')

    ui = render_dashboard('Vue globale')

    ui.set_page_config.assert_called_once_with(
        page_title='BiblioWatch', page_icon='📚', layout='wide'
    )
    ui.image.assert_called_once_with(str(logo), width=130)
    ui.write.assert_not_called()


def test_dashboard_without_logo_uses_fallback_icon(render_dashboard):
    ui = render_dashboard('Vue globale')

    ui.set_page_config.assert_called_once_with(
        page_title='BiblioWatch', page_icon='📚', layout='wide'
    )
    ui.image.assert_not_called()

def test_dashboard_uses_separate_favicon_and_header_logo(tmp_path, render_dashboard):
    assets = tmp_path / 'assets'
    assets.mkdir()
    logo = assets / 'bibliowatch-logo.svg'
    favicon = assets / 'bibliowatch-favicon.svg'
    logo.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding='utf-8')
    favicon.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding='utf-8')

    ui = render_dashboard('Vue globale')

    ui.set_page_config.assert_called_once_with(
        page_title='BiblioWatch', page_icon=str(favicon), layout='wide'
    )
    ui.image.assert_called_once_with(str(logo), width=130)


def test_dashboard_favicon_missing_falls_back_to_emoji(tmp_path, render_dashboard):
    assets = tmp_path / 'assets'
    assets.mkdir()
    logo = assets / 'bibliowatch-logo.svg'
    logo.write_text('<svg xmlns="http://www.w3.org/2000/svg"/>', encoding='utf-8')

    ui = render_dashboard('Vue globale')

    ui.set_page_config.assert_called_once_with(
        page_title='BiblioWatch', page_icon='📚', layout='wide'
    )
    ui.image.assert_called_once_with(str(logo), width=130)
