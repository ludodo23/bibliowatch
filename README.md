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

**Important :** les scores LLM sont calculés avant toute sélection, tandis que les analyses LLM ne sont recalculées que si le cache n'est pas réutilisable. En `--dry-run`, seul le scoring LLM et l'historique SQLite sont produits ; il n'y a pas d'import Zotero, d'analyse ni de synthèse. L'accès à Koofr/WebDAV est effectué par **Zotero Desktop**, pas par BiblioWatch. Les erreurs 429 font désormais l'objet de réessais bornés ; les synthèses échouées sont enregistrées en SQLite et peuvent être reprises par `bibliowatch resume` sans nouvelle recherche ni import Zotero (voir [#33](https://github.com/ludodo23/bibliowatch/issues/33)).

**Documentation complète :** [Architecture et outils](docs/architecture.md) · [Séquence de tous les appels](docs/sequence.md) · [Exploitation et publication automatique](docs/exploitation.md) · [Roadmap](docs/ROADMAP.md).

Le site documentaire est construit automatiquement sur chaque PR et publié sur GitHub Pages après fusion dans `main` (une fois Pages activé dans les paramètres du dépôt).

## Installation

### Utilisateur — pip (Docker à venir)

**Python 3.11+ et `pip` suffisent.** Cloner le dépôt complet, créer un environnement virtuel et installer le paquet avec `pip install .`. **PDM est facultatif et réservé au développement.** Aucun paquet PyPI n'est annoncé pour cette version.

**Windows PowerShell** — exécution directe, sans activation du venv :

```powershell
git clone https://github.com/ludodo23/bibliowatch.git
cd bibliowatch
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m bibliowatch.cli dashboard
```

**Linux** :

```bash
git clone https://github.com/ludodo23/bibliowatch.git
cd bibliowatch
python3 -m venv .venv
.venv/bin/python -m pip install .
cp .env.example .env
.venv/bin/python -m bibliowatch.cli dashboard
```

Avant le premier lancement réel, renseigner `.env` et `config/settings.yaml`. Zotero : https://www.zotero.org/settings/keys ; LLM : modèle et clé API réellement disponibles (ou Ollama sur `http://localhost:11434/v1`). Ne jamais commiter `.env`. Tester d'abord avec un graphe Logseq et une bibliothèque Zotero de test.

