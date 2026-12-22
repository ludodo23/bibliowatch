from types import SimpleNamespace
from unittest.mock import MagicMock, Mock

import pymupdf as fitz
import openai
import pytest
from pyzotero import zotero

from bibliowatch import services
from bibliowatch.core import Paper


@pytest.fixture
def llm_client(monkeypatch):
    client = Mock()
    monkeypatch.setattr(openai, 'OpenAI', Mock(return_value=client))
    monkeypatch.setenv('LLM_API_KEY', 'test-key')
    monkeypatch.setenv('LLM_MODEL', 'test-model')
    return client.chat.completions.create


def completion(content):
    return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=content))])


def test_llm_stops_at_quota(llm_client):
    llm_client.return_value = completion('OK')
    llm = services.LLM(limit=1)

    assert llm.ask('Instruction', {'title': 'Étude'}) == 'OK'
    with pytest.raises(RuntimeError, match='Plafond'):
        llm.ask('Instruction', {})

    llm_client.assert_called_once()
    assert llm_client.call_args.kwargs['model'] == 'test-model'


@pytest.mark.parametrize('content, expected', [
    ('{"score": 0, "reason": "Hors sujet"}', (0, 'Hors sujet')),
    ('```json\n{"score": 100, "reason": "Pertinent"}\n```', (100, 'Pertinent')),
    ('{"score": true, "reason": ""}', None),
    ('{"score": -1, "reason": ""}', None),
    ('{"score": 101, "reason": ""}', None),
])
def test_llm_score_validates_response(llm_client, content, expected):
    llm_client.return_value = completion(content)
    llm = services.LLM(limit=1)
    paper = Paper('Étude')
    topic = {'question': 'Quel sujet ?'}

    if expected is None:
        with pytest.raises(ValueError, match='Score invalide'):
            llm.score(paper, topic)
    else:
        assert llm.score(paper, topic) == expected


@pytest.fixture
def zotero_service(monkeypatch):
    client = Mock()
    client.everything.side_effect = lambda items: items
    client.top.return_value = []
    monkeypatch.setattr(zotero, 'Zotero', Mock(return_value=client))
    monkeypatch.setenv('ZOTERO_LIBRARY_ID', 'test-library')
    monkeypatch.setenv('ZOTERO_API_KEY', 'test-key')
    monkeypatch.setenv('ZOTERO_ATTACHMENT_MODE', 'remote')
    service = services.Zotero()
    service.configure({'pdf_naming': {'enabled': False}})
    return service, client


@pytest.mark.parametrize('paper, item_data, collections', [
    (Paper('Nouveau titre', doi='10.1/abc'), {'DOI': 'https://doi.org/10.1/ABC'}, []),
    (Paper('Étude', doi='10.1/abc'), {'title': ' ÉTUDE '}, ['COL']),
])
def test_zotero_reuses_existing_item(zotero_service, paper, item_data, collections):
    service, client = zotero_service
    item = {'key': 'EXISTING', 'version': 1, 'data': {**item_data, 'collections': collections}}
    service.items.append(item)

    assert service.import_paper(paper, 'COL') == 'EXISTING'

    client.create_items.assert_not_called()
    if collections:
        client.addto_collection.assert_not_called()
    else:
        client.addto_collection.assert_called_once_with('COL', item)


def test_zotero_creates_distinct_item_and_reuses_it_on_next_import(zotero_service):
    service, client = zotero_service
    service.items.append({'key': 'OLD', 'data': {'title': 'Étude', 'DOI': '10.1/old'}})
    client.item_template.return_value = {}
    client.create_items.return_value = {'successful': {'0': {'key': 'NEW'}}}
    client.item.return_value = {'key': 'NEW', 'data': {'DOI': '10.1/new', 'collections': ['COL']}}
    paper = Paper('Étude', doi='10.1/new', authors=['A. Auteur', ''])

    assert service.import_paper(paper, 'COL') == 'NEW'
    assert service.import_paper(paper, 'COL') == 'NEW'

    client.item_template.assert_called_once_with('journalArticle')
    client.create_items.assert_called_once()
    data = client.create_items.call_args.args[0][0]
    assert data['DOI'] == paper.doi
    assert data['collections'] == ['COL']
    assert data['creators'] == [{'creatorType': 'author', 'name': 'A. Auteur'}]
    client.addto_collection.assert_not_called()


