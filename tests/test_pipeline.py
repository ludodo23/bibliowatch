import json
from contextlib import closing
from unittest.mock import Mock, call

import pytest

from bibliowatch import pipeline
from bibliowatch.core import Paper,connect


SOURCE_TEXT = 'Une fermeture de turbulence est inférée à partir de données DNS filtrées.'


def scientific_answer():
    return json.dumps({
        'objectif': [{'affirmation': 'Proposer une fermeture', 'passage_id': 'P1'}],
        'methode': [], 'resultats': [], 'limites': [],
        'pistes': ['Vérifier la transférabilité'],
    }, ensure_ascii=False)


def digest_answer(ids):
    return json.dumps({
        'convergences': [{'affirmation': 'Comparaison à vérifier', 'articles': ids}],
        'divergences': [], 'limites': [], 'pistes': [],
    }, ensure_ascii=False)


def test_pipeline(tmp_path,monkeypatch):
    class FakeLLM:
        def __init__(self,limit): pass
        def score(self,p,t): return 90,'pertinent'
        def ask(self,*args): return scientific_answer()
    class FakeZotero:
        def collection(self,name): return 'COL'
        def import_paper(self,p,c): return 'KEY'
    monkeypatch.setattr(pipeline,'LLM',FakeLLM); monkeypatch.setattr(pipeline,'Zotero',FakeZotero)
    monkeypatch.setitem(pipeline.SOURCES,'fake',lambda *a:[Paper('Test',doi='10.1/a',abstract=SOURCE_TEXT)])
    cfg=dict(max_llm_calls_per_run=10,lookback_days=14,max_results_per_query=10,max_pdf_mb=1,max_text_chars=1000,logseq_pages='pages',topics=[dict(id='test',name='Test',sources=['fake'],queries=['test'],threshold=70,max_selected=5)])
    assert pipeline.run(tmp_path,cfg,True)=='dry-run'; assert not (tmp_path/'pages').exists()
    assert pipeline.run(tmp_path,cfg)=='success'; assert len(list((tmp_path/'pages').glob('*.md')))==2
    db=connect(tmp_path/'data/watch.db'); assert db.execute('SELECT count(*) FROM papers').fetchone()[0]==1; db.close()


@pytest.fixture
def pipeline_config():
    return {
        'max_llm_calls_per_run': 10,
        'lookback_days': 14,
        'max_results_per_query': 10,
        'max_pdf_mb': 1,
        'max_text_chars': 1000,
        'logseq_pages': 'pages',
        'topics': [{
            'id': 'test', 'name': 'Test', 'question': 'Quel article est pertinent ?',
            'sources': ['fake'], 'queries': ['test'], 'threshold': 70, 'max_selected': 2,
        }],
    }


@pytest.fixture
def fake_services(monkeypatch):
    llm = Mock(spec=pipeline.LLM)
    def answer(instruction, data):
        if 'Compare uniquement' in instruction:
            return digest_answer([item['id'] for item in data])
        return scientific_answer()
    llm.ask.side_effect = answer
    monkeypatch.setattr(pipeline, 'fetch_pdf', lambda *args: (None, SOURCE_TEXT, 'abstract'))
    zotero = Mock(spec=pipeline.Zotero)
    zotero.collection.return_value = 'COL'
    zotero.import_paper.return_value = 'KEY'
    monkeypatch.setattr(pipeline, 'LLM', lambda limit: llm)
    monkeypatch.setattr(pipeline, 'Zotero', lambda: zotero)
    return llm, zotero


def test_pipeline_selects_highest_scores_at_or_above_threshold(
    tmp_path, monkeypatch, pipeline_config, fake_services
):
    llm, zotero = fake_services
    papers = {score: Paper(f'Article {score}') for score in (75, 70, 90, 69)}
    scores = {paper.key: score for score, paper in papers.items()}
    llm.score.side_effect = lambda paper, topic: (scores[paper.key], 'Pertinence')
    monkeypatch.setitem(pipeline.SOURCES, 'fake', lambda *args: list(papers.values()))

    assert pipeline.run(tmp_path, pipeline_config) == 'success'

    assert zotero.import_paper.call_args_list == [call(papers[90], 'COL'), call(papers[75], 'COL')]
    with closing(connect(tmp_path / 'data' / 'watch.db')) as db:
        decisions = {row['score']: row['status'] for row in db.execute('SELECT score, status FROM decisions')}
    assert decisions == {90: 'done', 75: 'done', 70: 'eligible', 69: 'excluded'}


