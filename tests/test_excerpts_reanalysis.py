"""Tests hors réseau de la sélection PDF et de la recette locale."""
import json
from dataclasses import asdict
from pathlib import Path
from unittest.mock import Mock

import pymupdf
import pytest

from bibliowatch.core import Paper, connect
from bibliowatch.excerpts import extract_scientific_pdf
from bibliowatch.scientific import source_passages, verified_analysis
from bibliowatch import reanalysis


def make_pdf(path):
    doc = pymupdf.open()
    p1 = doc.new_page()
    p1.insert_text((50, 60), (
        'ABSTRACT. The goal is to infer an interpretable LES closure '
        'for two-dimensional turbulence, not a RANS model.'
    ))
    p1.insert_text((50, 90), 'Published online by Cambridge University Press')
    p2 = doc.new_page()
    p2.insert_text((50, 60), (
        'METHODS. The model is trained with filtered DNS data '
        'using symmetry-constrained regression.'
    ))
    p3 = doc.new_page()
    p3.insert_text((50, 60), (
        'RESULTS. The closure improves the LES benchmark prediction '
        'of local and global fluxes in two-dimensional flows.'
    ))
    p4 = doc.new_page()
    p4.insert_text((50, 60), (
        'CONCLUSION. Transfer to RANS wall models remains an untested '
        'future research question in this example.'
    ))
    doc.save(str(path))
    doc.close()


def test_selection_reaches_method_and_results_instead_of_truncating_front(tmp_path):
    path = tmp_path / 'cached.pdf'
    make_pdf(path)
    text, basis = extract_scientific_pdf(path, 1100)
    assert 'partiels' in basis
    assert '[Page 1]' in text
    assert '[Page 2]' in text
    assert '[Page 3]' in text
    assert 'filtered DNS' in text
    assert 'LES benchmark' in text
    assert 'Published online' not in text
    assert len(text) <= 1100


def test_passages_are_source_true_and_never_combine_pdf_pages(tmp_path):
    path = tmp_path / 'cached.pdf'
    make_pdf(path)
    text, _ = extract_scientific_pdf(path, 1100)
    passages = source_passages(text)
    assert passages
    assert ''.join(item['texte'] for item in passages) == text
    for item in passages:
        assert item['texte'] in text
        assert item['texte'].count('[Page ') <= 1
    chosen = next(p for p in passages if 'filtered DNS' in p['texte'])
    response = json.dumps({
        'methode': [{'affirmation': 'Données DNS filtrées', 'passage_id': chosen['id']}]
    })
    proof = verified_analysis(response, text, passages=passages)
    assert proof['methode'][0]['page'] == '2'
    assert 'filtered DNS' in proof['methode'][0]['citation']


def test_local_reanalysis_no_network_zotero_or_db_changes(tmp_path, monkeypatch):
    paper = Paper(title='LES CFD article', doi='10.1/les')
    with connect(tmp_path / 'data/watch.db') as db:
        db.execute(
            'INSERT INTO papers (id, payload, zotero_key, analysis, basis) '
            'VALUES (?,?,?,?,?)',
            (paper.key, json.dumps(asdict(paper)), 'TESTKEY',
             '{"legacy":"must-not-change"}', 'texte intégral tronqué'),
        )
        db.commit()
    folder = tmp_path / 'data/pdf'
    folder.mkdir(exist_ok=True)
    make_pdf(folder / (paper.key + '.pdf'))
    llm = Mock()
    llm.usage = dict(prompt_tokens=80, completion_tokens=40, total_tokens=120)
    def ask(prompt, data):
        selected = next(p for p in data['passages'] if 'filtered DNS' in p['texte'])
        return json.dumps({'methode': [{
            'affirmation': 'Apprentissage à partir de DNS filtrées',
            'passage_id': selected['id'],
        }]})
    llm.ask.side_effect = ask
    monkeypatch.setattr(reanalysis, 'LLM', lambda limit: llm)
    cfg = {'max_llm_calls_per_run': 3, 'max_text_chars': 1100}

    output, usage = reanalysis.reanalyze(tmp_path, cfg, paper.key)
    assert output.exists()
    assert output.parent == tmp_path / 'output/recette-reanalyse'
    assert usage['total_tokens'] == 120
    assert 'Apprentissage à partir de DNS' in output.read_text(encoding='utf-8')
    llm.ask.assert_called_once()
    with connect(tmp_path / 'data/watch.db') as db:
        row = db.execute(
            'SELECT analysis,basis FROM papers WHERE id=?', (paper.key,)
        ).fetchone()
        assert row['analysis'] == '{"legacy":"must-not-change"}'
        assert row['basis'] == 'texte intégral tronqué'
        assert db.execute('SELECT count(*) FROM runs').fetchone()[0] == 0
    second, _ = reanalysis.reanalyze(tmp_path, cfg, paper.key)
    assert second != output
    assert output.exists()