@pytest.mark.parametrize('root_exists', [True, False])
def test_zotero_uses_only_top_level_collection(zotero_service, root_exists):
    service, client = zotero_service
    client.collections.return_value = [
        {'key': 'CHILD', 'data': {'name': 'Veille', 'parentCollection': 'OTHER'}},
    ]
    if root_exists:
        client.collections.return_value.append({'key': 'ROOT', 'data': {'name': 'Veille'}})
    client.create_collections.return_value = {'successful': {'0': {'key': 'NEW'}}}

    assert service.collection('Veille') == ('ROOT' if root_exists else 'NEW')

    if root_exists:
        client.create_collections.assert_not_called()
    else:
        client.create_collections.assert_called_once_with([{'name': 'Veille'}])


@pytest.mark.parametrize('upload_result', [{}, {'failure': ['file']}, {'failed': ['file']}])
def test_zotero_reports_failed_pdf_upload(zotero_service, tmp_path, upload_result):
    service, client = zotero_service
    client.children.return_value = [{'data': {'contentType': 'text/plain'}}]
    client.attachment_simple.return_value = upload_result
    path = tmp_path / 'article.pdf'

    if upload_result:
        with pytest.raises(RuntimeError, match='Echec upload PDF'):
            service.attach('ITEM', path)
    else:
        service.attach('ITEM', path)
    client.attachment_simple.assert_called_once_with([str(path)], 'ITEM')


def test_zotero_skips_existing_pdf(zotero_service, tmp_path):
    service, client = zotero_service
    client.children.return_value = [{'data': {'contentType': 'application/pdf'}}]

    service.attach('ITEM', tmp_path / 'article.pdf')

    client.attachment_simple.assert_not_called()


@pytest.fixture
def pdf_paper():
    return Paper('Étude', abstract='Résumé de secours', pdf='https://example.test/article.pdf')


def pdf_bytes(text):
    with fitz.open() as document:
        document.new_page().insert_textbox(fitz.Rect(36, 36, 550, 750), text)
        return document.tobytes()


@pytest.mark.parametrize('max_chars', [100, 1000])
def test_fetch_pdf_uses_cached_file(monkeypatch, tmp_path, pdf_paper, max_chars):
    download = Mock(side_effect=AssertionError('Téléchargement inattendu'))
    monkeypatch.setattr(services.requests, 'get', download)
    path = tmp_path / f'{pdf_paper.key}.pdf'
    path.write_bytes(pdf_bytes(('Texte scientifique de test.\n') * 15))

    result_path, text, result_basis = services.fetch_pdf(pdf_paper, tmp_path, 1, max_chars)

    assert result_path == path
    assert result_basis == 'extraits PDF sélectionnés (partiels)'
    assert text.startswith('[Page 1] Texte scientifique de test.')
    assert 0 < len(text) <= max_chars
    download.assert_not_called()


@pytest.mark.parametrize('kind', ['short', 'not_pdf', 'too_large'])
def test_fetch_pdf_falls_back_to_abstract(monkeypatch, tmp_path, pdf_paper, kind):
    payloads = {
        'short': pdf_bytes('Texte bref'),
        'not_pdf': b'<html>not a PDF</html>',
        'too_large': b'%PDF-' + b'x' * (1024 * 1024),
    }
    response = Mock()
    response.iter_content.return_value = iter([payloads[kind][:32], payloads[kind][32:]])
    request = MagicMock()
    request.return_value.__enter__.return_value = response
    monkeypatch.setattr(services.requests, 'get', request)
    path = tmp_path / f'{pdf_paper.key}.pdf'

    result = services.fetch_pdf(pdf_paper, tmp_path, 1, 1000)

    request.assert_called_once_with(pdf_paper.pdf, stream=True, timeout=45)
    response.raise_for_status.assert_called_once_with()
    if kind == 'short':
        assert result == (path, pdf_paper.abstract, 'abstract (PDF non extractible)')
        assert path.read_bytes() == payloads[kind]
    else:
        assert result == (None, pdf_paper.abstract, 'abstract (PDF indisponible: ValueError)')
        assert not path.exists()