@pytest.mark.parametrize('failure', ['source', 'score'])
def test_pipeline_continues_after_failure(
    tmp_path, monkeypatch, pipeline_config, fake_services, failure
):
    llm, zotero = fake_services
    valid_paper = Paper('Article pertinent')
    invalid_paper = Paper('Article au score invalide')
    papers = [valid_paper]
    monkeypatch.setitem(pipeline.SOURCES, 'fake', lambda *args: papers)

    if failure == 'source':
        def unavailable(*args):
            raise RuntimeError('Source indisponible')

        monkeypatch.setitem(pipeline.SOURCES, 'unavailable', unavailable)
        pipeline_config['topics'][0]['sources'].insert(0, 'unavailable')
        llm.score.return_value = (90, 'Pertinent')
        expected_error = 'RuntimeError'
    else:
        papers.insert(0, invalid_paper)
        llm.score.side_effect = [ValueError('Score invalide'), (90, 'Pertinent')]
        expected_error = 'ValueError'

    assert pipeline.run(tmp_path, pipeline_config) == 'partial'

    zotero.import_paper.assert_called_once_with(valid_paper, 'COL')
    expected_decisions = {valid_paper.key: ('done', 'Pertinent')}
    if failure == 'score':
        expected_decisions[invalid_paper.key] = ('error', expected_error)
    with closing(connect(tmp_path / 'data' / 'watch.db')) as db:
        run = db.execute('SELECT status, error, ended FROM runs').fetchone()
        assert (run['status'], run['error']) == ('partial', expected_error)
        assert run['ended']
        decisions = {
            row['paper_id']: (row['status'], row['reason'])
            for row in db.execute('SELECT paper_id, status, reason FROM decisions')
        }
        assert decisions == expected_decisions
        if failure == 'source':
            events = [row['message'] for row in db.execute('SELECT message FROM events')]
            assert 'unavailable: échec RuntimeError' in events


def test_local_pdf_retry_without_rediscovery(tmp_path, monkeypatch, pipeline_config, fake_services):
    llm, zotero = fake_services
    zotero.attachment_mode = 'local'
    paper = Paper('Article PDF')
    papers = [paper]
    llm.score.return_value = (90, 'Pertinent')
    monkeypatch.setitem(pipeline.SOURCES, 'fake', lambda *args: papers)
    def cached_pdf(p, directory, *args):
        path = directory / (p.key + '.pdf')
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b'%PDF-test')
        return path, SOURCE_TEXT, 'texte intégral'
    monkeypatch.setattr(pipeline, 'fetch_pdf', cached_pdf)
    zotero.attach.side_effect = ConnectionError('Zotero fermé')
    assert pipeline.run(tmp_path, pipeline_config) == 'partial'
    with closing(connect(tmp_path / 'data/watch.db')) as db:
        assert db.execute('SELECT count(*) FROM pdf_imports').fetchone()[0] == 0
        assert db.execute('SELECT status FROM decisions').fetchone()[0] == 'done'
    path = tmp_path / 'data/pdf' / (paper.key + '.pdf')
    assert path.is_file()
    papers.clear()
    zotero.attach.reset_mock()
    zotero.attach.side_effect = None
    assert pipeline.run(tmp_path, pipeline_config, dry=True) == 'dry-run'
    zotero.attach.assert_not_called()
    assert pipeline.run(tmp_path, pipeline_config) == 'success'
    zotero.attach.assert_called_once_with('KEY', path)
    with closing(connect(tmp_path / 'data/watch.db')) as db:
        assert tuple(db.execute('SELECT paper_id,zotero_key FROM pdf_imports').fetchone()) == (paper.key, 'KEY')
    zotero.attach.reset_mock()
    assert pipeline.run(tmp_path, pipeline_config) == 'success'
    zotero.attach.assert_not_called()


