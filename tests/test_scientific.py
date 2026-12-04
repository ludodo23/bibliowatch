import json

import pytest

from bibliowatch.scientific import (
    verified_analysis, render_article, render_digest, parse_digest,
)


def response(quote, claim='Fermeture de turbulence identifiée'):
    return json.dumps({
        'objectif': [{'affirmation': claim, 'citation': quote}],
        'methode': [], 'resultats': [], 'limites': [],
        'pistes': ['Évaluer la transférabilité vers RANS.'],
    }, ensure_ascii=False)


def test_analysis_tracks_exact_quote_and_page():
    source = '[Page 1] Un modèle est inféré à partir de DNS filtrées.'
    evidence = 'Un modèle est inféré à partir de DNS filtrées.'
    verified = verified_analysis(response(evidence), source)
    assert verified['objectif'][0]['page'] == '1'
    article = render_article('Étude', '10.1234/abc', 'ABCD1234',
                             'texte intégral tronqué', verified)
    assert 'page 1' in article
    assert 'Analyse partielle' in article
    assert '[[BOGUS]]' not in article
    assert '- **Objectif**' in article
    assert 'niveau de preuve III' not in article


def test_analysis_omits_nonexistent_quotes_and_reports_count():
    source = 'Une méthode a été comparée sur trois cas distincts.'
    raw = json.dumps({
        'objectif': [{'affirmation': 'Méthode', 'citation': source}],
        'methode': [{'affirmation': 'Temps GPU réduit', 'citation': 'Un chiffre inventé complet'}],
        'resultats': [], 'limites': [], 'pistes': [],
    })
    result = verified_analysis(raw, source)
    assert result['methode'] == []
    assert result['citations_rejetees'] == 1
    assert 'Temps GPU réduit' not in render_article('Titre', '', 'A1', 'abstract', result)


def test_analysis_without_evidence_fails_closed():
    with pytest.raises(ValueError, match='aucune affirmation'):
        verified_analysis(response('citation absente du texte'), 'Texte sans données.')


@pytest.mark.parametrize('bad', [
    'texte libre', '{"objectif":[]}', '{"objectif":{},"methode":[],"resultats":[],"limites":[],"pistes":[]}',
])
def test_bad_structure_fails(bad):
    with pytest.raises(ValueError):
        verified_analysis(bad, 'Texte')


def test_single_article_digest_has_no_fake_comparison_or_extra_llm():
    notes = [{'id': 'BW Article A', 'title': 'Une étude', 'basis': 'texte intégral tronqué',
              'analysis': 'Analyse scientifique'}]
    text = render_digest('Thème', notes)
    assert 'Synthèse individuelle' in text
    assert 'Aucune convergence ou divergence entre études' in text
    assert 'Analyse partielle' in text
    assert '[[BW Article A]]' in text
    assert not any(line.startswith('- |') for line in text.splitlines())


def test_empty_digest():
    assert 'Aucun article analysé' in render_digest('Thème', [])


def test_multi_article_digest_requires_valid_references():
    notes = [{'id': 'BW Article A', 'title': 'A'}, {'id': 'BW Article B', 'title': 'B'}]
    raw = json.dumps({
        'convergences': [{'affirmation': 'Même approche', 'articles': ['BW Article A', 'BW Article B']}],
        'divergences': [], 'limites': [], 'pistes': [],
    })
    doc = render_digest('Thème', notes, parse_digest(raw, notes))
    assert 'Convergences' in doc
    assert '[[BW Article A]]' in doc
    assert '[[BW Article B]]' in doc
    with pytest.raises(ValueError, match='identifiant'):
        parse_digest(raw.replace('BW Article B', 'Article inconnu'), notes)


def test_legacy_digest_cannot_generate_unsupported_multi_article_summary():
    notes = [{'id': 'A', 'title': 'A'}, {'id': 'B', 'title': 'B'}]
    with pytest.raises(ValueError, match='schéma manquant'):
        render_digest('Sujet', notes)


def test_numbered_passage_is_resolved_to_source_not_model_text():
    from bibliowatch.scientific import source_passages
    source = '[Page 2] Les contraintes sont définies par invariance.\n' * 12
    passages = source_passages(source, max_chars=150)
    assert len(passages) >= 2
    assert passages[0]['id'] == 'P001'
    assert passages[1]['id'] == 'P002'
    record = verified_analysis(response('P002'), source)
    claim = record['objectif'][0]
    assert claim['citation'] in ' '.join(source.split())
    assert claim['citation'] != 'P002'
    assert '[Page 2]' in source
    assert claim['page'] == '2'


def test_unknown_passage_id_rejected_without_fuzzy_match():
    source = 'Le modèle combine des observations directes et des contraintes de symétrie.'
    with pytest.raises(ValueError, match='aucune affirmation'):
        verified_analysis(response('P999'), source)


def test_literal_quote_allows_pdf_line_breaks_not_paraphrases():
    source = 'Les contraintes \n physiques sont conservées dans le modèle.'
    record = verified_analysis(response('Les contraintes physiques sont conservées'), source)
    assert record['objectif'][0]['citation'] == 'Les contraintes physiques sont conservées'
    with pytest.raises(ValueError, match='aucune affirmation'):
        verified_analysis(response('Les contraintes sont approximativement conservées'), source)


def test_source_passages_are_deterministic_without_loss():
    from bibliowatch.scientific import source_passages
    source = 'abc def ghi ' * 60
    passages = source_passages(source)
    assert len(passages) >= 2
    # Chaque fragment est issu du texte ; le modèle ne choisit pas les extraits.
    assert all(p['text'] in source for p in passages)
    assert [p['id'] for p in passages] == [
        f'P{i:03d}' for i in range(1, len(passages) + 1)
    ]
