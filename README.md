# BiblioWatch V1

![Logo BiblioWatch](assets/bibliowatch-logo.svg)


Veille scientifique autonome, sans MCP ni abonnement scientifique obligatoire. Python 3.11+, Windows/Linux. Sources OpenAlex et Europe PMC. LLM compatible OpenAI (dont Ollama), Zotero Web API, Logseq sur fichiers Markdown, SQLite, dashboard Streamlit local.

## Licence

BiblioWatch est distribué sous licence **CeCILL-C version 1.0**. Lire les textes officiels complets : [LICENSE.fr](LICENSE.fr) et [LICENSE.en](LICENSE.en). Les dépendances tierces conservent leurs licences respectives.

## Architecture et flux d'une veille

Le diagramme montre **quand les composants interviennent** dans une exécution réelle. Le diagramme de séquence détaillé et les cas `--dry-run` / Zotero local sont décrits dans la [documentation technique](docs/index.md).

```mermaid
flowchart TD
    START["Planificateur Windows / cron ou CLI"] --> CONF["Charger .env + config/settings.yaml"]
    CONF --> RETRY["Retry des PDF en attente<br/>si Zotero Desktop local"]
    RETRY --> SEARCH["OpenAlex / Europe PMC<br/>recherche des candidats"]
    SEARCH --> SCORE["LLM #1 : score de pertinence<br/>pour chaque candidat dédoublonné"]
    SCORE --> SELECT["Classement : seuil et max_selected"]
    SELECT --> ZOT["Zotero Web API : collection<br/>et métadonnées des articles retenus"]
    ZOT --> PDF["Télécharger PDF OA et extraire<br/>texte avec PyMuPDF"]
    PDF --> ZPDF["Zotero : attacher PDF<br/>local / remote / none"]
    ZPDF --> CACHE{"Analyse en cache<br/>avec même base ?"}
    CACHE -- "Non" --> ANALYSIS["LLM #2 : fiche scientifique"]
    CACHE -- "Oui" --> NOTES["SQLite + fiche Markdown Logseq"]
    ANALYSIS --> NOTES
    NOTES --> DIGEST["LLM #3 : synthèse par thème<br/>si au moins une fiche analysée"]
    DIGEST --> OUT["SQLite + synthèse Markdown Logseq"]
    OUT --> UI["Dashboard Streamlit : lecture SQLite"]
```