Pour lancer la veille sans PDM : remplacer `dashboard` par `run --dry-run` (appels LLM réels, SQLite modifiée, pas d'écriture Zotero/Logseq), puis `run` après validation. Les scripts de planification fonctionnent déjà avec `.venv`.

**[Guide complet — utilisateur](docs/installation.md)** · **[Documentation utilisateur en ligne](https://ludodo23.github.io/bibliowatch/installation/)**.

**Docker / Docker Compose :** futur mode d'installation utilisateur, **non implémenté dans la V1** (voir le [ticket #37](https://github.com/ludodo23/bibliowatch/issues/37)).

### Développeur — PDM

Pour contribuer au code, utiliser le workflow PDM et le verrou de dépendances du dépôt :

```bash
pdm sync -G dev
pdm lock --check
pdm run test
pdm run coverage
```

Il est aussi possible de développer sans PDM avec `python -m pip install -e ".[dev]"` dans un environnement virtuel. **[Guide complet — développeur](docs/installation-developpeur.md)** · **[Documentation développeur en ligne](https://ludodo23.github.io/bibliowatch/installation-developpeur/)**.

## Vérifier la configuration avant une veille

BiblioWatch valide désormais `config/settings.yaml` **avant les recherches OpenAlex, les appels LLM et Zotero**. Pour vérifier hors réseau, depuis la racine du dépôt :

```bash
bibliowatch check-config
# ou directement depuis un environnement virtuel Linux :
.venv/bin/python -m bibliowatch.cli check-config
# Windows PowerShell : .\.venv\Scripts\python.exe -m bibliowatch.cli check-config
```

La commande vérifie la syntaxe YAML, les clés obligatoires, types et bornes numériques, thèmes, sources disponibles, requêtes, identifiants uniques et paramètres Zotero / renommage PDF. En cas d'erreur, elle indique le champ concerné (par exemple `max_pdf_mb : entier attendu` ou `topics[0].threshold : entier attendu : 0 à 100`) et retourne le code de sortie **2**, sans démarrer la veille. Les commandes `run`, `resume` et `dashboard` effectuent la même vérification avant le lancement.

## Fiabilité des analyses scientifiques et des notes Logseq

La sortie du LLM pour les fiches est désormais une structure JSON contrôlée par Python : objectif, méthode, résultats, limites et pistes. Une affirmation sans **identifiant valide de passage extrait du PDF ou de l'abstract** n'est pas reprise comme fait ; Python ajoute l'extrait original à la note, sans exiger une copie caractère par caractère par le modèle. Le Markdown Logseq est généré côté Python, et les sources tronquées sont explicitement signalées. Les synthèses hebdomadaires distinguent 0, 1 et plusieurs articles ; le cas d'un seul article n'invente aucune convergence entre études et ne sollicite pas le LLM à nouveau.

La validation de la présence d'une citation **n'est pas une validation scientifique** de l'interprétation. Relire le PDF reste nécessaire. Voir le [guide d'exploitation](docs/exploitation.md#qualite-scientifique-provenance-et-notes-logseq). Les anciennes notes sont préservées.

## Plafonner le coût estimé des appels LLM

Optionnel dans la section `llm` de `config/settings.yaml`. Exemple fictif à adapter au modèle
exact indiqué par `LLM_MODEL` et aux tarifs maximaux en USD par million de tokens.

```yaml
llm:
  score_max_tokens: 640
  analysis_max_tokens: 4096
  budget:
    run_usd: 1
    month_usd: 10
    models:
      modele-exemple:
        context_tokens: 32768
        input_usd: 1
        output_usd: 3
```

Un seul des deux plafonds suffit. Zéro bloque toute réservation payante. Chaque commande
(`run`, y compris `--dry-run`, `resume` ou `reanalyze`) a son propre plafond d'exécution.
Le plafond mensuel est partagé dans le même dossier de données, tous modèles confondus,
selon le mois UTC de départ de chaque tentative. Un tarif absent, un registre inaccessible
ou un solde insuffisant arrêtent les appels avec un message et un code de sortie non nul.

Avant chaque tentative, BiblioWatch réserve une entrée à pleine capacité (`context_tokens`)
et le maximum de sortie de l'étape. Un appel court peut donc être refusé en fin de budget.
Une réponse avec consommation connue libère le surplus, même si le JSON est inutilisable.
Le raisonnement déjà inclus dans la sortie ne compte qu'une fois. Les refus HTTP 400 et 429
libèrent la réserve. Un délai dépassé, un arrêt brutal ou une consommation inconnue la
maintiennent. La vue globale affiche ces réserves et les coûts par modèle et exécution.

Le registre local `data/llm-budget.sqlite3` conserve les montants estimés à la date de l'appel,
sans texte ni clé API. Conservez-le lors des reprises. Retirer `llm.budget` désactive le suivi
et les plafonds sans effacer l'historique. Les appels hors suivi ne sont pas comptés.
L'estimation suppose des bornes correctes et un tarif au token. Si le service dépasse la
réserve, le coût observé est enregistré et le traitement s'arrête après cet appel.
Pour un plafond de facturation strict, utilisez aussi celui du fournisseur.

## Rattacher les PDF Zotero en attente sans nouvel appel LLM

Si Zotero Desktop était fermé pendant la veille, ouvrir Zotero puis lancer `bibliowatch sync-pdfs` pour rattacher les PDF déjà présents dans `data/pdf`. La commande est dédiée aux attachements Zotero **locaux** et ne déclenche ni OpenAlex ni Groq ; elle peut être répétée sans créer de doublons. Sous Windows PowerShell, avec l'environnement de recette :

```powershell
.\.venv_test\Scripts\python.exe -m bibliowatch.cli sync-pdfs
```

Détails : [synchronisation des PDF Zotero](docs/exploitation.md#synchroniser-les-pdf-zotero-en-attente-sans-relancer-la-veille).

## Optimisation des quotas Groq (scoring LLM)

Le modèle Groq GPT-OSS-120B dispose désormais d'un **profil de scoring réduit** (raisonnement `low`, JSON, plafond de 640 tokens), distinct des analyses et des synthèses. BiblioWatch espace ses appels, tient compte d'un budget indicatif de 8 000 tokens/minute pour ce modèle et journalise des **totaux de tokens** sans secrets. Il arrête la série de scores lorsqu'un quota bloque les appels, sans transformer les articles en exclusions scientifiques. Les paramètres `llm.score_max_tokens`, `llm.analysis_max_tokens`, `llm.tokens_per_minute` et `llm.min_interval_seconds` peuvent être adaptés au compte Groq : [guide d'exploitation et de quotas](docs/exploitation.md#quotas-groq-scoring-et-budget-de-tokens). `resume` reste réservé aux synthèses, pas au scoring.

## Reprendre une synthèse LLM en attente

En cas de quota Groq (HTTP 429) au moment de la synthèse, les analyses déjà terminées restent conservées en SQLite et la synthèse est mise en attente ; l'exécution est marquée `partial`. Après rétablissement du quota, exécuter **`bibliowatch resume`** depuis le projet (ou `python -m bibliowatch.cli resume` depuis le venv). Cette commande ne rappelle **ni OpenAlex, ni Zotero, ni les analyses d'articles** : elle ne refait que les synthèses manquantes. Elle tente également de reconstituer les synthèses absentes des anciennes exécutions `failed`/`partial` à partir des analyses et décisions déjà enregistrées. La liste est stockée dans `pending_digests` ; l'historique original conserve son statut `partial`. Les appels 429 réessayent au plus trois fois, en respectant `Retry-After` lorsque fourni. Une demande dépassant seule le quota ou des crédits épuisés déclenche une erreur immédiate. Les textes de fiche passés à la synthèse peuvent être tronqués pour limiter la taille de l'entrée ; consulter la synthèse et les fiches complètes pour toute vérification scientifique.

## Commandes
Depuis la racine : `bibliowatch run --dry-run` (appels LLM réels, écrit historique SQLite mais pas Zotero/Logseq), `bibliowatch run`, `bibliowatch dashboard`, `pytest -q`. Option `--root /chemin/projet` si lancé ailleurs. Dashboard sur http://127.0.0.1:8501. Configuration générale modifiable dans YAML ; les paramètres Zotero sont également éditables dans le dashboard. Les synthèses sont par thème et exécution, datées de la semaine ISO.

## Zotero et PDF (WebDAV / Koofr)

Les métadonnées sont importées via l'API distante. Pour les fichiers, choisir dans Configuration → Zotero — pièces jointes : `remote` (stockage Zotero), `local` (Zotero Desktop 10, notamment WebDAV), ou `none` (aucun transfert PDF). Le mode YAML prime sur `ZOTERO_ATTACHMENT_MODE` dans .env.

Pour le mode local, ouvrir Zotero Desktop, activer son API locale dans les paramètres avancés et configurer WebDAV dans Zotero. Vérifier l'accès à http://localhost:23119/api/users/0/items. Avec Pyzotero 1.17, demander une autorisation persistante :

```sh
.venv/bin/python -c "from pyzotero import Zotero; print(Zotero('0','user',local=True).authorize_local('BiblioWatch'))"
```

Sous Windows PowerShell, remplacer `.venv/bin/python` par `.\.venv\Scripts\python.exe`. Choisir l'autorisation permanente et copier la clé retournée dans `ZOTERO_LOCAL_API_KEY` dans .env (ne pas partager la sortie). Synchroniser les métadonnées avant l'import local. Zotero gère lui-même la synchronisation WebDAV. Si Zotero est fermé ou si le parent n'est pas encore synchronisé, les PDF restent dans data/pdf et sont retentés à la prochaine veille. Les PDF déjà présents sont ignorés.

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

La CI comporte également un job indépendant **Installation pip**, exécuté sur Windows et Ubuntu, qui installe la version utilisateur sans PDM ni extras de développement, vérifie les dépendances avec `pip check` et la CLI avec `python -m bibliowatch.cli --help`.


La CI GitHub Actions `.github/workflows/tests.yml` vérifie automatiquement les Pull Requests vers `main`, les commits fusionnés sur `main`, et les déclenchements manuels. Elle utilise Python **3.11** sur **Ubuntu** et **Windows**.

Chaque environnement vérifie `pdm.lock` avec `pdm lock --check`, installe les dépendances de développement avec `pdm sync -G dev`, puis exécute `pdm run test` et `pdm run coverage`. Ces tests sont simulés : **aucune clé LLM ou Zotero n'est nécessaire**.

Avant une fusion, vérifier que les deux jobs `Python 3.11 / ubuntu-latest` et `Python 3.11 / windows-latest` sont verts. Pour les rendre obligatoires : GitHub → Settings → Rules / Branch protection → règle sur `main` → `Require status checks to pass before merging`, sélectionner les deux jobs après leur première exécution. Le workflow de documentation est distinct : il construit le site MkDocs, sans lancer les tests Python.

## Recette fonctionnelle avant publication v1.0.0

La CI valide les tests, les installations et la documentation ; elle ne garantit pas les intégrations réelles LLM, Zotero/WebDAV et Logseq. La **[checklist de recette V1 et le procès-verbal GO/NO-GO](docs/recette-v1.md)** décrivent les scénarios réels et de reprise à valider avant de créer le tag Git `v1.0.0`. Ne pas considérer le numéro `1.0.0` dans `pyproject.toml` comme une release officielle déjà validée.

## Tests et couverture
Depuis la racine, avec PDM : `pdm sync -G dev`, puis `pdm run test` ou `pdm run coverage`.
Avec l'environnement virtuel et l'extra `dev` installés : `pytest` ou `pytest --cov=bibliowatch --cov-branch --cov-report=term-missing`.
Le rapport mesure les lignes et les branches de `bibliowatch` et indique celles qui ne sont pas couvertes. Les tests ne nécessitent ni réseau ni clés d'API.

## Planification
Linux : `crontab -e`, ajouter `0 7 * * 1 /bin/sh /chemin/bibliowatch-v1/scripts/run.sh`. Windows : taskschd.msc, déclencheur hebdomadaire lundi 07h, programme powershell.exe, arguments `-NoProfile -File "C:\chemin\bibliowatch-v1\scripts\run.ps1"`. Autoriser le script selon la politique locale. Configurer exécution dès que possible après un démarrage manqué et éviter les chevauchements. Les logs sont dans data/scheduler.log. Le dashboard et Zotero Desktop peuvent être fermés. La machine doit être allumée, le réseau disponible et Ollama démarré si utilisé.

## Architecture
core.py : modèles, déduplication, SQLite et notes; sources.py : adaptateurs bibliographiques; services.py : LLM, Zotero, PDF; pipeline.py : orchestration; cli.py : interface; dashboard.py : supervision. Tests unitaires et pipeline avec services simulés. Aucun secret nécessaire pour les tests.

## Limites et sécurité
Recette réelle Zotero Desktop / WebDAV effectuée sous Windows, y compris reprise et lecture Android ; la validation globale V1 reste en cours. Les sources sont limitées à une page par requête; fenêtre glissante configurable, pas de rattrapage illimité. Pas de PubMed direct, arXiv, Unpaywall ou Consensus. Les PDF proviennent uniquement des liens OA fournis par les sources; téléchargement peut échouer. Les textes longs sont tronqués, OCR absent. Zotero utilise journalArticle pour tous les types; vérifier métadonnées et upload réel. Déduplication DOI/titre heuristique, pas de fusion complète des versions. Les analyses sont mises en cache mais les scores sont recalculés; une relance n'est pas une reprise transactionnelle. Les notes existantes ne sont jamais écrasées. Pas de synthèse globale tous thèmes ni de comparaison historique. Plafond d'appels LLM, pas de plafond monétaire ni comptabilité tokens ; les erreurs 429 sont réessayées au plus trois fois avec attente bornée et les synthèses en attente sont reprises avec `bibliowatch resume` ; cette commande ne relance pas les analyses. Les retries internes du fournisseur peuvent augmenter le nombre de requêtes. Les documents sont transmis au fournisseur LLM configuré; vérifier les droits et la confidentialité. Les instructions de protection contre l'injection ne constituent pas une garantie. Vérifier les citations et résultats avant usage scientifique. Ne pas exposer le dashboard sur Internet. Sauvegarder data et Logseq. Le fichier pdm.lock est fourni ; les tests automatisés sont hors réseau.

## Recette Ollama locale

Voir [le protocole de test des fiches scientifiques](RECETTE-OLLAMA.md).
