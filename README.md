# BiblioWatch V1

Veille scientifique autonome, sans MCP ni abonnement scientifique obligatoire. Python 3.11+, Windows/Linux. Sources OpenAlex et Europe PMC. LLM compatible OpenAI (dont Ollama), Zotero Web API, Logseq sur fichiers Markdown, SQLite, dashboard Streamlit local.

## Installation
Ouvrir ce dossier dans VS Code. Linux : `python3 -m venv .venv && .venv/bin/pip install -e '.[dev]'` puis `source .venv/bin/activate`. Windows PowerShell : `python -m venv .venv` puis `.\.venv\Scripts\python.exe -m pip install -e '.[dev]'` et `.\.venv\Scripts\Activate.ps1` (ou utiliser directement le python du venv).
Copier `.env.example` vers `.env`, renseigner les clés. Zotero : https://www.zotero.org/settings/keys (lecture et écriture). OpenAlex : https://openalex.org/. LLM : clé API et modèle réellement disponible; abonnement ChatGPT distinct. Ollama : URL http://localhost:11434/v1, clé ollama, modèle installé. Ne jamais commiter .env.
Modifier config/settings.yaml : thèmes, requêtes, critères, seuil, nombre maximal d'articles, dossier pages Logseq (chemin absolu ou relatif au projet). Utiliser un graphe de test et une bibliothèque Zotero de test avant production.

## Commandes
Depuis la racine : `bibliowatch run --dry-run` (appels LLM réels, écrit historique SQLite mais pas Zotero/Logseq), `bibliowatch run`, `bibliowatch dashboard`, `pytest -q`. Option `--root /chemin/projet` si lancé ailleurs. Dashboard sur http://127.0.0.1:8501. Configuration modifiable dans YAML, dashboard en lecture seule. Les synthèses sont par thème et exécution, datées de la semaine ISO.

## Tests et couverture
Depuis la racine, avec PDM : `pdm sync -G dev`, puis `pdm run test` ou `pdm run coverage`.
Avec l'environnement virtuel et l'extra `dev` installés : `pytest` ou `pytest --cov=bibliowatch --cov-branch --cov-report=term-missing`.
Le rapport mesure les lignes et les branches de `bibliowatch` et indique celles qui ne sont pas couvertes. Les tests ne nécessitent ni réseau ni clés d'API.

## Planification
Linux : `crontab -e`, ajouter `0 7 * * 1 /bin/sh /chemin/bibliowatch-v1/scripts/run.sh`. Windows : taskschd.msc, déclencheur hebdomadaire lundi 07h, programme powershell.exe, arguments `-NoProfile -File "C:\chemin\bibliowatch-v1\scripts\run.ps1"`. Autoriser le script selon la politique locale. Configurer exécution dès que possible après un démarrage manqué et éviter les chevauchements. Les logs sont dans data/scheduler.log. Le dashboard et Zotero Desktop peuvent être fermés. La machine doit être allumée, le réseau disponible et Ollama démarré si utilisé.

## Architecture
core.py : modèles, déduplication, SQLite et notes; sources.py : adaptateurs bibliographiques; services.py : LLM, Zotero, PDF; pipeline.py : orchestration; cli.py : interface; dashboard.py : supervision. Tests unitaires et pipeline avec services simulés. Aucun secret nécessaire pour les tests.

## Limites et sécurité
Prototype V1 non testé contre les services réels. Les sources sont limitées à une page par requête; fenêtre glissante configurable (14 jours), pas de rattrapage illimité. Pas de PubMed direct, arXiv, Unpaywall ou Consensus. Les PDF proviennent uniquement des liens OA fournis par les sources; téléchargement peut échouer. Les textes longs sont tronqués, OCR absent. Zotero utilise journalArticle pour tous les types; vérifier métadonnées et upload réel. Déduplication DOI/titre heuristique, pas de fusion complète des versions. Les analyses sont mises en cache mais les scores sont recalculés; une relance n'est pas une reprise transactionnelle. Les notes existantes ne sont jamais écrasées. Pas de synthèse globale tous thèmes ni de comparaison historique. Plafond d'appels LLM, pas de plafond monétaire ni comptabilité tokens. Les retries internes du fournisseur peuvent augmenter le nombre de requêtes. Les documents sont transmis au fournisseur LLM configuré; vérifier les droits et la confidentialité. Les instructions de protection contre l'injection ne constituent pas une garantie. Vérifier les citations et résultats avant usage scientifique. Ne pas exposer le dashboard sur Internet. Sauvegarder data et Logseq. Dépendances non verrouillées, tests hors réseau seulement.
