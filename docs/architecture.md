# Architecture V1 — flux et responsabilités

Cette page décrit le **code de `main` au 3 décembre 2026**, avec le correctif de quotas LLM du [ticket #33](https://github.com/ludodo23/bibliowatch/issues/33). Elle ne décrit pas une architecture cible.

## Composants et flux

```mermaid
flowchart TB
    H["Planificateur externe<br/>Task Scheduler / cron"] --> CLI["CLI bibliowatch run"]
    U["Utilisateur"] --> CLI
    U --> UI["Dashboard Streamlit"]
    ENV[".env : identifiants / modèle"] --> CLI
    YAML["config/settings.yaml : thèmes / seuils / PDF"] --> CLI
    CLI --> PIPE["pipeline.py : veille et orchestration"]
    PIPE --> SRC["sources.py : requêtes bibliographiques"]
    SRC --> OA["OpenAlex API"]
    SRC --> PMC["Europe PMC API"]
    PIPE --> LLM["services.LLM : API compatible OpenAI"]
    LLM --> HOST["Groq / OpenAI / Ollama<br/>selon configuration"]
    PIPE --> Z["services.Zotero"]
    Z --> ZWEB["Zotero Web API<br/>métadonnées / collections"]
    Z --> ZLOCAL["Zotero Desktop<br/>API locale : PDF, mode local"]
    Z --> ZREMOTE["Zotero Web API<br/>PDF, mode remote"]
    ZLOCAL -. "Synchronisation effectuée par Zotero" .-> WEBDAV["WebDAV / Koofr<br/>si configuré dans Zotero"]
    PIPE --> PDF["data/pdf/*.pdf : cache"]
    PIPE --> DB["data/watch.db : SQLite"]
    PIPE --> LOG["output/pages/*.md<br/>notes Logseq"]
    UI --> DB
    UI --> YAML
    LOG -. "Indexation par Logseq<br/>si graphe configuré" .-> APP["Application Logseq"]
```

**Précisions :** Zotero reçoit les métadonnées via son API distante même si le transfert PDF utilise l'API locale. Koofr n'est **jamais** appelé directement par BiblioWatch : Zotero Desktop en assure la synchronisation WebDAV. Les pages Logseq sont des fichiers Markdown écrits sur disque, sans appel API Logseq. SQLite est local ; les services LLM et bibliographiques impliquent des échanges réseau, sauf fournisseur local (par exemple Ollama).

## Moments exacts des appels

| Moment | Composant | Condition | Effet |
|---|---|---|---|
| Démarrage `run` | `LLM()`, `Zotero()` | LLM toujours ; Zotero sauf `--dry-run` | Création clients, lecture des articles Zotero existants en mode réel |
| Avant les recherches | Zotero Desktop local | Mode PDF `local` et PDF en cache non marqué importé | Réessaie les pièces jointes en attente avant OpenAlex |
| Pour chaque requête/thème | OpenAlex / Europe PMC | Source activée dans le YAML | Métadonnées de candidats |
| Pour **chaque candidat dédoublonné** | `LLM.score()` → `LLM.ask()` | Tant que le plafond d'appels n'est pas atteint | Score de pertinence, y compris pour les articles finalement exclus |
| Pour chaque **article retenu** | Zotero Web API | Mode réel, après sélection par score et classement | Recherche/création collection, association ou création d'article |
| Pour chaque article retenu | `fetch_pdf()` → URL OA | Mode réel, URL HTTPS de PDF disponible | Télécharge si non en cache ; extrait le texte avec PyMuPDF ou utilise le résumé |
| Après récupération PDF | Zotero API locale / distante | Mode PDF `local` / `remote` et PDF disponible | Attache le PDF ; `none` ne transfère rien |
| Pour chaque article retenu | `LLM.ask()` | Mode réel **et** analyse absente ou source (`basis`) différente du cache | Fiche scientifique ; sinon reprise de l'analyse en cache |
| Après analyse article | Écriture Markdown / SQLite | Article traité sans exception | Fiche Logseq et décision `done` |
| Fin de **chaque thème** | `LLM.ask()` | Mode réel et au moins une fiche analysée dans l'exécution | Synthèse transversale ; sinon message statique |
| Fin du thème | SQLite / Markdown | Synthèse obtenue | Écrit page de synthèse, référence dans `digests`, journal |
| Consultation | Streamlit | Dashboard lancé séparément | Lit SQLite et permet de modifier les seuls paramètres Zotero du YAML |

Les limites de `max_llm_calls_per_run` portent sur le **nombre d'appels logiques au client**, pas sur les tokens par minute. Les erreurs HTTP 429 sont réessayées par BiblioWatch au plus trois tentatives avec `Retry-After` ou temporisation bornée ; les réessais internes du client sont désactivés pour éviter le cumul.

## Stockage local

- `data/watch.db` : tables `runs`, `papers`, `decisions`, `events`, `digests`, `pending_digests` (synthèses à reprendre) ; table `pdf_imports` créée en mode local pour suivre les importations PDF.
- `data/pdf/<identifiant>.pdf` : fichier brut téléchargé et conservé, même si Zotero est momentanément inaccessible.
- `output/pages/*.md` : fiches et synthèses pour Logseq. Les notes existantes ne sont **pas écrasées**.
- `.env` : secrets et fournisseur LLM, non versionnés ; `config/settings.yaml` : configuration scientifique et Zotero.

## Erreurs et limitations V1

- Une erreur de recherche bibliographique est enregistrée, et les autres requêtes continuent.
- Les erreurs de scoring et d'analyse d'un article sont enregistrées, puis le traitement continue.
- En mode PDF `local`, la mise en attente et la relance de l'upload sont implémentées. Si Zotero Desktop est indisponible, les autres PDF de cette exécution sont laissés en attente.
- **Une erreur pendant la synthèse transversale, comme HTTP 429, conserve les fiches et inscrit une tâche dans `pending_digests`.** L'exécution devient `partial`. La commande `bibliowatch resume` reprend uniquement ces tâches, sans rechercher à nouveau ni importer des articles. Le statut historique de l'exécution initiale reste `partial`.
- Le dashboard ne lance pas lui-même la veille : `bibliowatch run` ou un planificateur externe est nécessaire.

Voir aussi [séquence complète](sequence.md) et [exploitation / documentation auto](exploitation.md).

## Consigne expérimentale BW-006

Le registre Python `bibliowatch.scientific.ANALYSIS_PROMPTS` expose
`baseline` (consigne V1) et `bw006` (consigne V1 suivie d’une grille CFD).
La veille habituelle conserve la consigne V1. Pour évaluer la variante,
conserver le même modèle et les mêmes passages, puis contrôler la couverture
du solveur, du maillage et de y+, la distinction des comparateurs et la
justification de chaque limite. Une rubrique peut rester vide si les
extraits ne permettent aucune conclusion.

## Contrats de sortie JSON

`python -m bibliowatch.contracts` exporte les trois schémas JSON issus des
modèles Pydantic stricts. Aucun score textuel, booléen, hors plage ou inconnu
(`null`) ne déclenche un import. Les rubriques factuelles absentes ou nulles
sont normalisées en listes vides, sans inférer de fait. Les limites invalides
et hypothèses mal formées sont comptées et signalées. Les identifiants de
passages et d’articles restent vérifiés après le contrôle de structure.
