# Tester les fiches scientifiques avec Ollama

Sous Windows, décompresser dans un dossier séparé. Installer Python 3.11+
avec le lanceur py et démarrer Ollama. Dans PowerShell, exécuter `ollama list`.
Les tickets #73 et #75 mentionnent Qwen2.5 7B. Le nom proposé est
`qwen2.5:7b`. Aucun modèle n’est téléchargé automatiquement.

Si ce modèle figure dans la liste, glisser un PDF textuel sur
`tester-ollama.cmd`. Le premier lancement installe requests et PyMuPDF dans
un environnement dédié via pip. Pour choisir un autre modèle, reprendre son
nom exact dans PowerShell depuis le dossier décompressé, par exemple

```powershell
.\tester-ollama.cmd "C:\Articles\RANS.pdf" --model qwen2.5:3b
```

Sous Linux, dans un environnement avec BiblioWatch installé, remplacer
`.\tester-ollama.cmd` par `python -m bibliowatch.benchmark`.

## Comparer la stabilité

Le profil `baseline` est toujours disponible. Les exemples avec `bw007-v7`
requièrent les profils de sélection BW-007 et la variante `bw006` requiert
la grille BW-006. Utiliser `python -m bibliowatch.benchmark --help` pour voir
les options de votre installation.

Après un premier essai, comparer les profils sur le même PDF et avec le même
titre. Chaque ligne demande douze générations séquentielles au maximum.
Le budget est un plafond de caractères, le PDF peut fournir moins de texte.

```powershell
.\tester-ollama.cmd "C:\Articles\RANS.pdf" --title "Titre de l'article" --budgets 3000 5000 7500 10000 --repeat 3
.\tester-ollama.cmd "C:\Articles\RANS.pdf" --title "Titre de l'article" --budgets 3000 5000 7500 10000 --repeat 3 --profile bw007-v7
```

Le test utilise les consignes, le validateur et le rendu de la réanalyse.
Il passe par l’API native locale d’Ollama sur 127.0.0.1:11434 pour demander
8192 tokens de contexte, 2048 tokens de sortie et une température de 0,2.
La configuration .env est ignorée. Utiliser uniquement des modèles locaux.
Vérifier la répartition CPU/GPU avec `ollama ps` pendant la génération.
Le premier essai peut inclure le chargement du modèle.

## Lire les résultats

Ouvrir `output/benchmark/<date UTC>/rapport.md` et les fiches liées.
`rapport.json` contient les empreintes, les compteurs par rubrique, les rejets,
les durées et les tokens disponibles, sans les extraits. Les fiches contiennent
les citations et restent à conserver localement. Aucun accès à Zotero ou SQLite.
Le code de sortie vaut 1 si un ou plusieurs essais échouent.

Un résultat `ok` signifie qu’au moins une affirmation a une référence valide.
Relire chaque fiche face au PDF. Pour chaque affirmation, relever si le passage
justifie le propos, les chiffres et le comparateur. Vérifier particulièrement
les limites des modèles concurrents attribuées au nouveau modèle, les résultats
LES extrapolés au RANS et les paramètres de maillage oubliés. Comparer les
omissions entre répétitions. Une rubrique vide peut être justifiée par les extraits.

## Combiner les branches expérimentales

Le paramètre `--analysis-prompt bw006` sélectionne la consigne BW-006.
Il fonctionne avec chaque profil BW-007. Pour isoler son effet, garder le
même PDF, modèle, titre, budget et profil entre deux essais.

```powershell
.\tester-ollama.cmd "C:\Articles\RANS.pdf" --profile bw007-v7 --analysis-prompt baseline
.\tester-ollama.cmd "C:\Articles\RANS.pdf" --profile bw007-v7 --analysis-prompt bw006
```

Comparer les empreintes `text_sha256` pour vérifier que les deux essais ont
bien utilisé les mêmes extraits. Dans la CLI principale, seule la commande
`reanalyze` accepte `--analysis-prompt`. La veille habituelle reste inchangée.
