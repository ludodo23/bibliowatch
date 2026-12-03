# BiblioWatch — Roadmap

> Plan de développement. V1 : prototype existant ; intégrations réelles à valider.

## Principes

- Développement dans VS Code/Cline, exécution autonome Windows/Linux sans MCP requis.
- Workflow Python déterministe ; skills scientifiques réutilisables et profils de recherche distincts.
- Profil prioritaire : **CFD / PIML**, turbulence RANS, fermetures, modélisation pariétale, maillage et benchmarks.
- Sources ouvertes d'abord ; services scientifiques premium facultatifs.
- Résultats traçables : titre, auteurs, DOI/URL, statut de publication, accès documentaire, comparaison avec une CFD conventionnelle correctement validée.
- Tests unitaires, d'intégration et évaluation scientifique ; jamais de références inventées.

## Versions

| Version | Priorité | Objectif | Sortie attendue |
|---|---|---|---|
| V1.0 | existant | OpenAlex/Europe PMC, Zotero, Logseq, SQLite, Streamlit et CLI | Validation réelle des intégrations encore nécessaire |
| V1.1 | P0 | Skills & Profiles | `SKILL.md`, profil `cfd-piml`, schémas validés, prompts hors code |
| V1.2 | P0 | Scientific Reliability | DOI, prépublications, preuves documentaires, évaluation scientifique |
| V1.3 | P1 | Scientific Discovery | arXiv, Semantic Scholar, Unpaywall, GitHub/Zenodo, benchmarks CFD |
| V1.4 | P1 | Production Ready | Reprise, idempotence, quotas, budget, CI, planification vendredi |
| V1.5 | P2 | Research Workspace | Gestion et contrôle humain dans le dashboard |
| V2.0 | P2 | Scientific AI Hub | Fournisseurs interchangeables, Consensus puis Elicit/Scite facultatifs |
| V3.0 | P3 | Knowledge Graph | Citations, concepts et tendances liés à Zotero/Logseq |
| V4.0 | P3 | Research Copilot | Lacunes, hypothèses, choix de benchmarks, protocoles de validation |

## Chemin critique

1. **V1.1** : modèle et chargement des skills, profil CFD/PIML, `scientific-screening`, `scientific-article-analysis`, `scientific-weekly-review`, validation Pydantic et intégration au pipeline.
2. **V1.2** : vérification réelle via Crossref/DataCite, typage prépublication, traçabilité des affirmations et corpus annoté CFD/PIML.
3. **V1.3** : arXiv pour les prépublications CFD/ML ; pagination, ressources logiciels/données et référentiels de benchmarks.
4. **V1.4** : fiabilisation des exécutions périodiques et contrôle du coût avant exploitation sans surveillance.
5. **V1.5–V4** : fonctions d'interface et de recherche avancée après validation du socle.

## Définition de terminé

Chaque issue doit inclure tests appropriés, documentation, erreurs explicites, absence de régression et compatibilité Windows/Linux lorsque concerné. Les intégrations payantes doivent se désactiver sans bloquer la veille gratuite.

## Liens

- [Backlog GitHub Issues](https://github.com/ludodo23/bibliowatch/issues)
- [Configuration CFD/PIML](https://github.com/ludodo23/bibliowatch/blob/main/config/settings.yaml)

Les priorités et versions figurent dans les titres des issues (`[V1.1][P0]`, etc.) afin de conserver un classement même sans GitHub Milestones.
