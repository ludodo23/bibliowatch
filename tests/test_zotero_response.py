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