@pytest.mark.parametrize('existing_md5', [None, 'abc123'])
def test_local_pdf_upload(zotero_service, tmp_path, existing_md5):
    service, remote = zotero_service
    service.attachment_mode = 'local'
    service.local = local = Mock()
    local.children.return_value = [{'data': {'contentType': 'application/pdf', 'md5': existing_md5}}]
    local.upload_attachments.return_value = {}
    path = tmp_path / 'article.pdf'
    path.write_bytes(b'%PDF-test')
    service.attach('ITEM', path)
    remote.attachment_simple.assert_not_called()
    local.attachment_simple.assert_not_called()
    if existing_md5:
        local.upload_attachments.assert_not_called()
    else:
        local.upload_attachments.assert_called_once()
        args, kwargs = local.upload_attachments.call_args
        assert kwargs['parentid'] == 'ITEM'
        assert args[0][0]['filename'] == str(path.resolve())
        assert args[0][0]['linkMode'] == 'imported_file'


def test_disabled_pdf_upload(zotero_service, tmp_path):
    service, client = zotero_service
    service.attachment_mode = 'none'
    service.attach('ITEM', tmp_path / 'article.pdf')
    client.children.assert_not_called()
    client.attachment_simple.assert_not_called()


def test_local_client_uses_persistent_key(zotero_service, monkeypatch):
    service, client = zotero_service
    service.attachment_mode = 'local'
    monkeypatch.setenv('ZOTERO_LOCAL_API_KEY', 'local-test-key')
    service.attachment_client()
    assert zotero.Zotero.call_args.kwargs['local'] is True
    assert zotero.Zotero.call_args.kwargs['local_api_key'] == 'local-test-key'


def test_local_connection_failure(zotero_service, tmp_path):
    service, client = zotero_service
    service.attachment_mode = 'local'
    service.local = local = Mock()
    local.children.side_effect = ConnectionError('Zotero fermé')
    with pytest.raises(ConnectionError):
        service.attach('ITEM', tmp_path / 'article.pdf')
    local.upload_attachments.assert_not_called()


def test_bibliographic_pdf_name():
    data = {'creators': [{'creatorType': 'author', 'lastName': 'Dupont'},
                         {'creatorType': 'author', 'lastName': 'Martin'}],
            'date': '2026-03-01', 'title': 'CFD: ' + 'x'*120}
    assert services.bibliographic_pdf_name(data) == 'Dupont et al. - 2026 - CFD_ ' + 'x'*95 + '.pdf'
    assert services.bibliographic_pdf_name({}) == 'article.pdf'
    assert services.bibliographic_pdf_name({'title': 'CON'}) == '_CON.pdf'


def test_local_bibliographic_upload(zotero_service, tmp_path, monkeypatch):
    service, remote = zotero_service
    service.attachment_mode = 'local'
    service.local = local = Mock()
    service.configure({'pdf_naming': {'enabled': True}})
    local.children.return_value = []
    local.item.return_value = {'data': {'title': 'CFD', 'date': '2026'}}
    path = tmp_path / 'cache.pdf'
    path.write_bytes(b'%PDF-test')
    from pathlib import Path
    def upload(attachments, parentid):
        renamed = Path(attachments[0]['filename'])
        assert renamed.name == '2026 - CFD.pdf'
        assert renamed.read_bytes() == path.read_bytes()
        assert attachments[0]['title'] == 'PDF'
        assert parentid == 'ITEM'
        return {}
    local.upload_attachments.side_effect = upload
    service.attach('ITEM', path)
    assert path.is_file()
    assert not Path(local.upload_attachments.call_args.args[0][0]['filename']).exists()