def test_failed_digest_is_persisted_and_resumed_without_reanalysis(
    tmp_path, monkeypatch, pipeline_config, fake_services
):
    llm, zotero = fake_services
    papers = [Paper('Étude résiliente A', doi='10.1/keep'),
              Paper('Étude résiliente B', doi='10.1/keep-b')]
    llm.score.return_value = (95, 'Pertinent')
    llm.ask.side_effect = [scientific_answer(), scientific_answer(),
                           RuntimeError('429 quota atteint')]
    monkeypatch.setitem(pipeline.SOURCES, 'fake', lambda *args: papers)

    assert pipeline.run(tmp_path, pipeline_config) == 'partial'
    with closing(connect(tmp_path / 'data/watch.db')) as db:
        assert db.execute('SELECT status FROM runs').fetchone()[0] == 'partial'
        assert db.execute('SELECT count(*) FROM pending_digests').fetchone()[0] == 1
        assert db.execute('SELECT count(*) FROM digests').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM papers WHERE analysis IS NOT NULL').fetchone()[0] == 2
        assert db.execute('SELECT count(*) FROM decisions WHERE status="done"').fetchone()[0] == 2
    assert len(list((tmp_path / 'pages').glob('BW Article*.md'))) == 2

    llm.ask.reset_mock()
    llm.ask.side_effect = None
    ids = ['BW Article ' + p.key for p in papers]
    llm.ask.return_value = digest_answer(ids)
    llm.score.reset_mock()
    zotero.reset_mock()

    def no_source(*args):
        raise AssertionError('La reprise ne doit pas interroger les sources')

    monkeypatch.setitem(pipeline.SOURCES, 'fake', no_source)
    assert pipeline.resume_digests(tmp_path, pipeline_config) == 'success'
    llm.ask.assert_called_once()
    assert 'Synthèse transversale' in next((tmp_path / 'pages').glob('BW 2*.md')).read_text(encoding='utf-8')
    llm.score.assert_not_called()
    zotero.import_paper.assert_not_called()
    with closing(connect(tmp_path / 'data/watch.db')) as db:
        assert db.execute('SELECT count(*) FROM pending_digests').fetchone()[0] == 0
        assert db.execute('SELECT count(*) FROM digests').fetchone()[0] == 1
        assert db.execute('SELECT status FROM runs').fetchone()[0] == 'partial'
    assert pipeline.resume_digests(tmp_path, pipeline_config) == 'success'
    llm.ask.assert_called_once()


def test_failed_resume_keeps_pending_digest(tmp_path, monkeypatch, pipeline_config, fake_services):
    llm, _ = fake_services
    papers = [Paper('Étude A'), Paper('Étude B')]
    llm.score.return_value = (99, 'Pertinent')
    llm.ask.side_effect = [scientific_answer(), scientific_answer(),
                           RuntimeError('429'), RuntimeError('429')]
    monkeypatch.setitem(pipeline.SOURCES, 'fake', lambda *args: papers)

    assert pipeline.run(tmp_path, pipeline_config) == 'partial'
    assert pipeline.resume_digests(tmp_path, pipeline_config) == 'partial'
    with closing(connect(tmp_path / 'data/watch.db')) as db:
        assert db.execute('SELECT count(*) FROM pending_digests').fetchone()[0] == 1


def test_compact_digest_preserves_ids_and_limits_analysis():
    data = [{'id': f'paper-{i}', 'title': f'Étude {i}', 'analysis': 'A' * 10000} for i in range(10)]
    compact = pipeline.compact_digest_notes(data)
    assert all(original['id'] == reduced['id'] for original, reduced in zip(data, compact))
    assert all(original['title'] == reduced['title'] for original, reduced in zip(data, compact))
    assert all(len(entry['analysis']) <= 1050 for entry in compact)