def test_missing_pdf_fails_before_initializing_llm(tmp_path, monkeypatch):
    paper = Paper('Unknown PDF')
    def forbid_llm(*args):
        raise AssertionError('Aucun appel LLM attendu')
    monkeypatch.setattr(reanalysis, 'LLM', forbid_llm)
    with pytest.raises(FileNotFoundError, match='PDF local absent'):
        reanalysis.reanalyze(
            tmp_path, {'max_text_chars': 1000, 'max_llm_calls_per_run': 1},
            paper.key,
        )


def test_local_reanalysis_refuses_nonexistent_evidence(tmp_path, monkeypatch):
    paper = Paper('LES study')
    with connect(tmp_path / 'data/watch.db') as db:
        db.execute(
            'INSERT INTO papers(id,payload) VALUES (?,?)',
            (paper.key, json.dumps(asdict(paper))),
        )
        db.commit()
    folder = tmp_path / 'data/pdf'
    folder.mkdir(exist_ok=True)
    make_pdf(folder / (paper.key + '.pdf'))
    llm = Mock()
    llm.ask.return_value = json.dumps({
        'objectif': [{'affirmation': 'Fait sans preuve', 'passage_id': 'P9999'}]
    })
    monkeypatch.setattr(reanalysis, 'LLM', lambda limit: llm)
    with pytest.raises(ValueError, match='aucune affirmation'):
        reanalysis.reanalyze(
            tmp_path, {'max_text_chars': 1100, 'max_llm_calls_per_run': 1},
            paper.key,
        )
    assert not list((tmp_path / 'output').rglob('*.md'))


def test_reanalysis_survives_malformed_idea_without_zotero_or_network(tmp_path, monkeypatch):
    paper = Paper(title='Étude LES 2D', doi='10.1/ideas')
    with connect(tmp_path / 'data/watch.db') as db:
        db.execute(
            'INSERT INTO papers (id, payload, zotero_key) VALUES (?,?,?)',
            (paper.key, json.dumps(asdict(paper)), 'TESTKEY'),
        )
        db.commit()
    folder = tmp_path / 'data/pdf'
    folder.mkdir(exist_ok=True)
    make_pdf(folder / (paper.key + '.pdf'))
    llm = Mock()
    llm.usage = dict(prompt_tokens=100, completion_tokens=40, total_tokens=140)
    def answer(prompt, data):
        selected = next(p for p in data['passages'] if 'filtered DNS' in p['texte'])
        return json.dumps({
            'methode': [{
                'affirmation': 'Données DNS filtrées',
                'passage_id': selected['id'],
            }],
            'pistes': [{'hypothese': 'Tester un transfert vers RANS'},
                       'Explorer les lois de paroi.'],
        }, ensure_ascii=False)
    llm.ask.side_effect = answer
    monkeypatch.setattr(reanalysis, 'LLM', lambda limit: llm)
    destination, usage = reanalysis.reanalyze(
        tmp_path, {'max_text_chars': 1100, 'max_llm_calls_per_run': 1},
        paper.key,
    )
    md = destination.read_text(encoding='utf-8')
    assert 'Données DNS filtrées' in md
    assert 'Explorer les lois de paroi.' in md
    assert '1 piste(s) ignorée(s)' in md
    assert 'Tester un transfert' not in md
    assert usage['total_tokens'] == 140
    llm.ask.assert_called_once()


def _synthetic_les_passages():
    """Situations inventées pour tests, ne décrivent aucune étude réelle."""
    return [
        (0, 1, 'ABSTRACT. We infer a closure for two-dimensional turbulent LES flows.'),
        (1, 2, 'METHODS. Filtered DNS data are used for sparse model regression.'),
        (2, 3, 'RESULTS. The new closure is structurally similar to RANS equations.'),
        (3, 10, 'RESULTS. The inferred LES closure substantially improves accurate '
                'predictions of local fluxes compared with widely used LES models '
                'on the two-dimensional benchmark flows.'),
        (4, 12, 'CONCLUSION. Transfer to RANS wall models remains untested.'),
        (5, 15, 'RESULTS. The model was also compared with reference solutions '
                'in a second numerical benchmark using relative error.'),
    ]


