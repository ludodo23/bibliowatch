# Installation — Développeur (PDM)

Cette page s'adresse aux personnes qui **modifient le code**, exécutent les tests ou préparent une Pull Request. Pour simplement utiliser BiblioWatch, voir l'[installation utilisateur avec pip](installation.md) : **PDM n'est pas nécessaire**.

## Prérequis

- Python **3.11 ou supérieur**, Git et [PDM](https://pdm-project.org/).
- Clone complet du dépôt ; commandes exécutées depuis sa racine.
- Pour les tests automatisés, **aucune clé** OpenAlex, LLM ou Zotero n'est requise.

## Préparer l'environnement

```bash
git clone https://github.com/ludodo23/bibliowatch.git
cd bibliowatch
pdm sync -G dev
```

Le fichier `pdm.lock` est versionné pour stabiliser les dépendances du **développement et de la CI**. Vérifier sa cohérence avant une Pull Request :

```bash
pdm lock --check
```

## Tests et couverture

```bash
pdm run test
pdm run coverage
```

La commande de couverture utilise pytest-cov et affiche la couverture des lignes et des branches. Les tests simulent les services extérieurs ; ils n'exigent pas de secrets. La [CI GitHub Actions](https://github.com/ludodo23/bibliowatch/actions/workflows/tests.yml) vérifie les tests et la couverture sous Windows et Ubuntu, ainsi que l'installation utilisateur indépendante avec pip.

Pour tester manuellement le logiciel depuis l'environnement PDM, après avoir créé `.env` et adapté `config/settings.yaml` :

```bash
pdm run bibliowatch dashboard
pdm run bibliowatch run --dry-run
pdm run bibliowatch resume
```

**Attention :** contrairement aux tests unitaires, `run --dry-run` appelle réellement le fournisseur LLM, interroge les sources et écrit dans SQLite. Il n'importe pas dans Zotero ni Logseq.

## Option développeur sans PDM

PDM est le workflow recommandé pour contribuer, mais un environnement standard fonctionne également :

```bash
python -m venv .venv
# Activer .venv ou utiliser directement son interpréteur Python.
python -m pip install -e ".[dev]"
python -m pytest
python -m pytest --cov=bibliowatch --cov-branch --cov-report=term-missing
```

Dans cet exemple, `python` désigne l'interpréteur de l'environnement activé ; sous Windows, vous pouvez appeler explicitement `.\.venv\Scripts\python.exe`, et sous Linux `.venv/bin/python`. L'installation `-e` permet de tester les modifications du code sans réinstaller le paquet.

## Contributions et documentation

Conserver le processus **une issue → une branche → une PR**. Avant la fusion, vérifier les jobs Python sur Windows/Linux, l'installation pip et la construction MkDocs. Pour travailler sur la documentation :

```bash
python -m pip install -r requirements-docs.txt
python -m mkdocs build --strict
python -m mkdocs serve
```

L'installation standard avec pip reste décrite dans la [partie Utilisateur](installation.md). Une installation conteneurisée Docker est [prévue, mais non implémentée](https://github.com/ludodo23/bibliowatch/issues/37).

## Extraction documentaire BW-007

La commande `extract` lit un PDF existant dans `data/pdf` sans recherche,
appel LLM ou écriture dans Zotero. Remplacer IDENTIFIANT par les 24 caractères
hexadécimaux du nom de fichier, sans extension.

```bash
bibliowatch extract --paper-id IDENTIFIANT --extraction-profile baseline
bibliowatch extract --paper-id IDENTIFIANT --extraction-profile bw007-v7 --full-index
```

Le profil par défaut est `baseline`. Les variantes `bw007`, puis `bw007-v2`
à `bw007-v7`, permettent de comparer différentes sélections de passages
sous le plafond `max_text_chars`. V4 à V7 proposent l’index complet avec
`--full-index`. V5 à V7 tracent la sélection et V7 regroupe les phrases
voisines. Les fichiers JSON horodatés de `output/extraction` conservent
les empreintes du PDF et du texte, les pages et les extraits. Les garder
localement car l’index peut contenir tout le texte de l’article.

## Diagnostic LLM

Chaque tentative du client compatible OpenAI écrit sous `data/llm` son
identifiant, le numéro d’appel, le modèle, les options, la durée, la fin
et les tokens disponibles. Une réponse tronquée est refusée. Les catégories
JSON, schéma et preuve décrivent la réponse avant récupération éventuelle.
Un usage nul peut indiquer des métriques non fournies.
Les entrées et sorties restent exclues sauf activation explicite de
`BIBLIOWATCH_CAPTURE_LLM=1`. Le masquage des secrets d’environnement et
des jetons courants ne garantit pas l’anonymisation des documents.
Garder ce dossier privé. À la prochaine écriture, les fichiers de capture
de plus de sept jours et les diagnostics de plus de trente jours sont purgés.
