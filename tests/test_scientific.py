import json

import pytest

from bibliowatch.scientific import (
    verified_analysis, render_article, render_digest, parse_digest, source_passages,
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

def test_source_passages_are_exact_substrings_with_pdf_linebreaks():
    source = ('[Page 1] Some turbulence closure models\n'
              'use filtered direct numerical simulation (DNS).\n' +
              'The closure is constrained by symmetries and units. ' * 14 +
              '\n[Page 2] A priori and a posteriori tests are performed.')
    chunks = source_passages(source, max_chars=120)
    assert len(chunks) >= 3
    assert all(item['texte'] in source and item['id'] == f'P{i + 1}'
               for i, item in enumerate(chunks))
    assert ''.join(item['texte'] for item in chunks) == source
    assert chunks[0]['page'] == '1'
    assert chunks[-1]['page'] == '2'


def test_verification_by_passage_id_reconstructs_original_proof():
    source = '[Page 1] ' + ('LES models are tested on 2D incompressible turbulence. ' * 4)
    excerpts = source_passages(source)
    raw = json.dumps({
        'objectif': [{'affirmation': 'Étude LES 2D', 'passage_id': 'P1'}],
        'methode': [], 'resultats': [], 'limites': [],
        'pistes': ['Explorer RANS'],
    })
    record = verified_analysis(raw, source, passages=excerpts)
    assert record['objectif'][0]['citation'] in source
    assert record['objectif'][0]['page'] == '1'
    assert record['citations_rejetees'] == 0
    md = render_article('Étude', '', 'A1', 'texte intégral tronqué', record)
    assert 'Étude LES 2D' in md
    assert 'Analyse partielle' in md


def test_unknown_passage_id_cannot_be_substituted_by_fake_quote():
    source = '[Page 1] Filtered DNS is used for model inference.'
    raw = json.dumps({
        'objectif': [{'affirmation': 'Invention', 'passage_id': 'P999',
                      'citation': source}],
        'methode': [], 'resultats': [], 'limites': [], 'pistes': [],
    })
    with pytest.raises(ValueError, match=r'1 preuve'):
        verified_analysis(raw, source, passages=source_passages(source))


def test_passage_id_bypasses_unnecessary_llm_literal_recopy():
    source = '[Page 1] Model\ninference\nfrom DNS data.'
    raw = json.dumps({
        'objectif': [{'affirmation': 'Inférence depuis DNS', 'passage_id': 'P1',
                      'citation': 'paraphrase qui ne figure pas mot pour mot'}],
        'methode': [], 'resultats': [], 'limites': [], 'pistes': [],
    })
    result = verified_analysis(raw, source, passages=source_passages(source))
    assert 'Model inference' in result['objectif'][0]['citation']
    assert 'paraphrase' not in result['objectif'][0]['citation']


def test_partial_analysis_with_singleton_and_missing_sections_keeps_proof():
    source = '[Page 1] ' + ('LES closure is inferred from filtered DNS. ' * 3)
    raw = json.dumps({
        'objectif': {'affirmation': 'Le modèle utilise DNS', 'passage_id': 'P1'},
    })
    record = verified_analysis(raw, source, passages=source_passages(source))
    assert record['objectif'][0]['citation'] in source
    assert record['methode'] == []
    assert record['resultats'] == []
    assert record['limites'] == []
    assert record['pistes'] == []


def test_partial_analysis_null_sections_and_unknown_id_still_rejected():
    source = '[Page 1] LES closures are inferred from numerical data.'
    raw = json.dumps({
        'objectif': {'affirmation': 'Donnée inventée', 'passage_id': 'P999'},
        'methode': None, 'limites': None,
    })
    with pytest.raises(ValueError, match='aucune affirmation étayée'):
        verified_analysis(raw, source, passages=source_passages(source))


def test_partial_analysis_bad_type_fails_with_safe_diagnostics():
    source = '[Page 1] LES closure is inferred from DNS data.'
    raw = json.dumps({'objectif': 'Analyse libre sans référence à un passage'})
    with pytest.raises(ValueError, match='objectif:str') as error:
        verified_analysis(raw, source, passages=source_passages(source))
    assert 'Analyse libre sans référence' not in str(error.value)


def test_partial_analysis_unrecognized_keys_report_only_field_names():
    source = '[Page 1] LES closure is inferred from DNS data.'
    raw = json.dumps({'summary': 'Un passage scientifique confidentiel'})
    with pytest.raises(ValueError, match='clés reçues : summary') as error:
        verified_analysis(raw, source, passages=source_passages(source))
    assert 'confidentiel' not in str(error.value)


def test_partial_analysis_missing_all_verified_evidence_is_not_saved():
    source = '[Page 1] LES closure is inferred from DNS data.'
    raw = json.dumps({'limites': [], 'pistes': ['Explorer le cas 3D']})
    with pytest.raises(ValueError, match='aucune affirmation étayée'):
        verified_analysis(raw, source, passages=source_passages(source))


def test_invalid_research_ideas_are_omitted_but_verified_facts_survive():
    source = '[Page 2] LES closure is inferred from filtered DNS fields.'
    passages = source_passages(source)
    raw = json.dumps({
        'methode': [{'affirmation': 'Apprentissage à partir de DNS filtrées',
                     'passage_id': 'P1'}],
        'pistes': [
            {'hypothese': 'Transfert non démontré vers RANS'},
            'Étudier une adaptation vers RANS.',
            None, 42, '', '  ',
        ],
    }, ensure_ascii=False)
    record = verified_analysis(raw, source, passages=passages)
    assert record['methode'][0]['page'] == '2'
    assert record['pistes'] == ['Étudier une adaptation vers RANS.']
    assert record['pistes_rejetees'] == 5
    article = render_article('Étude LES', '', 'A1', 'extraits PDF sélectionnés (partiels)', record)
    assert '5 piste(s) ignorée(s)' in article
    assert 'Transfert non démontré' not in article


def test_invalid_ideas_alone_do_not_count_as_verified_evidence():
    source = '[Page 1] Filtered DNS is evaluated in a numerical experiment.'
    raw = json.dumps({'pistes': [{'hypothese': 'Tester RANS'}]})
    with pytest.raises(ValueError, match='aucune affirmation étayée'):
        verified_analysis(raw, source, passages=source_passages(source))


def test_scientific_limitations_are_classified_with_literal_target_evidence():
    source = (
        '[Page 22] Many existing LES models fail to predict backscatter reliably. '
        '[Page 23] The benchmark protocol is restricted to two-dimensional flows.'
    )
    passages = source_passages(source)
    raw = json.dumps({
        'objectif': [{'affirmation': 'Étudier la turbulence LES',
                      'passage_id': passages[0]['id']}],
        'limites': [
            {'affirmation': 'Les modèles LES existants peinent à prédire la backscatter.',
             'passage_id': passages[0]['id'], 'cible': 'comparateurs',
             'indice_cible': 'existing LES models'},
            {'affirmation': 'Le protocole est restreint aux écoulements bidimensionnels.',
             'passage_id': passages[-1]['id'], 'cible': 'protocole',
             'indice_cible': 'benchmark protocol'},
        ],
    }, ensure_ascii=False)
    record = verified_analysis(raw, source, passages=passages)
    assert [item['cible'] for item in record['limites']] == [
        'comparateurs', 'protocole'
    ]
    doc = render_article('Étude', '', 'ITEM', 'extraits PDF sélectionnés (partiels)', record)
    assert '**Limites des modèles comparés**' in doc
    assert '**Limites du protocole d’évaluation**' in doc
    assert 'Les modèles LES existants peinent' in doc
    assert 'Points non vérifiables avec les extraits' in doc


def test_limitations_without_verified_target_are_rejected_not_reclassified():
    # Trois problèmes réels de la recette, transposés dans des phrases fictives.
    source = ('[Page 1] We compared seven architectures on the same benchmark. '
              'Two tasks include laminar transport and turbulent viscosity '
              'prediction. Backscatter remains difficult for existing LES models.')
    passages = source_passages(source)
    bad_limits = [
        {'affirmation': "La comparaison avec sept architectures constitue une limite.",
         'passage_id': 'P1', 'cible': 'protocole',
         'indice_cible': "training conditions identical"},  # ABSENT du texte
        {'affirmation': 'Aucune validation RANS n’a été réalisée.',
         'passage_id': 'P1', 'cible': 'modele',
         'indice_cible': 'RANS validation'},  # ABSENT du texte
        {'affirmation': 'Le nouveau modèle échoue à prédire la backscatter.',
         'passage_id': 'P1', 'cible': 'modele',
         'indice_cible': 'proposed model'},  # ABSENT du texte
        {'affirmation': 'Limite à sujet inconnu.',
         'passage_id': 'P1', 'cible': 'domain',
         'indice_cible': 'existing LES models'},  # cible hors liste
        {'affirmation': 'Limite sans preuve de cible.',
         'passage_id': 'P1'},  # sortie LLM partielle
    ]
    raw = json.dumps({
        'methode': [{'affirmation': 'Comparaison de modèles',
                     'passage_id': passages[0]['id']}],
        'limites': bad_limits,
    }, ensure_ascii=False)
    record = verified_analysis(raw, source, passages=passages)
    assert record['limites'] == []
    assert record['attributions_rejetees'] == 5
    note = render_article('Étude', '', 'KEY', 'abstract', record)
    assert '5 limitation(s) non retenue(s)' in note
    assert 'Le nouveau modèle échoue' not in note
    assert 'Aucune validation RANS' not in note
    assert 'Aucune limite directement attribuée' in note


def test_limitations_supported_by_actual_model_subject_can_be_kept():
    source = ('[Page 3] The proposed model has not been tested '
              'on wall-bounded flows.')
    passages = source_passages(source)
    raw = json.dumps({
        'limites': [{
            'affirmation': 'Le modèle proposé n’a pas été évalué sur des parois.',
            'passage_id': 'P1', 'cible': 'modele',
            'indice_cible': 'proposed model',
        }],
    }, ensure_ascii=False)
    verified = verified_analysis(raw, source, passages=passages)
    assert verified['limites'][0]['cible'] == 'modele'
    note = render_article('Étude', '', 'A1', 'abstract', verified)
    assert 'Limites du modèle étudié' in note
    assert 'pas été évalué sur des parois' in note


def test_limitations_only_with_unsupported_target_do_not_count_as_evidence():
    source = '[Page 1] We compared seven architectures.'
    raw = json.dumps({'limites': [{
        'affirmation': 'Limitations imaginaires du modèle étudié',
        'passage_id': 'P1', 'cible': 'modele', 'indice_cible': 'new model',
    }]})
    with pytest.raises(ValueError, match='aucune affirmation étayée'):
        verified_analysis(raw, source, passages=source_passages(source))