def test_results_selection_prioritizes_explicit_les_benchmark_over_rans_analogy():
    from bibliowatch.excerpts import _pick_fragments
    candidates = _synthetic_les_passages()
    text = _pick_fragments(candidates, 430)
    assert 'substantially improves' in text
    assert '[Page 10]' in text
    assert 'Filtered DNS' in text
    assert 'closure for two-dimensional' in text
    assert 'structurally similar to RANS' not in text
    assert len(text) <= 430


def test_results_selection_preserves_second_benchmark_when_budget_allows():
    from bibliowatch.excerpts import _pick_fragments
    candidates = _synthetic_les_passages()
    text = _pick_fragments(candidates, 1100)
    assert 'substantially improves' in text
    assert 'second numerical benchmark' in text
    assert 'Transfer to RANS wall models remains untested' in text
    assert len(text) <= 1100
    passages = source_passages(text)
    assert ''.join(p['texte'] for p in passages) == text
    claim_passage = next(p for p in passages if 'substantially improves' in p['texte'])
    verified = verified_analysis(
        json.dumps({'resultats': [{
            'affirmation': 'Amélioration rapportée sur un benchmark LES bidimensionnel',
            'passage_id': claim_passage['id'],
        }]}),
        text, passages=passages,
    )
    assert verified['resultats'][0]['page'] == '10'
    assert 'substantially improves' in verified['resultats'][0]['citation']


@pytest.mark.parametrize('limited_scope,target,hint', [
    ('Many existing LES models lose accuracy as delta increases.',
     'comparateurs', 'existing LES models'),
    ('Other baseline closures fail for coarse-grained fields.',
     'comparateurs', 'baseline closures'),
    ('The proposed model has not yet been assessed in wall-bounded turbulence.',
     'modele', 'proposed model'),
])
def test_limitations_are_never_reclassified_by_deterministic_python(
    limited_scope, target, hint
):
    """Le LLM désigne le sujet ; Python vérifie l'indice littéral."""
    from bibliowatch.excerpts import _pick_fragments
    candidates = [(0, 1, 'ABSTRACT. An LES closure is inferred for 2D turbulence.'),
                  (1, 9, 'CONCLUSION. ' + limited_scope)]
    text = _pick_fragments(candidates, 600)
    assert limited_scope in text
    passages = source_passages(text)
    limitation = next(p for p in passages if limited_scope in p['texte'])
    obj = verified_analysis(
        json.dumps({'limites': [{
            'affirmation': limited_scope,
            'passage_id': limitation['id'],
            'cible': target, 'indice_cible': hint,
        }]}),
        text, passages=passages,
    )
    assert obj['limites'][0]['affirmation'] == limited_scope
    assert obj['limites'][0]['cible'] == target
    assert obj['limites'][0]['citation'] in text


def test_reanalysis_drops_unattributed_limitation_without_another_llm_call(tmp_path, monkeypatch):
    paper = Paper(title='Étude CFD RANS', doi='10.1/limits')
    with connect(tmp_path / 'data/watch.db') as db:
        db.execute(
            'INSERT INTO papers (id, payload, zotero_key) VALUES (?,?,?)',
            (paper.key, json.dumps(asdict(paper)), 'TESTKEY'),
        )
        db.commit()
    folder = tmp_path / 'data/pdf'
    folder.mkdir(exist_ok=True)
    make_pdf(folder / (paper.key + '.pdf'))
    llm = Mock()
    llm.usage = dict(prompt_tokens=90, completion_tokens=30, total_tokens=120)

    def answer(prompt, data):
        fragment = next(p for p in data['passages'] if 'filtered DNS' in p['texte'])
        return json.dumps({
            'methode': [{
                'affirmation': 'Apprentissage à partir de DNS filtrées.',
                'passage_id': fragment['id'],
            }],
            'limites': [{
                'affirmation': 'Le nouveau modèle ne généralise pas aux parois.',
                'passage_id': fragment['id'],
                'cible': 'modele',
                'indice_cible': 'failure near walls',
            }],
        }, ensure_ascii=False)

    llm.ask.side_effect = answer
    monkeypatch.setattr(reanalysis, 'LLM', lambda limit: llm)
    note_path, _ = reanalysis.reanalyze(
        tmp_path, {'max_text_chars': 1100, 'max_llm_calls_per_run': 1},
        paper.key,
    )
    text = note_path.read_text(encoding='utf-8')
    assert 'Apprentissage à partir de DNS filtrées' in text
    assert 'Le nouveau modèle ne généralise pas' not in text
    assert '1 limitation(s) non retenue(s)' in text
    llm.ask.assert_called_once()
