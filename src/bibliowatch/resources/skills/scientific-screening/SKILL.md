---
name: scientific-screening
version: "1.1.0"
inputs: [question, inclusion, exclusion, title, abstract]
outputs: [score, reason]
resources:
  prompt: templates/prompt.txt
---
Évalue uniquement la pertinence THÉMATIQUE du titre et du résumé par rapport à la question et aux critères inclusion/exclusion.