def test_resume_recovers_digest_from_legacy_failed_run(
    tmp_path, monkeypatch, pipeline_config, fake_services
):
    """Ancienne V1 : analyses/décisions présentes, synthèse absente."""
    llm, zotero = fake_services
    paper = Paper('Ancienne étude', doi='10.1/legacy')
    from dataclasses import asdict
    import json
    from bibliowatch.core import now
    with closing(connect(tmp_path / 'data/watch.db')) as db:
        db.execute(
            "INSERT INTO runs (id, started, ended, status) VALUES (?,?,?,?)",
            (7, now(), now(), 'failed'),
        )
        db.execute(
            'INSERT INTO papers (id, payload, analysis, basis) VALUES (?,?,?,?)',
            (paper.key, json.dumps(asdict(paper)), 'Fiche existante', 'abstract'),
        )
        db.execute(
            'INSERT INTO decisions (run_id, topic, paper_id, score, reason, status, error) '
            'VALUES (?,?,?,?,?,?,?)',
            (7, 'test', paper.key, 95, 'Pertinent', 'done', ''),
        )
        db.commit()

    assert pipeline.resume_digests(tmp_path, pipeline_config) == 'success'
    llm.score.assert_not_called()
    zotero.import_paper.assert_not_called()

    with closing(connect(tmp_path / 'data/watch.db')) as db:
        assert db.execute('SELECT count(*) FROM pending_digests').fetchone()[0] == 0
        assert db.execute('SELECT run_id FROM digests').fetchone()[0] == 7
    llm.ask.assert_not_called()
    content = next((tmp_path / 'pages').glob('BW 2*.md')).read_text(encoding='utf-8')
    assert 'Synthèse individuelle' in content
    assert '[[BW Article ' + paper.key + ']]' in content


def test_quota_during_scoring_stops_further_llm_requests_and_marks_partial(
    tmp_path, monkeypatch, pipeline_config, fake_services
):
    from bibliowatch.services import LLMQuotaError
    llm, zotero = fake_services
    papers = [Paper(f'Article {i}') for i in range(4)]
    llm.score.side_effect = [(90, 'Pertinent'),
                             LLMQuotaError('Quota LLM temporaire'),
                             AssertionError('Appel de scoring supplémentaire interdit')]
    llm.ask.return_value = 'Analyse'
    monkeypatch.setitem(pipeline.SOURCES, 'fake', lambda *args: papers)

    assert pipeline.run(tmp_path, pipeline_config, dry=True) == 'partial'
    assert llm.score.call_count == 2
    zotero.import_paper.assert_not_called()
    with closing(connect(tmp_path / 'data/watch.db')) as db:
        records = db.execute(
            'SELECT paper_id, status FROM decisions ORDER BY rowid'
        ).fetchall()
        assert len(records) == 2
        assert records[0]['status'] == 'eligible'
        assert records[1]['status'] == 'error'
        assert db.execute('SELECT status FROM runs').fetchone()[0] == 'partial'
        events = [row['message'] for row in db.execute('SELECT message FROM events')]
        assert any('scoring arrêté après quota' in item for item in events)


def test_pipeline_one_article_accepts_partial_json_without_extra_digest_call(
    tmp_path, monkeypatch, pipeline_config, fake_services
):
    llm, zotero = fake_services
    llm.score.return_value = (90, 'Pertinent')
    llm.ask.side_effect = None
    llm.ask.return_value = json.dumps({
        'objectif': {'affirmation': 'Données DNS filtrées', 'passage_id': 'P1'},
    })
    paper = Paper('Étude LES 2D')
    monkeypatch.setitem(pipeline.SOURCES, 'fake', lambda *args: [paper])

    assert pipeline.run(tmp_path, pipeline_config) == 'success'
    llm.ask.assert_called_once()
    content = (tmp_path / 'pages' / ('BW Article ' + paper.key + '.md')).read_text(encoding='utf-8')
    assert 'Données DNS filtrées' in content
    assert 'Source' in content
    digest = next((tmp_path / 'pages').glob('BW 2*.md')).read_text(encoding='utf-8')
    assert 'Synthèse individuelle' in digest
    with closing(connect(tmp_path / 'data/watch.db')) as db:
        assert db.execute('SELECT status FROM decisions').fetchone()[0] == 'done'


