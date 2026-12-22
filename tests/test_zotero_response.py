import pytest
from bibliowatch.services import zotero_created_key, ZoteroWriteError

@pytest.mark.parametrize("response", [
    {"successful": {"0": {"key": "ABC12345"}}},
    {"unchanged": {"0": "ABC12345"}},
    {"unchanged": {"0": {"key": "ABC12345"}}},
])
def test_zotero_created_key(response):
    assert zotero_created_key(response) == "ABC12345"

def test_zotero_failure():
    with pytest.raises(ZoteroWriteError, match="400.*Invalid field"):
        zotero_created_key({"successful": {}, "failed": {"0": {
            "code": 400, "message": "Invalid field"
        }}})

def test_zotero_missing_key():
    with pytest.raises(ZoteroWriteError, match="No item key"):
        zotero_created_key({})


@pytest.mark.parametrize('bad', [None, [], {'successful': None}, {'successful': {'0': {'key': []}}}])
def test_malformed_write_response(bad):
    with pytest.raises(ZoteroWriteError):
        zotero_created_key(bad)


def test_legacy_success():
    assert zotero_created_key({'success': {'0': 'ABC12345'}}) == 'ABC12345'


def test_untrusted_failure_does_not_disclose_payload():
    with pytest.raises(ZoteroWriteError) as error:
        zotero_created_key({'failed': {'0': {'code': 'secret', 'message': 'Invalid field secret'}}})
    assert 'secret' not in str(error.value)
