# Plan : architecture RAG et abstention (2026-12-06)

Critères verrouillés : `apps/backend/scripts/rag_eval/architecture-criteria.md` (haché). Jeu neuf verrouillé : `questions_locked.json`. Embeddings : bge-m3 (ADR 0002).

## 1. Audit de l'existant (aucune expérience refaite)
| Élément | État | Validité pour la décision finale |
| --- | --- | --- |
| Recherche hybride + RRF (`retrieval.py`) | `KEYWORD_WEIGHT=0` depuis un benchmark à 138 questions : rang 1 sur 72/86 en vecteur seul contre 56/86 à poids 1, dans toutes les langues | Valide comme indice ; le held-out a servi à décider, donc non final |
| Variantes déjà mesurées (`experiments.py`) | poids 0, 0,1, 0,25, 0,5, 1,5 ; lexique ; vecteur + lexique ; réécriture LLM ; filtre d'institution ; rerank par titre | Idem : à ne pas refaire, sauf pour la table d'ablation sur le jeu neuf |
| Historique (`answering.py`) | mélange 0,3 du vecteur de la question précédente (MRR 0,85 contre 0,60 pour le préfixe) sur 17 suivis | Réglé sur les suivis : jeu à considérer comme dev |
| Abstention | seuil de similarité 0,30 + `grounded` du LLM | Seuil bge-m3 mesuré : rejet 10 % à 92 % de rétention (held-out) : quasi inopérant (ADR 0002) |
| Reranker | aucun ; Ollama n'en sert pas | à décider (3b local sans téléchargement, 3c avec accord) |
| Corpus | 6 PDF, 30 fragments courants | trop petit : recherche presque saturée |

## 2. Expériences (ordre, coût, dépendances)
| Étape | Contenu | Données | LLM ? | Téléchargement ? |
| --- | --- | --- | --- | --- |
| E1 | A1 contre A2 (grille de poids), retrouver l'effet sur dev et suivis | dev + followup | non | non |
| E2 | A3a (titre), A3b (rerank par Qwen3.5:4b) ; 3c seulement après accord | dev + followup | 3b oui | 3c oui (reranker multilingue, à confirmer) |
| E3 | A4 : historique (aucun / mélange 0,3 / préfixe / condensation LLM) | followup | condensation oui | non |
| E4 | A5 : routage déterministe, ablation par règle | dev + followup | non | non |
| E5 | A6a règle déterministe, A6b suffisance par LLM ; seuils et règles calibrés sur dev | dev (6 sans réponse : fragile) | 6b oui | non |
| E6 | Architecture finale contre A1 sur le jeu verrouillé, une lecture, avec ablations | locked | selon le cas | non |
| E7 | Bout en bout (citations, `grounded`, injection) Qwen3.5:4b puis Jais | locked + corpus élargi | oui | non |

Chaque étape écrit ses résultats (JSON bruts, tableau, graphiques, IC) dans `bench/results/architecture/` puis une copie datée dans `scripts/rag_eval/`. Reprise par point de contrôle ; un modèle à la fois en VRAM ; garde de mémoire du banc ; un seul passage sur le verrouillé.

## 3. Corpus élargi (planifié, rien créé)
Objectif : ≥ 500 fragments, 10 fois l'existant, pour que la recherche ne soit plus saturée.
- **Documents réels** : pages publiques de iit.tn et isb.tn (programmes, admissions, règlements, calendriers, vie étudiante) relevées avec date et URL, puis imprimées en PDF comme les sources actuelles ; aucune information officielle écrite par nous. La collecte demande l'accord du responsable (accès web) et le respect des conditions d'utilisation de ces sites.
- **Distracteurs fictifs** : documents explicitement marqués « FICTIF, test » d'une institution inventée (« Institut Test ») qui réutilisent des intitulés de sections proches de ceux de l'IIT/ISB (conditions d'admission, frais, calendrier) pour tester la confusion entre établissements ; anciennes versions archivées ; traductions partielles ; documents bruités (pages longues, tableaux). Jamais présentés comme des informations de l'IIT ou de l'ISB.
- **Questions** : nouveau jeu verrouillé écrit après la construction du corpus et avant toute mesure, avec questions sans réponse proches des distracteurs ; relecture par des locuteurs tunisiens souhaitée pour Derja, arabizi et code-switching.
- Les étapes E1 à E5 sont refaites sur ce corpus avant toute décision de production si les résultats sur 30 fragments sont saturés.

## 4. Références techniques à consulter pendant l'implémentation
Documentation pgvector (HNSW, `ef_search`, filtrage itératif), documentation PostgreSQL sur la recherche plein texte, documentation Ollama (`/api/embed`), et les articles originaux de RRF, de la recherche corrective (CRAG) et d'Arctic-Embed 2.0 déjà consultés. Aucune de ces sources n'a été rouverte pour ce plan : à citer précisément dans l'ADR final.

## 5. Approbations demandées avant d'exécuter
1. Appels à `qwen3.5:4b` (déjà installé) pour le rerank, la condensation et la suffisance (inférence locale, pas de téléchargement).
2. Éventuel cross-encoder multilingue (3c) : à lister avec licence et taille avant tout téléchargement.
3. Collecte des pages publiques pour le corpus élargi.

## Résultat (2026-12-07)
Évaluation d’architecture terminée : aucun composant adopté, voir `docs/adr/0003-architecture-de-recherche.md`.
