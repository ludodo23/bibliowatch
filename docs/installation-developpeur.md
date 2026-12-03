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
