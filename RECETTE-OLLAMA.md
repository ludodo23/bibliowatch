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

## Campagnes YAML

Placer les deux fichiers privés dans `data/bw003`. Exécuter
`python -m bibliowatch.campaign config/bw003.yaml` pour contrôler les
empreintes et le budget hors ligne. Ajouter `--execute` pour autoriser les
15 générations sur Ollama. Plafond de 36 générations par campagne.
Le dossier `output/campaign` conserve le protocole par empreinte, le commit
si disponible et les rapports par document. L’alias remplace le nom du
modèle dans les rapports. Les tokens manquants sont comptés séparément.
La variabilité est l’écart type du nombre de faits retenus par essai réussi.
Comparer les mêmes empreintes avant publication et annoter manuellement
les erreurs de cible, de chiffres et de sens sur les pages de référence.

Pour calibrer la revue, deux lecteurs annotent indépendamment les mêmes
premières fiches et résolvent leurs désaccords avant de figer les critères.
Dans `review.json`, renseigner par fiche le nombre de faits exacts
(`correct`), directement justifiés par la citation (`supported`), de limites
bien attribuées (`attributed`), de faits attendus (`expected`) et de faits
attendus retrouvés (`covered`). Compter chaque fait attendu une seule fois.
Lancer `python -m bibliowatch.campaign chemin/vers/review.json --review`
pour calculer les rapports cumulés sur les fiches produites. Une catégorie
sans observation reste nulle. Lire ces rapports avec le taux de succès,
qui inclut les échecs de génération.
