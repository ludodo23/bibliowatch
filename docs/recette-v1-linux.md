# BiblioWatch 1.0.0 — compte rendu de recette Linux

## Périmètre et résultats

| Révision | Tests réussis | Couverture lignes et branches combinées |
|---|---:|---:|
| Tag v1.0.0 et main, 81f6cae | 163 | 87 % |
| Correctifs isolés, recette-v1-zotero, 7a53d27 | 180 | 88 % |
| Expériences combinées, integration-bw006-bw007, 3f00039 | 216 | Non mesurée |

Le nombre de tests varie avec les fonctionnalités incluses. Python 3.12.14 sous Linux. Sur le tag, installation pip dans un environnement vierge avec extras dev et documentation, pip check réussi. Sur les deux branches de travail, exécution des sources avec PyZotero 1.17.0 puis 1.18.0. Les deux versions donnent les mêmes nombres de tests réussis. La construction MkDocs stricte réussit sur le tag et sur les correctifs isolés.

## Contrôles sur le tag publié

- CLI installée, configuration valide acceptée, max_pdf_mb invalide refusé avec code 2.
- Les cinq vues du tableau de bord se chargent dans Streamlit AppTest sur une base de test vide. Le rendu visuel en navigateur reste à vérifier.
- Sauvegarde ZIP et restauration d’une base de test fermée, d’un PDF synthétique et d’une note. Empreintes identiques et contrôle d’intégrité SQLite réussi.
- OpenAlex a fourni deux notices avec titre et identifiant. Europe PMC a signalé une indisponibilité temporaire HTTP 503 à trois reprises. Aucune clé transmise.

## Correctifs et contrôles de régression

1. Sur le tag, une notice sans version reproduit KeyError dans PyZotero 1.17.0. Le test utilise addto_collection et intercepte la requête HTTP. La correction recharge les métadonnées et préserve les collections avec la version actualisée. La cause exacte du ticket #30 reste à confirmer sur la bibliothèque concernée.
2. Un DOI identique a priorité sur une correspondance de titre. Une nouvelle sélection dans la même collection évite un nouvel ajout. Les erreurs d’écriture ne recopient plus les messages libres du serveur dans SQLite.
3. Scénario de deux articles avec services simulés et vrais fichiers locaux. Le dry-run évite Zotero. Un refus produit une exécution partielle. La relance réussit, réutilise la fiche valide et conserve une annotation manuelle.
4. Les recherches HTTP 502, 503 ou 504 peuvent être répétées une fois après deux secondes par défaut. Un Retry-After exprimé en secondes jusqu’à dix secondes est respecté. Un délai plus long ou illisible empêche la reprise immédiate. Comportement testé par simulation. La disponibilité réelle d’Europe PMC reste à confirmer.

## Branches et réserves

Les six branches distantes présentes avant publication ont été vérifiées. Les branches 61, 65 et 71 diffèrent des évolutions ultérieures de main sur les fiches, passages et réponses partielles. Elles ont été conservées séparément. La branche d’intégration combine BW-006 (85e590f) et BW-007 (c823600), les deux commits de comparaison et de benchmark et les correctifs V1. Les conflits dans cli.py et reanalysis.py sont résolus. Le choix du prompt et du profil d’extraction est testé ensemble.

La recette conserve main et le tag v1.0.0 intacts. Pas de validation sur Windows, sur la RTX, avec un modèle Ollama réel, une bibliothèque Zotero distante, Zotero Desktop, WebDAV ou un graphe Logseq personnel. La justesse scientifique des fiches reste à mesurer sur corpus réel. Ces résultats ne valent pas validation complète de mise en production.

## Mesure BW-007 sur deux PDF

Lancer `python experiments/bw007_coverage.py data/bw003` avec les deux PDF
locaux `les.pdf` (DOI 10.1017/jfm.2026.12342) et `rans.pdf` (DOI
10.48550/arxiv.2612.10832). Le script vérifie les empreintes des fichiers
et retrouve des groupes de termes sur la page attendue, dans un même
passage. La normalisation Unicode sert uniquement à repérer les termes.
`not_in_passages` signifie « non retrouvé dans les extraits ». Le document
peut contenir l’information ailleurs.

