import json

import pytest

from bibliowatch.scientific import (
    ScientificOutputError, validate_analysis, validate_digest,
    render_digest, render_article, stored_analysis,
)
from bibliowatch.core import Paper


def analysis(quote='DNS filtered', page=2):
    return json.dumps({
        'objective': [{'statement': 'Fermeture de turbulence 2D',
                       'quote': quote, 'page': page}],
        'methods': [], 'results': [], 'limitations': [],
        'research_directions': ['Étudier une adaptation aux modèles RANS.'],
    })


def test_citation_and_page_are_checked_against_truncated_pdf():
    source = '[Page 1] Introduction.\n[Page 2] DNS filtered and LES tested.\n'
    result = validate_analysis(analysis(), source, 'texte intégral tronqué')
    assert result['objective'][0]['page'] == 2
    article = render_article(Paper('LES', doi='10.1/test'), 'ABC', 'texte intégral tronqué',
                             70, result)
    assert 'non documenté' in article.lower()
    assert 'p. 2' in article
    assert 'Zotero' in article
    assert '- |' not in article


@pytest.mark.parametrize('bad_quote, page', [
    ('citation invented', 2),
    ('DNS filtered', 3),
    ('DNS filtered', None),
])
def test_unverifiable_citations_fail_closed(bad_quote, page):
    source = '[Page 1] Introduction.\n[Page 2] DNS filtered and LES tested.\n'
    with pytest.raises(ScientificOutputError, match='Citation ou page'):
        validate_analysis(analysis(bad_quote, page), source, 'texte intégral tronqué')


def test_abstract_citation_requires_null_page():
    raw = analysis('Méthode CFD', None)
    assert validate_analysis(raw, 'Méthode CFD.', 'abstract')['objective'][0]['page'] is None
    with pytest.raises(ScientificOutputError):
        validate_analysis(analysis('Méthode CFD', 1), 'Méthode CFD.', 'abstract')


def test_empty_or_invalid_json_is_rejected():
    with pytest.raises(ScientificOutputError):
        validate_analysis('réponse libre', 'Texte', 'abstract')
    with pytest.raises(ScientificOutputError):
        validate_analysis('{}', 'Texte', 'abstract')


def test_digest_for_zero_or_one_article_never_needs_llm():
    assert 'Aucune publication' in render_digest('CFD', [])
    notes = [{'id': 'BW Article X', 'title': 'LES', 'basis': 'texte intégral tronqué',
              'analysis': json.dumps(validate_analysis(analysis('DNS filtered', 2),
                           '[Page 2] DNS filtered', 'texte intégral tronqué'))}]
    digest = render_digest('CFD', notes)
    assert 'Synthèse individuelle' in digest
    assert 'Convergences' not in digest
    assert 'Source partielle' in digest
    assert '[[BW Article X]]' in digest


def test_multi_article_digest_requires_existing_references():
    notes = [{'id': 'BW Article A', 'title': 'A'}, {'id': 'BW Article B', 'title': 'B'}]
    valid = json.dumps({
        'convergences': [{'text': 'Convergence méthodologique',
                          'article_ids': ['BW Article A', 'BW Article B']}],
        'divergences': [], 'limites': [], 'pistes': [],
    })
    parsed = validate_digest(valid, notes)
    assert 'Convergence méthodologique' in render_digest('CFD', notes, parsed)
    invalid = json.loads(valid)
    invalid['convergences'][0]['article_ids'] = ['BW Article A', 'BW Article UNKNOWN']
    with pytest.raises(ScientificOutputError):
        validate_digest(json.dumps(invalid), notes)
    invalid['convergences'][0]['article_ids'] = ['BW Article A']
    with pytest.raises(ScientificOutputError):
        validate_digest(json.dumps(invalid), notes)


def test_historical_free_text_is_not_claimed_as_verified_evidence():
    assert stored_analysis('Ancien rapport non structuré') is None
    digest = render_digest('CFD', [{
        'id': 'BW Article Legacy', 'title': 'Legacy', 'basis': 'abstract',
        'analysis': 'Rapport historique',
    }])
    assert 'historique en texte libre' in digest
