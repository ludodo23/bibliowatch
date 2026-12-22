import pytest
from jsonschema import Draft202012Validator
from bibliowatch.contracts import ScreeningDecision, ArticleAnalysis, WeeklyReview, screening
from bibliowatch.scientific import verified_analysis, parse_digest


@pytest.mark.parametrize('model', [ScreeningDecision, ArticleAnalysis, WeeklyReview])
def test_export(model):
    Draft202012Validator.check_schema(model.model_json_schema())


@pytest.mark.parametrize('raw', ['{"score":null,"reason":"inconnu"}',
    '{"score":10,"score":100,"reason":"test"}', '{"score":90,"reason":1}',
    '{"score":90,"reason":"   "}', '{"score":"90","reason":"test"}',
    '{"score":90,"reason":"test","secret":true}'])
def test_bad_screening(raw):
    with pytest.raises(ValueError):
        screening(raw)


def test_extra_analysis_keys_and_invalid_digest():
    with pytest.raises(ValueError, match='inattendue'):
        verified_analysis('{"objectif":[],"other":1}', 'doc')
    with pytest.raises(ValueError, match='schéma'):
        parse_digest('{"convergences":[],"divergences":[],"limites":[],"pistes":[],"extra":1}', [])
