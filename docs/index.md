# BiblioWatch — documentation technique

BiblioWatch est une application Python de veille bibliographique scientifique, avec recherche de publications, sélection assistée par LLM, archivage Zotero, fiches Logseq et tableau de bord Streamlit.

Cette documentation porte sur la **V1 telle qu'implémentée** et non sur les fonctions prévues de la roadmap.

## Installation

- **[Utilisateur](installation.md)** — installation avec pip sur Windows/Linux, Docker prévu ultérieurement (non disponible en V1).
- **[Développeur](installation-developpeur.md)** — environnement PDM, tests, couverture et contribution (alternative pip éditable).

## Explorer les flux

- [Architecture et responsabilités](architecture.md) : où circulent les données, quelles API sont contactées et où sont stockés les résultats.
- [Séquence de la veille](sequence.md) : **quand** le LLM intervient pour scorer, analyser et synthétiser, puis quand Zotero et Logseq sont sollicités.
- [Exploitation et publication de la documentation](exploitation.md) : modes PDF, secrets, exécution locale, déploiement GitHub Pages et commandes MkDocs.
- [Recette V1 et critères de gel](recette-v1.md) : protocole de validation réelle, checklist et procès-verbal GO/NO-GO.
- [Roadmap](ROADMAP.md) : fonctionnalités planifiées et versions futures.

## Limites documentées

Le correctif HTTP 429 / reprise des synthèses est intégré à V1, mais sa recette réelle sur le fournisseur configuré reste à valider. Le déploiement Docker est [prévu mais non implémenté](https://github.com/ludodo23/bibliowatch/issues/37).
