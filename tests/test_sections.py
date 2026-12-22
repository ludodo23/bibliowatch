import json
from unittest.mock import Mock
from bibliowatch import sections as s


def test_section_resume(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(s,'local_model',lambda *_: 'hash')
    monkeypatch.setitem(s.EXTRACTORS,'test',lambda *_: ('[Page 1] Some synthetic evidence.', 'test'))
    pdf = tmp_path / 'a.pdf'
    pdf.write_bytes(b'pdf')
    cfg = dict(criteria=['mesh'], profile='test', analysis_prompt='baseline', budget=3000)
    client = Mock()
    def response(field):
        raw = {field:[dict(affirmation='Fact',passage_id='P1')] if field != 'limites' else []}
        r = Mock()
        r.json.return_value = dict(message=dict(content=json.dumps(raw)), done=True, eval_count=8)
        return r
    client.post.side_effect = [response(f) for f in ('objectif','objectif','bad','resultats','limites','methode')]
    state, ok = s.run(pdf, cfg, 'test', client)
    assert not ok and client.post.call_count == 5
    assert s.run(pdf, cfg, 'test', client) == (state, True)
    assert s.run(pdf, cfg, 'test', client) == (state, True)
    assert client.post.call_count == 6
    report = json.loads(state.read_text(encoding='utf-8'))
    assert len(report['split_facts']) == 1
    assert report['split_facts'][0]['page'] == '1'
    assert report['attempts'][-1]['field'] == 'methode'
    assert len({c.kwargs['json']['messages'][1]['content'] for c in client.post.call_args_list}) == 1
    comparison = s.compare(state.parent)
    assert comparison['single']['calls'] == 1
    assert comparison['split']['calls'] == 5
    assert comparison['split']['unknown'] == 1
    assert comparison['split']['missing_usage'] == 5
