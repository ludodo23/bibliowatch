from bibliowatch.core import Paper,normalize_doi,dedup,connect,write_note
from bibliowatch.sources import abstract

def test_doi(): assert normalize_doi('https://doi.org/10.123/X')=='10.123/x'
def test_dedup():
    a=Paper('Test',doi='10.1/a'); b=Paper('Test',abstract='abc'); result=dedup([a,b]); assert len(result)==1 and result[0].abstract=='abc'
def test_distinct_doi(): assert len(dedup([Paper('Test',doi='10.1/a'),Paper('Test',doi='10.1/b')]))==2
def test_abstract(): assert abstract({'world':[1],'hello':[0]})=='hello world'
def test_note(tmp_path):
    p=write_note(tmp_path,'note','original'); write_note(tmp_path,'note','new'); assert p.read_text()=='original'
def test_db(tmp_path):
    db=connect(tmp_path/'test.db'); assert db.execute('SELECT count(*) FROM runs').fetchone()[0]==0; db.close()
