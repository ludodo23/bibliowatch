from contextlib import closing
from unittest.mock import Mock, call

import pytest

from bibliowatch import pipeline
from bibliowatch.core import Paper,connect

def test_pipeline(tmp_path,monkeypatch):
    class FakeLLM:
        def __init__(self,limit): pass
        def score(self,p,t): return 90,'pertinent'
        def ask(self,*args): return 'Synthèse de test'
    class FakeZotero:
        def collection(self,name): return 'COL'
        def import_paper(self,p,c): return 'KEY'
    monkeypatch.setattr(pipeline,'LLM',FakeLLM); monkeypatch.setattr(pipeline,'Zotero',FakeZotero)
    monkeypatch.setitem(pipeline.SOURCES,'fake',lambda *a:[Paper('Test',doi='10.1/a',abstract='Texte')])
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
    llm.ask.return_value = 'Synthèse de test'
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
