# Recette V1.0 — validation avant gel

**Statut : à exécuter.** Cette page est une procédure, pas une attestation de réussite. La CI teste Python, l'installation pip et MkDocs, mais ne valide pas les API externes et les données de l'utilisateur.

> Ne pas créer de tag v1.0.0 ni de GitHub Release avant une décision GO du propriétaire, sans anomalie P0 ouverte.

## 1. Préparer un environnement de recette isolé

- [ ] Utiliser un clone de recette distinct, une bibliothèque Zotero de test et un graphe Logseq de test.
- [ ] Sauvegarder .env, config/settings.yaml, data/ (base SQLite et PDF) et les pages Logseq ; vérifier qu'une copie peut être restaurée.
- [ ] Copier .env.example en .env ; renseigner les identifiants sans les divulguer dans un ticket, un log ou une capture.
- [ ] Limiter les coûts : un thème pertinent, une ou deux requêtes, peu de résultats, quota LLM contrôlé.
- [ ] Pour Zotero local : ouvrir Zotero Desktop, vérifier l'autorisation API locale et la configuration WebDAV/Koofr. Pour remote : vérifier les droits d'upload.

## 2. Contrôles automatisés sur le SHA candidat de main

- [ ] [Tests Python et couverture, Windows/Ubuntu](https://github.com/ludodo23/bibliowatch/actions/workflows/tests.yml) : succès.
- [ ] Installation utilisateur sans PDM (pip), Windows/Ubuntu : succès.
- [ ] [Construction et publication MkDocs](https://github.com/ludodo23/bibliowatch/actions/workflows/docs.yml) : succès ; [site Pages](https://ludodo23.github.io/bibliowatch/) et diagrammes Mermaid visibles.
- [ ] Noter le SHA Git exact ; refaire la validation si le code sur main change après la recette.

## 3. Installation et configuration locale

Windows PowerShell :

~~~powershell
py -3.11 -m venv .venv
.\.venv\Scripts\python.exe -m pip install .
Copy-Item .env.example .env
.\.venv\Scripts\python.exe -m bibliowatch.cli check-config
~~~

Linux :

~~~bash
python3 -m venv .venv
.venv/bin/python -m pip install .
cp .env.example .env
.venv/bin/python -m bibliowatch.cli check-config
~~~

- [ ] Après configuration de .env et config/settings.yaml, la commande check-config affiche « Configuration valide » et retourne 0, sans réseau.
- [ ] Dans **une copie** du YAML, remplacer max_pdf_mb par une valeur invalide comme non_defini ; vérifier message mentionnant max_pdf_mb et code de sortie 2, avant tout appel réseau. Restaurer ensuite le YAML valide.
- [ ] Vérifier que la CLI propose run, resume, dashboard et check-config.

## 4. Recette réelle — veille et intégrations

Après préparation des comptes de **test**, sous Windows, exécuter :

~~~powershell
.\.venv\Scripts\python.exe -m bibliowatch.cli run --dry-run
.\.venv\Scripts\python.exe -m bibliowatch.cli run
.\.venv\Scripts\python.exe -m bibliowatch.cli dashboard
~~~

Sous Linux, remplacer l'interpréteur Windows par .venv/bin/python.

- [ ] **Sources :** OpenAlex (Europe PMC si activé) retourne des métadonnées et le journal SQLite conserve les événements. En cas de zéro article, adapter les requêtes.
- [ ] **Dry-run :** effectue réellement la recherche et le scoring LLM ; enregistre l'historique SQLite, mais ne crée ni import Zotero ni notes Logseq. Ce mode **consomme des appels LLM réels**.
- [ ] **Décisions :** scores 0–100 et justifications plausibles ; seuil et limite de sélection respectés. Examiner manuellement la qualité scientifique d'au moins une fiche.
- [ ] **Zotero :** collection créée/utilisée ; titres, DOI, auteurs et identifiants corrects ; pas de doublon après seconde exécution.
- [ ] **PDF :** un PDF librement accessible est conservé dans data/pdf. Vérifier l'attachement local/remote dans Zotero et, en mode local, la synchronisation WebDAV/Koofr ; tester un article sans PDF et son repli sur le résumé.
- [ ] **Analyse LLM :** fiche article en SQLite avec résultats, limites et niveau de preuve ; pas de références/pages inventées.
- [ ] **Logseq :** fichiers Markdown « BW Article … » et synthèse par thème créés dans le dossier du graphe ; liens Zotero utilisables ; fichiers existants non écrasés.
- [ ] **Synthèse :** digest reflétant uniquement les fiches traitées, avec leurs identifiants ; enregistrement dans digests.
- [ ] **Dashboard :** vues globale, articles, exécutions, synthèses et configuration Zotero, avec logo et favicon.
- [ ] **Statut :** success pour une exécution sans erreur ; si partial/failed, examiner le journal et ouvrir une issue si problème reproductible.

## 5. Recette d'échec et de reprise (copie jetable)

- [ ] **429 sur synthèse :** simuler un quota temporaire dans un environnement contrôlé *après* l'analyse d'au moins un article ; vérifier conservation de l'analyse, statut partial et enregistrement de pending_digests. Ne pas épuiser des crédits réels pour cette simulation.
- [ ] **Reprise ciblée :** après retour du quota, exécuter la commande suivante et vérifier la création du digest, sans nouvelle recherche, analyse d'article, pièce jointe ni import Zotero :

~~~powershell
.\.venv\Scripts\python.exe -m bibliowatch.cli resume
~~~

- [ ] **Ancien échec V1 :** sur une copie de base avec décisions done et analyses sans digest, vérifier la reconstruction du digest.
- [ ] **Idempotence :** relancer run sur les mêmes résultats, contrôler absence de doublons et absence d'écrasement des notes.
- [ ] **PDF local en attente :** fermer temporairement Zotero Desktop dans le clone de recette ; vérifier que le PDF est conservé et retenté à la prochaine exécution run. La commande resume ne concerne que les synthèses LLM.

**Limite de vérification :** BiblioWatch ne dispose pas d'un interrupteur pour injecter des 429 dans une vraie exécution. La CI simule ces erreurs ; si aucune recette manuelle contrôlée n'est possible, l'indiquer comme *non testé* et décider explicitement de la réserve avant publication.

## 6. Sauvegardes, sécurité et exploitation

- [ ] Aucun secret dans GitHub, les logs, les notes ou captures ; fichier .env non versionné.
- [ ] Sauvegarde/restauration vérifiée sur une copie de data/watch.db, data/pdf et des pages Logseq.
- [ ] Dashboard uniquement local ; pas d'interface exposée à Internet.
- [ ] Si la planification hebdomadaire est utilisée, vérifier scripts/run.ps1 ou scripts/run.sh, data/scheduler.log et l'absence de chevauchement.
- [ ] Licence CeCILL-C, version 1.0.0 dans pyproject.toml, documentation utilisateur et développeur cohérentes.
- [ ] Limites connues de V1 documentées : Docker à venir, fonctionnalités scientifiques avancées hors périmètre.

## 7. Procès-verbal de recette — à compléter

| Contrôle | Constat |
|---|---|
| Date et responsable | À renseigner |
| SHA candidat main | À renseigner |
| OS / version Python | À renseigner |
| Fournisseur LLM et modèle (sans clé) | À renseigner |
| Mode Zotero local / remote / none | À renseigner |
| CI Python Windows + Ubuntu | À confirmer sur SHA candidat |
| CI pip Windows + Ubuntu | À confirmer sur SHA candidat |
| MkDocs / GitHub Pages | À confirmer |
| Installation et check-config | Non testé |
| Dry-run et veille réelle | Non testé |
| Métadonnées Zotero et PDF / WebDAV | Non testé |
| Fiches et synthèses Logseq | Non testé |
| Dashboard | Non testé |
| 429 et reprise ciblée | Non testé |
| Sauvegarde, restauration, planification | Non testé |
| Issues bloquantes restantes | À renseigner |
| Décision finale | **NO-GO tant que la recette n'est pas validée** |

### Conditions GO / NO-GO

**GO** seulement après validation des points critiques, CI verte sur le SHA exact de main, documentation accessible, aucune anomalie P0 ouverte, sauvegarde testée et décision explicite du propriétaire. Une limitation acceptée doit être notée dans la release.

Après un GO : figer le code, rédiger les notes de version et le changelog, taguer exactement le commit validé en v1.0.0, puis publier la GitHub Release. **Ne pas créer tag ou release sans accord final du propriétaire.**

## Expérience facultative par rubrique

Depuis la racine, lancer `python -m bibliowatch.sections article.pdf --model qwen2.5:7b --execute`.
Modifier les critères dans `config/rubriques.yaml` avant la campagne.
Une génération unique et quatre générations spécialisées utilisent les mêmes
passages. La relance reprend uniquement les étapes manquantes sous
`output/sections`. Changer de modèle, d’entrée ou de grille crée un autre
dossier. Les traces restent privées.

Relire les deux variantes dans `results.json` et compléter `review.json`
avec `étayé`, `contredit`, `inconnu` ou `N/A` par critère. Justifier
chaque contradiction par une page. Contrôler séparément la cible de chaque
limite et les hypothèses présentées comme constats. Comparer les tentatives,
les tokens et le temps total. L’expérience ne publie aucune fiche.

Lancer `python -m bibliowatch.sections chemin/du/dossier --review` pour
comparer couverture, inconnues, contradictions, durée, tokens connus et
nombre de tentatives. Une contradiction demande une justification. Le
statut N/A exclut le critère du dénominateur, un inconnu reste compté.
