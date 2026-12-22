import json
from unittest.mock import Mock

import openai
import pytest
from bibliowatch.core import connect
from bibliowatch.services import LLM
from bibliowatch.provenance import methods, snapshot
from bibliowatch.skills import SkillError


def test_local_override_invalidates_cache(tmp_path):
    folder = tmp_path / 'skills/scientific-article-analysis'
    folder.mkdir(parents=True)
    (folder / 'SKILL.md').write_text('''---
name: scientific-article-analysis
version: 1.2.3
inputs: [passages]
outputs: [objectif]
resources: {prompt: prompt.txt}
---
Lire.''')
    with pytest.raises(SkillError):
        methods(tmp_path)
    template = folder / 'prompt.txt'
    template.write_text('Version A')
    instructions, versions = methods(tmp_path)
    assert instructions['article-analysis'] == 'Lire. Version A'
    topic = dict(id='test', profile_context=dict(name='custom', version='1.0.0'))
    with connect(tmp_path / 'watch.db') as db:
        first = snapshot(db, 1, topic, versions, 'run')
        template.write_text('Version B')
        second = snapshot(db, 1, topic, methods(tmp_path)[1], 'resume')
        assert first != second
        assert first['skills']['scientific-article-analysis']['version'] == '1.2.3'
        assert first['profile']['version'] == '1.0.0'
        assert json.loads(db.execute('SELECT manifest FROM method_history ORDER BY rowid').fetchone()[0]) == first


def test_actual_instructions(monkeypatch):
    chat = Mock()
    monkeypatch.setattr(openai, 'OpenAI', lambda **kw: chat)
    monkeypatch.setenv('LLM_API_KEY', 'dummy')
    monkeypatch.setenv('LLM_MODEL', 'fake')
    model = LLM(3)
    model.methods = {'screening': 'Score', 'article-analysis': 'Analyse', 'weekly-review': 'Synthese'}
    create = chat.chat.completions.create
    create.return_value.choices = [Mock(message=Mock(content='{}'))]
    for task, payload, expected in [('score', {}, 'Score'), ('analysis', {}, 'Analyse'),
                                    ('analysis', [], 'Synthese')]:
        model.ask('Initial', payload, task=task)
        assert create.call_args.kwargs['messages'][0]['content'].startswith(expected)


def test_pipeline_persists_method_and_invalidates_changed_template(tmp_path, monkeypatch):
    from bibliowatch import pipeline
    from bibliowatch.core import Paper
    folder = tmp_path / 'skills/scientific-article-analysis'
    folder.mkdir(parents=True)
    (folder / 'SKILL.md').write_text('---\nname: scientific-article-analysis\nversion: 1.0.0\n'
                                    'inputs: [passages]\noutputs: [objectif]\n'
                                    'resources: {prompt: prompt.txt}\n---\nAnalyser.')
    llm = Mock(usage=None)
    llm.score.return_value = (90, 'Pertinent')
    llm.ask.return_value = '{"objectif":[{"affirmation":"Test","passage_id":"P1"}]}'
    monkeypatch.setattr(pipeline, 'LLM', lambda limit: llm)
    zotero = Mock(attachment_mode='none')
    zotero.import_paper.return_value = 'KEY'
    monkeypatch.setattr(pipeline, 'Zotero', lambda: zotero)
    paper = Paper('Test', abstract='A scientific source for tests.')
    monkeypatch.setitem(pipeline.SOURCES, 'test', lambda *args: [paper])
    cfg = dict(max_llm_calls_per_run=10, lookback_days=1, max_results_per_query=1,
               max_pdf_mb=1, max_text_chars=1000, logseq_pages='pages',
               topics=[dict(id='topic', name='Test', sources=['test'], queries=['q'],
                            threshold=70, max_selected=1)])
    for text in ['A', 'A', 'B']:
        (folder / 'prompt.txt').write_text(text)
        assert pipeline.run(tmp_path, cfg) == 'success'
    assert llm.ask.call_count == 2
    with connect(tmp_path / 'data/watch.db') as db:
        records = db.execute('SELECT manifest FROM method_history ORDER BY rowid').fetchall()
        assert len(records) == 3 and records[0][0] == records[1][0] != records[2][0]
        analysis = json.loads(db.execute('SELECT analysis FROM papers').fetchone()[0])
        assert analysis['provenance'] == json.loads(records[-1][0])
