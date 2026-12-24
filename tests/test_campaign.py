import hashlib
import json
from unittest.mock import Mock
import pytest
import yaml
from bibliowatch import campaign as c


def test_local_plan_and_report(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    pdf = tmp_path / 'a.pdf'
    pdf.write_bytes(b'test')
    cfg = dict(model='local', alias='anonyme', profile='baseline', analysis_prompt='baseline',
               repeat=2, cases=[dict(pdf='a.pdf', budgets=[3000], sha256=hashlib.sha256(b'test').hexdigest())])
    path = tmp_path/'protocol.yaml'
    path.write_text(yaml.safe_dump(cfg))
    assert c.main([str(path)]) == 0
    assert not (tmp_path/'output').exists()
    session = Mock()
    session.get.return_value.json.return_value = {'models':[dict(name='local', digest='abc')]}
    session.post.return_value.json.return_value = dict(done=True, eval_count=8, prompt_eval_count=10,
        message=dict(content='{"objectif":[{"affirmation":"Test","passage_id":"P1"}]}'))
    monkeypatch.setitem(c.b.EXTRACTORS,'baseline',lambda *_: ('[Page 1] Some synthetic scientific evidence.', 'PDF'))
    cases, alias, calls = c.plan(path)
    assert calls == 2 and c.execute(path,cases,alias,session) == 0
    summary = json.loads(next(tmp_path.rglob('summary.json')).read_text())
    assert summary['results'][0]['metrics']['tokens'] == 36
    assert session.post.call_count == 2
    assert json.loads(next(tmp_path.rglob('rapport.json')).read_text())['model'] == alias
    pdf.write_bytes(b'different')
    with pytest.raises(ValueError, match='Empreinte'):
        c.plan(path)


def test_review_does_not_invent_scores():
    row = dict(claims=3, correct=2, supported=1, limits=0, attributed=None, covered=1, expected=4)
    result = c.evaluate([row])
    assert result['covered']['ratio'] == 0.25
    assert result['correct']['ratio'] == 2/3
    assert result['attributed']['ratio'] is None
    for value in (None, -1, 4, True):
        with pytest.raises(ValueError):
            c.evaluate([dict(row, correct=value)])
