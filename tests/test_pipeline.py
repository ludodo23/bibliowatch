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
