from unittest.mock import Mock

import pytest
from requests import HTTPError

from bibliowatch import sources
from bibliowatch.core import Paper


def test_get_validates_status_before_decoding(monkeypatch):
    response = Mock()
    response.raise_for_status.side_effect = HTTPError('Service indisponible')
    request = Mock(return_value=response)
    monkeypatch.setattr(sources.requests, 'get', request)

    with pytest.raises(HTTPError, match='Service indisponible'):
        sources.get('https://example.test', {'search': 'veille'})

    request.assert_called_once_with('https://example.test', params={'search': 'veille'}, timeout=45)
    response.json.assert_not_called()


@pytest.mark.parametrize('api_key', [None, 'test-key'])
def test_openalex_maps_complete_and_sparse_results(monkeypatch, api_key):
    if api_key is None:
        monkeypatch.delenv('OPENALEX_API_KEY', raising=False)
    else:
        monkeypatch.setenv('OPENALEX_API_KEY', api_key)
    response = Mock()
    response.json.return_value = {'results': [{
        'id': 'https://openalex.org/W1',
        'title': 'Une étude',
        'doi': 'https://doi.org/10.1/ABC',
        'abstract_inverted_index': {'étude': [1], 'Une': [0]},
        'authorships': [{'author': {'display_name': 'A. Auteur'}}],
        'publication_date': '2024-01-02',
        'primary_location': {
            'source': {'display_name': 'Revue'},
            'landing_page_url': 'https://example.test/article',
        },
        'best_oa_location': {'pdf_url': 'https://example.test/article.pdf'},
    }, {'id': 'https://openalex.org/W2', 'title': None, 'primary_location': None}]}
    request = Mock(return_value=response)
    monkeypatch.setattr(sources.requests, 'get', request)

    assert list(sources.openalex('veille', '2024-01-01', 500)) == [
        Paper('Une étude', doi='10.1/abc', uid='https://openalex.org/W1',
              abstract='Une étude', authors=['A. Auteur'], date='2024-01-02',
              journal='Revue', url='https://example.test/article',
              pdf='https://example.test/article.pdf', source='openalex'),
        Paper('', uid='https://openalex.org/W2', authors=[],
              url='https://openalex.org/W2', source='openalex'),
    ]
    params = {'search': 'veille', 'filter': 'from_publication_date:2024-01-01',
              'per-page': 200, 'sort': 'publication_date:desc'}
    if api_key:
        params['api_key'] = api_key
    request.assert_called_once_with('https://api.openalex.org/works', params=params, timeout=45)
    response.raise_for_status.assert_called_once_with()


def test_europe_pmc_selects_only_open_access_pdf(monkeypatch):
    response = Mock()
    closed_pdf = {'documentStyle': 'pdf', 'availabilityCode': 'S', 'url': 'https://example.test/closed.pdf'}
    response.json.return_value = {'resultList': {'result': [{
        'id': '1', 'source': 'PMC', 'title': 'Article', 'doi': 'DOI:10.1/ABC',
        'abstractText': 'Résumé', 'authorList': {'author': [{'fullName': 'A. Auteur'}]},
        'firstPublicationDate': '2024-01-02', 'journalTitle': 'Revue',
        'fullTextUrlList': {'fullTextUrl': [
            closed_pdf,
            {'documentStyle': 'html', 'availabilityCode': 'OA', 'url': 'https://example.test/html'},
            {'documentStyle': 'pdf', 'availabilityCode': 'OA', 'url': 'https://example.test/open.pdf'},
        ]},
    }, {'id': '2', 'fullTextUrlList': {'fullTextUrl': [closed_pdf]}}, {'id': '3'}]}}
    request = Mock(return_value=response)
    monkeypatch.setattr(sources.requests, 'get', request)

    assert list(sources.europe_pmc('veille', '2024-01-01', 1200)) == [
        Paper('Article', doi='10.1/abc', uid='1', abstract='Résumé', authors=['A. Auteur'],
              date='2024-01-02', journal='Revue', url='https://europepmc.org/article/PMC/1',
              pdf='https://example.test/open.pdf', source='europe_pmc'),
        Paper('', uid='2', authors=[], url='https://europepmc.org/article/MED/2', source='europe_pmc'),
        Paper('', uid='3', authors=[], url='https://europepmc.org/article/MED/3', source='europe_pmc'),
    ]
    request.assert_called_once_with(
        'https://www.ebi.ac.uk/europepmc/webservices/rest/search', timeout=45,
        params={'query': '(veille) AND FIRST_PDATE:[2024-01-01 TO 3000-01-01]',
                'format': 'json', 'resultType': 'core', 'pageSize': 1000, 'sort': 'FIRST_PDATE desc'},
    )

@pytest.mark.parametrize('delay, attempts', [('3', 2), ('60', 1), ('unknown', 1)])
def test_retry_bibliographic_source(monkeypatch, delay, attempts):
    unavailable = Mock(status_code=503, headers={'Retry-After': delay})
    unavailable.raise_for_status.side_effect = HTTPError()
    success = Mock(status_code=200)
    success.json.return_value = {'results': []}
    request = Mock(side_effect=[unavailable, success])
    sleep = Mock()
    monkeypatch.setattr(sources.requests, 'get', request)
    monkeypatch.setattr(sources.time, 'sleep', sleep)
    if attempts == 2:
        assert sources.get('https://example.test', {}) == {'results': []}
        sleep.assert_called_once_with(3)
    else:
        with pytest.raises(HTTPError):
            sources.get('https://example.test', {})
        sleep.assert_not_called()
    assert request.call_count == attempts


def test_persistent_service_failure(monkeypatch):
    unavailable = Mock(status_code=503, headers={})
    unavailable.raise_for_status.side_effect = HTTPError()
    request = Mock(return_value=unavailable)
    sleep = Mock()
    monkeypatch.setattr(sources.requests, 'get', request)
    monkeypatch.setattr(sources.time, 'sleep', sleep)
    with pytest.raises(HTTPError):
        sources.get('https://example.test', {})
    sleep.assert_called_once_with(2)
    assert request.call_count == 2
