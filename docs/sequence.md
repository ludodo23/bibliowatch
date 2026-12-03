# Déroulement d'une veille V1

Ce diagramme représente l'ordre d'exécution dans `pipeline.run()`. Les appels LLM sont identifiés par **LLM #1**, **LLM #2** et **LLM #3** ; leur nombre réel dépend du nombre de candidats et d'articles retenus.

```mermaid
sequenceDiagram
    autonumber
    actor Personne as Utilisateur / Planificateur
    participant CLI as CLI / YAML / .env
    participant DB as SQLite
    participant ZW as Zotero Web API
    participant ZL as Zotero Desktop (local)
    participant Source as OpenAlex / Europe PMC
    participant AI as LLM compatible OpenAI
    participant OA as Serveur PDF OA
    participant MD as Fichiers Markdown Logseq

    Personne->>CLI: bibliowatch run
    CLI->>CLI: Charger .env et config/settings.yaml
    CLI->>ZW: Initialiser Zotero, lire articles existants (mode réel)
    CLI->>DB: Créer run et historique
    opt Mode PDF local et pièces en attente
      loop Chaque PDF cache sans import réussi
        CLI->>ZL: Vérifier pièce jointe / importer PDF
        alt Zotero local indisponible
          CLI->>DB: Journaliser attente (sans supprimer PDF)
        else Import réussi ou PDF existant
          CLI->>DB: Marquer pdf_imports
        end
      end
    end
    loop Pour chaque thème activé
      loop Chaque requête et chaque source
        CLI->>Source: Chercher articles selon lookback_days
        Source-->>CLI: Métadonnées / résumés / liens PDF
      end
      CLI->>CLI: Dédupliquer candidats
      loop Chaque candidat avec titre
        CLI->>AI: LLM #1 : scorer la pertinence (titre / résumé)
        AI-->>CLI: Score et justification JSON
        CLI->>DB: Enregistrer décision (éligible / exclu / erreur)
      end
      CLI->>CLI: Retenir top max_selected au-dessus du seuil
      loop Chaque article retenu
        alt Exécution normale
          CLI->>ZW: Créer/trouver collection et article
          ZW-->>CLI: Clé Zotero
          CLI->>DB: Conserver clé Zotero
          opt URL PDF HTTPS disponible
            CLI->>OA: Télécharger PDF si absent du cache
            OA-->>CLI: PDF
            CLI->>CLI: Extraire texte via PyMuPDF ou repli résumé
            opt Mode local ou remote
              CLI->>ZL: Mode local : importer PDF
              Note over CLI,ZL: OU API Web Zotero en mode remote
            end
          end
          alt Analyse absente ou basis modifiée
            CLI->>AI: LLM #2 : fiche scientifique
            AI-->>CLI: Analyse structurée en texte
          else Analyse en cache valide
            CLI->>DB: Relire l'analyse déjà enregistrée
          end
          CLI->>DB: Persister analyse et décision done
          CLI->>MD: Écrire fiche article, sans écrasement
        else --dry-run
          Note over CLI,AI: Le scoring LLM #1 est réel ; aucun import Zotero, PDF, analyse ou Markdown
        end
      end
      opt Exécution normale
        alt Au moins une fiche analysée
          CLI->>AI: LLM #3 : synthèse transversale
          AI-->>CLI: Synthèse
        else Aucune fiche
          CLI->>CLI: Texte statique « aucun article analysé »
        end
        CLI->>MD: Écrire synthèse hebdomadaire
        CLI->>DB: Enregistrer digest
      end
      CLI->>DB: Journaliser bilan thème
    end
    CLI->>DB: Terminer run (success / partial / dry-run / failed)
```

!!! note "Précision sur Zotero"
    Le schéma montre le transfert en mode local. En mode `remote`, l'upload du PDF se fait auprès de l'API distante Zotero. En mode `none`, aucun upload PDF. Dans tous les modes réels, la création des métadonnées et collections reste sur l'API distante. Zotero Desktop ne synchronise avec Koofr/WebDAV que lorsque sa propre synchronisation s'exécute.

!!! warning "Synthèses LLM : défaut actuel à corriger"
    Le `LLM #3` intervient après le traitement de tous les articles du thème ; une erreur 429 provoque jusqu'à trois tentatives bornées. Si l'appel reste impossible, les fiches et une tâche de synthèse sont conservées dans `pending_digests`, et l'exécution devient `partial`. `bibliowatch resume` ne rappelle que les synthèses en attente, sans recherche, scoring, Zotero ou PDF ([ticket #33](https://github.com/ludodo23/bibliowatch/issues/33)).

## Combien d'appels LLM ?

Pour un thème, au maximum **un scoring par candidat dédoublonné**, **une analyse par article sélectionné non présent dans le cache (ou dont `basis` a changé)**, et **une synthèse si des analyses ont abouti**. Le plafond de `max_llm_calls_per_run` est global à l'exécution ; il est vérifié avant chaque appel LLM applicatif. Les réessais internes du client API sont désactivés ; BiblioWatch effectue au plus trois tentatives HTTP par appel logique. Les entrées des synthèses sont limitées par fiche (~12 000 caractères au total pour les analyses) : les citations et conclusions doivent être vérifiées sur les fiches complètes.

Le mode `--dry-run` n'est donc **pas** un mode « sans API » : il appelle réellement le fournisseur LLM pour noter les candidats, et écrit les décisions dans SQLite.
