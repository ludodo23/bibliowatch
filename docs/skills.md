# Charger un skill scientifique

Un skill décrit une méthode scientifique dans un dossier. Le chargeur Python
lit les instructions et les fichiers déclarés lors de chaque appel. Il peut
être utilisé sans Cline, compte LLM, réseau ou base SQLite.

## Exemple minimal

Créer `skills/demo/SKILL.md` à la racine du projet avec ce contenu UTF-8.

```markdown
---
name: demo
version: "1.0.0"
inputs: [title, abstract]
outputs: [score]
schemas:
  decision: schemas/decision.json
resources:
  prompt: templates/prompt.txt
---
Évaluer la pertinence du titre et du résumé pour la question de recherche.
```

Dans `skills/demo/schemas/decision.json`, enregistrer le schéma de sortie.

```json
{
  "type": "object",
  "properties": {"score": {"type": "integer", "minimum": 0, "maximum": 100}},
  "required": ["score"],
  "additionalProperties": false
}
```

Dans `skills/demo/templates/prompt.txt`, écrire par exemple
« Indiquer un score entier compris entre 0 et 100. »

Depuis la racine du projet, exécuter ce code avec BiblioWatch installé.

```python
from bibliowatch.skills import SkillLoader

loader = SkillLoader("skills")
skill = loader.load("demo")
print(skill.name, skill.version)
print(skill.instructions, skill.resources["prompt"])
print(skill.schemas["decision"]["required"])
print(list(loader.load_all()))
```

## Sorties malformées

`LLM_RESPONSE_FORMAT` accepte `auto` (réglages existants), `text`,
`json_object` ou `json_schema` si le serveur déclare cette capacité et que
les contrats sont installés. Aucun sondage payant. Si le serveur refuse explicitement le format, le client mémorise ce refus et peut réessayer en texte dans la limite des appels. Une virgule finale peut
être retirée hors chaîne. Les faits récupérés portent une mention de
réponse partielle avec motifs. La veille peut réessayer une seule fois
une analyse de structure invalide dans le plafond configuré. Une absence
de preuve ne déclenche pas de nouvel appel. La réanalyse reste à un appel.

## Format et erreurs

- Le nom correspond au dossier. Utiliser des lettres minuscules ASCII et
  des chiffres, avec des tirets entre les mots. La version suit le format
  `X.Y.Z`. Incrémenter la version quand la méthode change.
- `inputs` et `outputs` sont des listes non vides de noms distincts. Chaque
  nom ou alias commence par une lettre ASCII et peut aussi contenir des
  chiffres, tirets et traits de soulignement. Les instructions après le
  second délimiteur sont obligatoires.
- `schemas` et `resources` sont facultatifs. Chaque alias désigne un fichier
  UTF-8 du même skill. Séparer les dossiers avec `/`, même sous Windows.
  Les chemins absolus, les remontées, les noms réservés Windows et les
  liens vers des fichiers extérieurs sont refusés.
- Les schémas sont des objets JSON Schema 2020-12. Garder les références
  dans le même document. Le chargeur vérifie la syntaxe du schéma.
  La validation des réponses LLM relève du ticket #5.
- Le texte des ressources reste brut, sans interpolation ni exécution.
  Relire les instructions avant de les confier à un modèle.
- `load_all()` parcourt les sous-dossiers directs non cachés dans l'ordre
  alphabétique. Une erreur lève `SkillError` et interrompt le chargement.
  Corriger le fichier signalé, puis relancer le chargement.

Le répertoire relatif est résolu lors de la création du chargeur. Ajouter
un dossier ou modifier une méthode ne demande aucune modification de Python.

## Méthodes fournies

Le paquet installe les dossiers `scientific-screening`,
`scientific-article-analysis` et `scientific-weekly-review` sous
`src/bibliowatch/resources/skills` dans les sources. La consigne assemble le
corps de SKILL.md et `templates/prompt.txt`. La variante BW-006 ajoute
`templates/bw006.txt`. Modifier le texte, incrémenter la version, reconstruire
le paquet si nécessaire et redémarrer le processus. Les fichiers restent
des données UTF-8. Les contrôles de provenance restent dans Python.