def test_zotero_rejection_then_rerun(tmp_path, monkeypatch, pipeline_config, capsys):
    from pyzotero import zotero

    papers = [Paper('RANS', doi='10.1/first', abstract=SOURCE_TEXT),
              Paper('LES', doi='10.1/second', abstract=SOURCE_TEXT)]
    monkeypatch.setitem(pipeline.SOURCES, 'fake', lambda *args: papers)
    llm = Mock(usage=None)
    llm.score.return_value = (90, 'OK')
    llm.ask.side_effect = [scientific_answer(), scientific_answer(),
                           digest_answer(['BW Article ' + p.key for p in papers])]
    monkeypatch.setattr(pipeline, 'LLM', lambda limit: llm)
    monkeypatch.setenv('ZOTERO_LIBRARY_ID', '123')
    monkeypatch.setenv('ZOTERO_API_KEY', 'dummy')
    monkeypatch.setenv('ZOTERO_ATTACHMENT_MODE', 'none')
    client = Mock()
    monkeypatch.setattr(zotero, 'Zotero', lambda *args: client)
    client.everything.side_effect = lambda items: items
    client.collections.return_value = [{'key': 'COL', 'data': {'name': 'BiblioWatch - Test'}}]
    existing = dict(key='ITEM2', version=1, data=dict(DOI=papers[1].doi, collections=['COL']))
    client.top.side_effect = [[], [existing]]
    client.item_template.return_value = {}
    client.create_items.side_effect = [
        {'failed': {'0': {'code': 400, 'message': 'Invalid field PRIVATE_SENTINEL'}}},
        {'successful': {'0': existing}},
        {'successful': {'0': {'key': 'ITEM1'}}},
    ]
    assert pipeline.run(tmp_path, pipeline_config, dry=True) == 'dry-run'
    client.top.assert_not_called()
    assert pipeline.run(tmp_path, pipeline_config) == 'partial'
    note = tmp_path / 'pages' / f'BW Article {papers[1].key}.md'
    assert 'ITEM2' in note.read_text(encoding='utf-8')
    note.write_text('Annotation personnelle', encoding='utf-8')
    assert pipeline.run(tmp_path, pipeline_config) == 'success'
    assert note.read_text(encoding='utf-8') == 'Annotation personnelle'
    assert client.create_items.call_count == 3
    assert llm.ask.call_count == 3
    with closing(connect(tmp_path / 'data/watch.db')) as db:
        assert db.execute('SELECT count(*) FROM papers WHERE zotero_key IS NOT NULL').fetchone()[0] == 2
        assert db.execute("SELECT count(*) FROM decisions WHERE status='done' AND run_id=3").fetchone()[0] == 2
        dump = '\n'.join(db.iterdump())
    out, err = capsys.readouterr()
    assert 'Invalid field' in dump
    assert 'PRIVATE_SENTINEL' not in dump + out + err


def test_budget_stop_preserves_pending_digest(tmp_path, pipeline_config, fake_services, monkeypatch):
    from bibliowatch.budget import BudgetError

    llm, _ = fake_services
    monkeypatch.setitem(pipeline.SOURCES, 'fake', lambda *args: [Paper('Article'), Paper('Autre')])
    llm.score.return_value = (90, 'Pertinent')
    llm.ask.side_effect = [scientific_answer(), scientific_answer(), BudgetError('Budget insuffisant')]
    assert pipeline.run(tmp_path, pipeline_config) == 'partial'
    llm.ask.side_effect = BudgetError('Budget insuffisant')
    assert pipeline.resume_digests(tmp_path, pipeline_config) == 'partial'
    with closing(connect(tmp_path / 'data/watch.db')) as db:
        assert db.execute('SELECT status,error FROM runs').fetchone()[:] == ('partial', 'Budget insuffisant')
        assert db.execute('SELECT count(*) FROM pending_digests').fetchone()[0] == 1
