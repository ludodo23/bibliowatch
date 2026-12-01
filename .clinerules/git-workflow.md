# Workflow Git obligatoire

- Chaque développement correspond à une issue GitHub et une branche dédiée.
- Nom : `<numero-ticket>-<nom-du-ticket>` ; slug descriptif en minuscules ASCII, séparé par des tirets, sans préfixe. Exemple : `1-skill-loader`.
- Avant de commencer, vérifier les dépendances du ticket et l'état du dépôt. Ne jamais écraser des modifications locales. Partir de `main` à jour ; réutiliser la branche du ticket si elle existe.
- Ne jamais développer ni committer directement sur `main`. Ne pas mélanger plusieurs tickets dans une branche.
- Implémenter les critères d'acceptation, ajouter les tests et exécuter les vérifications documentées du projet.
- Pousser la branche et ouvrir une PR vers `main`, avec résumé, résultats des tests et `Closes #N`.
- Ne pas fusionner sans validation du mainteneur. Supprimer la branche après fusion, puis repartir de `main` à jour pour le ticket suivant.
