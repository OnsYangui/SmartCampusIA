# Plan d'évaluation RAG : embeddings multilingues et architectures (lecture seule, rien d'implémenté)

## État vérifié de l'existant
- Chaîne : bge-m3 (HNSW, cosinus) + mots-clés `simple` replié (`sc_fold`), fusion RRF (`RRF_K=60`), **`KEYWORD_WEIGHT = 0.0`** : en pratique recherche vectorielle seule depuis le benchmark à 138 questions (72/86 rang 1 contre 56/86 avec poids 1) ; 8 candidats, 5 passages, 6 000 caractères, seuil de similarité 0,30 ; chunks de 1 200 caractères avec 150 de recouvrement, titre de section ajouté ; pas de reranker ; la question de suivi est recherchée sans historique.
- Jeu existant `scripts/rag_eval/questions.json` : 157 questions (FR 49, EN 33, Arabizi 31, Derja 25, AR 19), 6 documents, champs `split`, `expect`, `facts`, harnais `evaluate.py` et `experiments.py`. `docs/assistant-rag.md` cite encore 42 questions et 4 documents : à mettre à jour.
- Écarts à corriger avant de comparer : (1) les mesures du doc datent d'avant le passage à 138-157 questions ; (2) les embeddings GPU ne sont pas strictement déterministes (±1 question) : répéter 3 fois ; (3) le seuil 0,30 a été réglé sur bge-m3 et ne se transfère pas à un autre modèle.

## Principe
Même corpus, mêmes questions, `dev` pour régler, `held-out` une seule fois, critères figés et hachés avant lecture, intervalles bootstrap sur les questions, étiquettes humaines séparées (jamais fabriquées). Pas de nouvelle génération tant que la recherche n'est pas évaluée : les phases 1 et 2 ne coûtent aucun appel LLM.

## Phase 1 : embeddings (recherche seule)
Candidats (à vérifier disponibles dans Ollama avant tout téléchargement, qui nécessitera accord explicite) : `bge-m3` (référence), un second multilingue de taille comparable (par exemple e5 multilingue ou Qwen3-Embedding), éventuellement un modèle arabe. Pour chacun : recall@1/3/5/8, MRR, nDCG@5 par langue (Derja, Arabizi, AR prioritaires), temps d'indexation, taille des vecteurs et du HNSW, latence de requête, VRAM. Seuil de similarité recalibré **par modèle** (courbe précision/rappel d'abstention sur dev).
Variantes de requête : question brute ; arabizi normalisé (3→ع, 7→ح, 9→ق…) ; traduction pivot française par le LLM (coût de latence à mesurer).

## Phase 2 : architecture de recherche (sans LLM)
A. vecteur seul (actuel) ; B. hybride avec `KEYWORD_WEIGHT` ∈ {0,25 ; 0,5} et filtre de mots fréquents ; C. A + reranker (cross-encoder multilingue, mesurer le coût torch ou ONNX) ; D. taille de fragment 600/1 200/1 800 et recouvrement ; E. réécriture de la question de suivi avec l'historique ; F. contexte parent (fragment + voisins). Retenir une variante seulement si l'IC apparié du gain de recall@5 ou MRR a une borne basse > 0.

## Phase 3 : suffisance du contexte et abstention
Sur les questions sans réponse et les questions à réponse partielle : (i) seuil de similarité seul (actuel), (ii) seuil + test de couverture lexicale déterministe, (iii) auto-vérification LLM « les extraits suffisent-ils ? » (un appel de plus). Mesurer faux refus, fausses réponses, précision des citations et l'incohérence `grounded`/texte relevée dans l'audit Jais (contrôle déterministe à prévoir quel que soit le LLM).

## Phase 4 : bout en bout (une fois la recherche retenue)
Les 2 ou 3 meilleurs pipelines × LLM retenu (Jais provisoire, Qwen en repli) sur held-out, 3 répétitions, jugement allégé identique à l'amendement 2. Métriques : exactitude par langue, citations (précision et rappel), abstention, injection (ajouter 6 à 10 questions d'injection), latence, VRAM (le LLM et bge-m3 partagent 6 Go).

## Risques et limites connues
Corpus de 6 documents, questions écrites par l'assistant, aucune validation humaine tunisienne ; un seul modèle de génération tient à la fois en VRAM ; Jais non testé en sortie JSON de production.

## Ordre proposé (si validé)
1. Mettre à jour la doc et rejouer la ligne de base (3 répétitions, aucun changement de code). 2. Phase 1 puis 2 sur dev, critères figés. 3. Phases 3 et 4. Chaque étape = un commit SA-xx demandé par le responsable.