Avec PyMuPDF 1.28.2, les 64 extractions respectent leur budget. Les
colonnes de chaque article suivent les budgets de 3 000, 5 000, 7 500
et 10 000 caractères. Le CSV `experiments/bw007_results.csv` détaille
le volume de texte, les pages et les fins sans ponctuation terminale.
Ce dernier indicateur peut aussi compter des titres et des équations.

| Profil | Repères LES sur 4 | Repères RANS sur 5 |
|---|---|---|
| baseline | 2, 2, 2, 3 | 0, 0, 0, 0 |
| bw007 | 1, 1, 1, 1 | 0, 0, 0, 0 |
| V2 | 1, 1, 1, 1 | 2, 2, 2, 2 |
| V3 | 0, 0, 0, 0 | 2, 2, 2, 2 |
| V4 | 1, 1, 1, 1 | 0, 1, 1, 3 |
| V5 | 0, 0, 0, 1 | 0, 0, 0, 0 |
| V6 | 0, 0, 0, 0 | 1, 1, 2, 2 |
| V7 | 1, 1, 1, 1 | 4, 4, 4, 4 |

V7 retrouve le solveur, le maillage, les valeurs de y+ et une limite
du modèle RANS, mais manque la géométrie. Pour LES, il ne conserve que
le repère de limitation. La sélection par défaut est maintenue.
Les caractères mesurent le volume transmis, sans estimation de coût en
tokens. Vérifier la force probante des citations avec un lecteur du domaine
avant toute généralisation. Deux articles ne suffisent pas à classer les profils.

### Vérification des passages à 5 000 caractères

Contrôle documentaire assisté, à confirmer en revue humaine. Dans RANS V7,
P19, P20 et P21 donnent respectivement le solveur d’évaluation, les dimensions
des maillages et les deux bornes de y+ (page 22). P27 précise la condition
limitant la correction positive (page 30). La sélection LES V7, P28,
attribue la restriction sur le forçage à tous les modèles comparés (page 25).
Dans LES baseline, P25 contient deux repères mais décrit seulement la
comparaison a priori. Ce passage seul ne justifie aucune conclusion sur
la performance a posteriori. Compter les repères sans vérifier leur sens
surestimerait donc la qualité de la preuve.

## Reproduire une réanalyse

La commande suivante utilise les variantes par défaut. Remplacer IDENTIFIANT
par un identifiant obtenu avec `bibliowatch list-local`.

```bash
bibliowatch reanalyze --paper-id IDENTIFIANT --analysis-prompt baseline --extraction-profile baseline --trace-passages
```

Avec les profils BW-006 et BW-007 installés, remplacer la consigne par
`bw006` et le profil d’extraction par `bw007-v7`. Pour isoler l’effet de
chaque réglage, ne changer qu’un paramètre à la fois. La trace contient
les deux choix et les extraits du PDF. Garder ces fichiers locaux.

## Référentiel scientifique BW-003

`corpus/bw003/reference.yaml` contient des reformulations des faits relevés
dans les deux PDF publics, leurs empreintes et les résultats historiques
disponibles. Numérotation physique depuis 1. Conserver les fichiers hors
Git sous `data/bw003/les.pdf` et `data/bw003/rans.pdf`. Lancer
`python -m bibliowatch.reference data/bw003`. En cas de divergence, vérifier
la version du document avant de modifier la référence.

Les tests déterministes emploient du texte fictif. La revue sémantique
reste à faire par un lecteur humain sur les pages indiquées. Pour chaque
fait, relever accord, contradiction ou information insuffisante, et vérifier
séparément la cible des limitations. Les scores subjectifs et les réponses
d’origine indisponibles ne sont pas reconstitués.
