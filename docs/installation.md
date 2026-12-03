# Installer BiblioWatch sans PDM

**PDM n'est pas nécessaire pour installer ou utiliser BiblioWatch.** L'application est un paquet Python standard (`pyproject.toml`), installable avec `pip` depuis une copie complète du dépôt. Le projet n'est pas annoncé comme publié sur PyPI : les instructions `pip install bibliowatch` ne sont donc pas garanties.

## Prérequis

- Python **3.11 ou supérieur** et `pip`, sur Windows ou Linux.
- Git (ou une archive ZIP complète du dépôt, décompressée).
- Un fournisseur LLM compatible OpenAI (Groq, OpenAI ou Ollama local), Zotero et les identifiants nécessaires en mode réel.

**Important :** conserver les dossiers `config/`, `assets/`, `scripts/` et `data/` dans le dossier du projet. Les paramètres et l'historique sont recherchés relativement à la racine du projet. Exécuter les commandes depuis cette racine, ou utiliser `--root`.

## Windows — PowerShell (sans activation de l'environnement)

```powershell
git clone https://github.com/ludodo23/bibliowatch.git
cd bibliowatch
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install .
Copy-Item .env.example .env
```

Si `py -3.11` n'est pas disponible, utiliser `python -m venv .venv` avec un Python compatible.

Configurer les valeurs dans `.env` et dans `config/settings.yaml` **avant de lancer une veille réelle**. Aucune activation PowerShell ni modification de la politique d'exécution n'est requise.

```powershell
.\.venv\Scripts\python.exe -m bibliowatch.cli dashboard
# Appels LLM réels, mais aucun import Zotero/Logseq :
.\.venv\Scripts\python.exe -m bibliowatch.cli run --dry-run
# Après vérification des paramètres et des accès :
.\.venv\Scripts\python.exe -m bibliowatch.cli run
```

## Linux (sans activation)

```bash
git clone https://github.com/ludodo23/bibliowatch.git
cd bibliowatch
python3 -m venv .venv
.venv/bin/python -m pip install --upgrade pip
.venv/bin/python -m pip install .
cp .env.example .env
```

Si la création de l'environnement échoue, installer le paquet `python3-venv` via le gestionnaire de paquets de la distribution. Configurer `.env` et `config/settings.yaml`.

```bash
.venv/bin/python -m bibliowatch.cli dashboard
# Appels LLM réels, aucun import Zotero/Logseq :
.venv/bin/python -m bibliowatch.cli run --dry-run
# Après validation de la configuration :
.venv/bin/python -m bibliowatch.cli run
```

Le dashboard Streamlit est local : http://127.0.0.1:8501.

## Utilisation, mises à jour et planification

Après installation, le point d'entrée `bibliowatch` est également créé dans l'environnement virtuel (`.venv/Scripts/bibliowatch.exe` sur Windows ; `.venv/bin/bibliowatch` sur Linux). Les commandes `python -m bibliowatch.cli` ci-dessus évitent de dépendre de l'activation du terminal.

Pour mettre à jour le code, récupérer la nouvelle version du dépôt, puis relancer `.venv/.../python -m pip install --upgrade .` avec l'interpréteur propre à l'OS. **Sauvegarder** `.env`, `config/settings.yaml`, `data/` et les pages Logseq ; ne pas effacer l'environnement `.venv` avant d'avoir sauvegardé ce qui doit l'être.

Les tâches planifiées utilisent déjà `scripts/run.ps1` et `scripts/run.sh`. Elles appellent le Python de `.venv` et ne nécessitent donc pas PDM. Si l'import PDF utilise Zotero Desktop local et WebDAV, Zotero Desktop doit être ouvert au moment de l'upload. Voir [exploitation](exploitation.md).

## Développement (facultatif)

Les contributeurs peuvent choisir **l'une** de ces méthodes :

```bash
# Développement avec PDM :
pdm sync -G dev
pdm run test
pdm run coverage
```

Ou sans PDM :

```bash
# Dans un venv actif, depuis la racine :
python -m pip install -e ".[dev]"
python -m pytest
```

Les dépendances du groupe `dev` sont réservées aux tests ; l'utilisateur final n'a besoin que de `pip install .`. Le `pdm.lock` est destiné au workflow de développement et à la CI PDM ; `pip` résout les versions selon `pyproject.toml`, sans reproduire exactement les versions du verrou PDM. Une seconde CI vérifie spécialement l'installation standard avec `pip`.

## Configuration et précautions

- Copier `.env.example` dans `.env` et renseigner les clés nécessaires ; ne jamais versionner `.env`.
- Adapter `config/settings.yaml` (sources, thèmes, seuils, dossier Logseq).
- En mode `local` Zotero, autoriser son API Desktop puis saisir `ZOTERO_LOCAL_API_KEY`; aucun PDM n'est requis pour l'autorisation :
  
  ```bash
  .venv/bin/python -c "from pyzotero import Zotero; print(Zotero('0','user',local=True).authorize_local('BiblioWatch'))"
  ```
  
  Sur Windows, remplacer `.venv/bin/python` par `.\.venv\Scripts\python.exe`. Ne pas partager la clé affichée.
- `--dry-run` appelle le **LLM réel** et écrit dans SQLite : ce n'est pas un mode hors réseau.
- Consulter les [flux LLM/Zotero/Logseq](sequence.md) avant de configurer une veille automatique.
