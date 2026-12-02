import pytest
from bibliowatch.naming import render_filename, naming_settings, DEFAULT_TEMPLATE

def test_custom_template():
    assert render_filename('{{ year prefix="[" suffix="] " }}{{ title truncate="3" }}', {'date':'2026','title':'abcdef'}) == '[2026] abc.pdf'

def test_missing_field():
    assert render_filename(DEFAULT_TEMPLATE, {'title':'CFD'}) == 'CFD.pdf'

@pytest.mark.parametrize('template', ['{{ unknown }}', '{{ title truncate="0" }}', '{{ title bad="x" }}', '{{ title', '{{ title truncate="abc" }}'])
def test_invalid_template(template):
    with pytest.raises(ValueError):
        render_filename(template, {})

def test_settings():
    assert naming_settings({'pdf_naming':{'enabled':False}}) == (False, DEFAULT_TEMPLATE)
    with pytest.raises(ValueError):
        naming_settings({'pdf_naming':{'enabled':'false'}})