**Important :** les scores LLM sont calculés avant toute sélection, tandis que les analyses LLM ne sont recalculées que si le cache n'est pas réutilisable. En `--dry-run`, seul le scoring LLM et l'historique SQLite sont produits ; il n'y a pas d'import Zotero, d'analyse ni de synthèse. L'accès à Koofr/WebDAV est effectué par **Zotero Desktop**, pas par BiblioWatch. Les erreurs 429 et la reprise ciblée des synthèses sont encore suivies dans le [ticket #33](https://github.com/ludodo23/bibliowatch/issues/33).

**Documentation complète :** [Architecture et outils](docs/architecture.md) · [Séquence de tous les appels](docs/sequence.md) · [Exploitation et publication automatique](docs/exploitation.md) · [Roadmap](docs/ROADMAP.md).

Le site documentaire est construit automatiquement sur chaque PR et publié sur GitHub Pages après fusion dans `main` (une fois Pages activé dans les paramètres du dépôt).

## Installation
Ouvrir ce dossier dans VS Code. Linux : `python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'` puis `source .venv/bin/activate`. Windows PowerShell : `python -m venv .venv` puis `.\.venv\Scripts\python.exe -m pip install -e '.[dev]'` et `.\.venv\Scripts\Activate.ps1` (ou utiliser directement le python du venv).
Copier `.env.example` vers `.env`, renseigner les clés. Zotero : https://www.zotero.org/settings/keys (lecture et écriture). OpenAlex : https://openalex.org/. LLM : clé API et modèle réellement disponible; abonnement ChatGPT distinct. Ollama : URL http://localhost:11434/v1, clé ollama, modèle installé. Ne jamais commiter .env.
Modifier config/settings.yaml : thèmes, requêtes, critères, seuil, nombre maximal d'articles, dossier pages Logseq (chemin absolu ou relatif au projet). Utiliser un graphe de test et une bibliothèque Zotero de test avant production.

## Commandes
Depuis la racine : `bibliowatch run --dry-run` (appels LLM réels, écrit historique SQLite mais pas Zotero/Logseq), `bibliowatch run`, `bibliowatch dashboard`, `pytest -q`. Option `--root /chemin/projet` si lancé ailleurs. Dashboard sur http://127.0.0.1:8501. Configuration générale modifiable dans YAML ; les paramètres Zotero sont également éditables dans le dashboard. Les synthèses sont par thème et exécution, datées de la semaine ISO.

## Zotero et PDF (WebDAV / Koofr)

Les métadonnées sont importées via l'API distante. Pour les fichiers, choisir dans Configuration → Zotero — pièces jointes : `remote` (stockage Zotero), `local` (Zotero Desktop 10, notamment WebDAV), ou `none` (aucun transfert PDF). Le mode YAML prime sur `ZOTERO_ATTACHMENT_MODE` dans .env.

Pour le mode local, ouvrir Zotero Desktop, activer son API locale dans les paramètres avancés et configurer WebDAV dans Zotero. Vérifier l'accès à http://localhost:23119/api/users/0/items. Avec Pyzotero 1.17, demander une autorisation persistante :

```sh
pdm run python -c "from pyzotero import Zotero; print(Zotero('0','user',local=True).authorize_local('BiblioWatch'))"
```

Choisir l'autorisation permanente et copier la clé retournée dans `ZOTERO_LOCAL_API_KEY` dans .env (ne pas partager la sortie). Synchroniser les métadonnées avant l'import local. Zotero gère lui-même la synchronisation WebDAV. Si Zotero est fermé ou si le parent n'est pas encore synchronisé, les PDF restent dans data/pdf et sont retentés à la prochaine veille. Les PDF déjà présents sont ignorés.

Dans le dashboard, activer le renommage local et personnaliser le modèle, par défaut :

```yaml
zotero:
  attachment_mode: local
  pdf_naming:
    enabled: true
    template: '{{ firstCreator suffix=" - " }}{{ year suffix=" - " }}{{ title truncate="100" }}'
```

Variables : firstCreator, year, title, journal, doi ; options : prefix, suffix, truncate. Il s'agit d'un sous-ensemble de la syntaxe Zotero, pas du moteur natif. Le titre de la pièce jointe renommée est PDF. Les fichiers déjà importés et le cache ne sont pas renommés. Le dashboard réécrit le YAML sans conserver ses commentaires. Les secrets restent dans .env.

## Intégration continue (CI)

La CI GitHub Actions `.github/workflows/tests.yml` vérifie automatiquement les Pull Requests vers `main`, les commits fusionnés sur `main`, et les déclenchements manuels. Elle utilise Python **3.11** sur **Ubuntu** et **Windows**.

Chaque environnement vérifie `pdm.lock` avec `pdm lock --check`, installe les dépendances de développement avec `pdm sync -G dev`, puis exécute `pdm run test` et `pdm run coverage`. Ces tests sont simulés : **aucune clé LLM ou Zotero n'est nécessaire**.

Avant une fusion, vérifier que les deux jobs `Python 3.11 / ubuntu-latest` et `Python 3.11 / windows-latest` sont verts. Pour les rendre obligatoires : GitHub → Settings → Rules / Branch protection → règle sur `main` → `Require status checks to pass before merging`, sélectionner les deux jobs après leur première exécution. Le workflow de documentation est distinct : il construit le site MkDocs, sans lancer les tests Python.

## Tests et couverture
Depuis la racine, avec PDM : `pdm sync -G dev`, puis `pdm run test` ou `pdm run coverage`.
Avec l'environnement virtuel et l'extra `dev` installés : `pytest` ou `pytest --cov=bibliowatch --cov-branch --cov-report=term-missing`.
Le rapport mesure les lignes et les branches de `bibliowatch` et indique celles qui ne sont pas couvertes. Les tests ne nécessitent ni réseau ni clés d'API.

## Planification
Linux : `crontab -e`, ajouter `0 7 * * 1 /bin/sh /chemin/bibliowatch-v1/scripts/run.sh`. Windows : taskschd.msc, déclencheur hebdomadaire lundi 07h, programme powershell.exe, arguments `-NoProfile -File "C:\chemin\bibliowatch-v1\scripts\run.ps1"`. Autoriser le script selon la politique locale. Configurer exécution dès que possible après un démarrage manqué et éviter les chevauchements. Les logs sont dans data/scheduler.log. Le dashboard et Zotero Desktop peuvent être fermés. La machine doit être allumée, le réseau disponible et Ollama démarré si utilisé.

## Architecture
core.py : modèles, déduplication, SQLite et notes; sources.py : adaptateurs bibliographiques; services.py : LLM, Zotero, PDF; pipeline.py : orchestration; cli.py : interface; dashboard.py : supervision. Tests unitaires et pipeline avec services simulés. Aucun secret nécessaire pour les tests.

## Limites et sécurité
Recette réelle Zotero Desktop / WebDAV effectuée sous Windows, y compris reprise et lecture Android ; la validation globale V1 reste en cours. Les sources sont limitées à une page par requête; fenêtre glissante configurable, pas de rattrapage illimité. Pas de PubMed direct, arXiv, Unpaywall ou Consensus. Les PDF proviennent uniquement des liens OA fournis par les sources; téléchargement peut échouer. Les textes longs sont tronqués, OCR absent. Zotero utilise journalArticle pour tous les types; vérifier métadonnées et upload réel. Déduplication DOI/titre heuristique, pas de fusion complète des versions. Les analyses sont mises en cache mais les scores sont recalculés; une relance n'est pas une reprise transactionnelle. Les notes existantes ne sont jamais écrasées. Pas de synthèse globale tous thèmes ni de comparaison historique. Plafond d'appels LLM, pas de plafond monétaire ni comptabilité tokens ; la gestion robuste des erreurs 429 et la reprise des synthèses sont suivies dans le ticket #33. Les retries internes du fournisseur peuvent augmenter le nombre de requêtes. Les documents sont transmis au fournisseur LLM configuré; vérifier les droits et la confidentialité. Les instructions de protection contre l'injection ne constituent pas une garantie. Vérifier les citations et résultats avant usage scientifique. Ne pas exposer le dashboard sur Internet. Sauvegarder data et Logseq. Le fichier pdm.lock est fourni ; les tests automatisés sont hors réseau.
