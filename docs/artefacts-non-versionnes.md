# Artefacts non versionnés

Plusieurs documents citent des fichiers absents du dépôt : données brutes ou générées, captures
d'écran, ou adresses nominatives du personnel. Ils restent sur le poste qui les a produits ; un
clone neuf ne les contient pas. Les demander à l'équipe, ne pas les ajouter à Git sans accord.

| Chemin | Contenu | Conséquence sur un clone neuf |
| --- | --- | --- |
| `apps/backend/bench/resultats-2026-12-06/` | résultats bruts, rapports, graphiques et feuilles de relecture du banc LLM | chiffres des rapports non vérifiables |
| `apps/backend/scripts/rag_eval/resultats-*/` | résultats et rapports (embeddings, architecture, phase 3, bout en bout) | idem ; `validation_report` et `validation_final` ne peuvent pas préparer de feuille |
| `apps/backend/scripts/rag_eval/validation-qwen/`, `validation-final/` | feuilles de relecture humaine | rien à noter ; l'empreinte de `validation-qwen/relecture.csv` ne peut pas être vérifiée |
| `apps/backend/scripts/rag_eval/source_truth.py`, `source_truth.json` | contrôle des réponses contre les pages collectées | contrôle non exécutable |
| `apps/backend/scripts/rag_eval/manual_conversation.json` | conversation d'essai manuel | jeu de non-régression indisponible |
| `docs/preuves-*/` | captures d'écran et notes associées | `npm run test:journeys` recrée ses propres captures |
| `docs/qualite-rag.md`, `docs/qualite-reponses.md` | rapports de qualité citant des réponses | non consultables |
| `docs/import-pages-revue.csv` | feuille de revue des pages à importer | à régénérer avec `python -m app.import_web_pages plan` (corpus local requis) |
| `docs/fusion-frontend-proposition.patch` | proposition de fusion frontend | voir `docs/comparaison-fusion-frontend.md` |
| `apps/backend/bench/llm_benchmark.py`, `questions.json`, `contexte_gi_2026.md`, `conclusion-benchmark-llm.md`, `resultats-2026-12-05/` | premier banc LLM | arrivent avec la PR #9 |

Deux documents à empreinte gelée citent ces fichiers et ne sont pas modifiés :
`docs/validation-humaine.md` et `apps/backend/bench/selection-criteria.md`.
