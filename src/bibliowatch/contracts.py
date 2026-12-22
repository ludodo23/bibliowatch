"""Contrats JSON stricts, indépendants du fournisseur de modèle."""
import json
from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, ValidationError, model_validator

Text = Annotated[str, StringConstraints(min_length=1, pattern=r'\S')]


class StrictModel(BaseModel):
    model_config = ConfigDict(strict=True, extra='forbid')


class ScreeningDecision(StrictModel):
    score: Annotated[int, Field(ge=0, le=100)] | None
    reason: Text


class Claim(StrictModel):
    affirmation: Text
    passage_id: Text | None = None
    citation: Text | None = None

    @model_validator(mode='after')
    def require_source(self):
        if not (self.passage_id or self.citation):
            raise ValueError('preuve absente')
        return self


class Limitation(Claim):
    cible: Literal['modele', 'comparateurs', 'protocole']
    indice_cible: Annotated[str, StringConstraints(min_length=8)]


class ArticleAnalysis(StrictModel):
    objectif: list[Claim]
    methode: list[Claim]
    resultats: list[Claim]
    limites: list[Limitation]
    pistes: list[Text]


class Comparison(StrictModel):
    affirmation: Text
    articles: Annotated[list[Text], Field(min_length=1)]


class WeeklyReview(StrictModel):
    convergences: list[Comparison]
    divergences: list[Comparison]
    limites: list[Comparison]
    pistes: list[Comparison]


def validate(model, obj, message):
    try:
        return model.model_validate(obj)
    except ValidationError:
        raise ValueError(message) from None


def strict_object(pairs):
    obj = dict(pairs)
    if len(obj) != len(pairs):
        raise ValueError('Clé JSON dupliquée')
    return obj


def screening(raw):
    obj = json.loads(raw.strip().removeprefix('```json').removesuffix('```').strip(),
                     object_pairs_hook=strict_object)
    decision = validate(ScreeningDecision, obj, 'Score invalide')
    if decision.score is None:
        raise ValueError('Score inconnu')
    return decision.score, decision.reason


if __name__ == '__main__':
    models = (ScreeningDecision, ArticleAnalysis, WeeklyReview)
    print(json.dumps({cls.__name__: cls.model_json_schema() for cls in models}, indent=2))
