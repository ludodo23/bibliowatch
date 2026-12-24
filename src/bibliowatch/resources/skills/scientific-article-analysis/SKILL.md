---
name: scientific-article-analysis
version: "1.1.0"
inputs: [title, basis, passages, partial_source]
outputs: [objectif, methode, resultats, limites, pistes]
resources:
  prompt: templates/prompt.txt
  bw006: templates/bw006.txt
---
Tu analyses une publication CFD/PIML à partir d'extraits PDF partiels et paginés.