def test_exact_doi_precedes_title_and_ignores_attachment(zotero_service):
    service, client = zotero_service
    service.items.extend([
        dict(key='FILE', data=dict(itemType='attachment', title='CFD', collections=[])),
        dict(key='TITLE', version=1, data=dict(title='CFD', collections=[])),
        dict(key='DOI', data=dict(title='Updated', DOI='10.1/abc', collections=['COL'])),
    ])
    assert service.import_paper(Paper('CFD', doi='https://doi.org/10.1/ABC'), 'COL') == 'DOI'
    assert service.import_paper(Paper('CFD'), 'COL') == 'TITLE'
    client.create_items.assert_not_called()


def test_version_and_collections_across_topics(zotero_service):
    service, client = zotero_service
    paper = Paper('CFD')
    service.items.append(dict(key='KEY', version=1, data=dict(title='CFD', collections=['BASE'])))
    client.item.return_value = dict(key='KEY', version=2,
                                    data=dict(title='CFD', collections=['BASE', 'A', 'OTHER']))
    for collection in ['A', 'A', 'B', 'B']:
        assert service.import_paper(paper, collection) == 'KEY'
    client.item.assert_called_once_with('KEY')
    assert client.addto_collection.call_count == 2
    assert client.addto_collection.call_args.args == ('B', client.item.return_value)


def test_failed_patch_can_be_retried(zotero_service):
    service, client = zotero_service
    service.items.append(dict(key='KEY', version=1, data=dict(title='CFD', collections=[])))
    client.addto_collection.side_effect = [ConnectionError(), None]
    with pytest.raises(ConnectionError):
        service.import_paper(Paper('CFD'), 'A')
    assert service.import_paper(Paper('CFD'), 'A') == 'KEY'
    assert client.addto_collection.call_count == 2


def test_unchanged_response_checks_membership(zotero_service):
    service, client = zotero_service
    client.item_template.return_value = {}
    client.create_items.return_value = {'unchanged': {'0': 'KEY'}}
    client.item.return_value = dict(key='KEY', version=1, data=dict(title='CFD', collections=[]))
    for _ in range(2):
        assert service.import_paper(Paper('CFD'), 'A') == 'KEY'
    client.addto_collection.assert_called_once()
    client.create_items.assert_called_once()


def test_incomplete_notice_does_not_replace_unknown_collections(zotero_service):
    service, client = zotero_service
    service.items.append(dict(key='KEY', data=dict(title='CFD')))
    client.item.return_value = dict(key='KEY', data=dict(title='CFD'))
    with pytest.raises(services.ZoteroWriteError, match='version ou collections'):
        service.import_paper(Paper('CFD'), 'A')
    client.addto_collection.assert_not_called()
    client.create_items.assert_not_called()


def test_pyzotero_patch_refreshes_missing_version(monkeypatch):
    """Exécuter le vrai addto_collection en simulant uniquement le transport HTTP."""
    monkeypatch.setenv('ZOTERO_LIBRARY_ID', '123')
    monkeypatch.setenv('ZOTERO_API_KEY', 'dummy')
    monkeypatch.setenv('ZOTERO_LIBRARY_TYPE', 'user')
    monkeypatch.setattr(zotero.Zotero, 'top', lambda self: [])
    monkeypatch.setattr(zotero.Zotero, 'everything', lambda self, rows: rows)
    service = services.Zotero()
    service.items.append(dict(key='KEY', data=dict(title='CFD', collections=[])))
    fresh = dict(key='KEY', version=42, data=dict(title='CFD', collections=['ORIGINAL']))
    monkeypatch.setattr(service.z, 'item', Mock(return_value=fresh))
    request = Mock(return_value=Mock(headers={}, status_code=204))
    monkeypatch.setattr(service.z.client, 'request', request)
    assert service.import_paper(Paper('CFD'), 'TARGET') == 'KEY'
    request.assert_called_once()
    assert request.call_args.args[0] == 'PATCH'
    assert request.call_args.kwargs['headers']['If-Unmodified-Since-Version'] == '42'
    assert request.call_args.kwargs['json']['collections'] == ['ORIGINAL', 'TARGET']
