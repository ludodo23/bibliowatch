# Installation — Utilisateur (pip)

Cette page concerne **l'utilisation** de BiblioWatch. [Développeurs : installation avec PDM, tests et contribution](installation-developpeur.md).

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

## Docker — futur mode d'installation utilisateur

Une installation Docker / Docker Compose est **prévue, mais pas encore disponible dans la V1** (voir le [ticket #37](https://github.com/ludodo23/bibliowatch/issues/37)). Aucune commande Docker n'est actuellement fournie comme procédure opérationnelle.

Elle devra notamment préserver les volumes de données SQLite, PDF et pages Logseq, protéger les secrets de `.env` et tenir compte du fait que **l'API locale Zotero Desktop** (mode PDF `local`) n'est pas automatiquement accessible depuis un conteneur.

## Vous développez BiblioWatch ?

Le workflow développeur (PDM, `pdm.lock`, tests et couverture, contributions et option pip éditable) dispose désormais d'une **[page indépendante](installation-developpeur.md)**. Pour un utilisateur final, `pip install .` reste suffisant.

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

## Indisponibilité des sources

Pour une recherche OpenAlex ou Europe PMC qui échoue avec le code HTTP
502, 503 ou 504, BiblioWatch réessaie une seule fois après deux secondes.
Si le serveur fournit `Retry-After` en secondes, la veille attend la durée
indiquée jusqu’à dix secondes. Au-delà, ou si le délai est illisible ou
donné sous forme de date, la veille passe à la suite et consigne l’échec.
Cette règle concerne uniquement les requêtes de recherche bibliographique.

## Profils de veille

Ajouter `profile: cfd-piml` dans un thème de `config/settings.yaml` puis
exécuter `bibliowatch check-config`. Le profil livré dans
`profiles/cfd-piml/profile.yaml` définit le périmètre, le vocabulaire,
les cas de référence et les critères de synthèse. Copier son dossier et
adapter son nom et sa version pour créer une autre discipline.
Les listes du thème remplacent les valeurs par défaut de recherche et de
filtrage. Le contexte complet est transmis pour le score, l’analyse et la
synthèse du thème. Les thèmes sans profil restent inchangés.
