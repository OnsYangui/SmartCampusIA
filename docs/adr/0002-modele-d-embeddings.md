# ADR 0002 : modèle d'embeddings, `bge-m3` conservé

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](../artefacts-non-versionnes.md).

- Statut : **approuvé comme modèle d'embeddings définitif par le responsable le 2026-12-07** (mesures du 2026-12-06). Aucun changement de production.
- Preuves : `apps/backend/scripts/rag_eval/resultats-embeddings-2026-12-06/` (`EMBEDDINGS.md`, graphiques, JSON bruts, seuils, critères hachés `embedding-criteria.md` + amendement 1), protocole `docs/rag-evaluation-plan.md`.

## Contexte
Recherche seule (aucun LLM de génération), pipeline de production dans la base de test annulée, 3 répétitions, un modèle à la fois, Ollama local (RTX 3050 6 Go) : `bge-m3` (MIT, 567M, F16), `qwen3-embedding:0.6b` (Q8_0, Apache-2.0 selon la fiche Hugging Face), `snowflake-arctic-embed2:568m` (F16, Apache-2.0 selon la fiche Hugging Face). Les trois sont en 1024 dimensions : aucune migration. Tags, tailles (1,2 Go / 639 Mo / 1,2 Go), dimension et 100 % des couches sur GPU vérifiés par `ollama show`, `/api/ps` et le journal. Les licences de Qwen et d'Arctic ne sont pas affichées par Ollama : elles reposent sur les fiches officielles. Préfixes propres à chaque modèle appliqués (instruction de tâche pour Qwen, `query: ` pour Arctic). Seuils calibrés sur dev uniquement ; held-out, follow-up et défi code-switching lus une fois avec seuil figé.

## Résultats held-out (86 questions avec réponse, 10 sans ; moyenne des 3 répétitions, IC 95 %)
| | bge-m3 | arctic-embed2 | qwen3-embedding-0.6b |
| --- | --- | --- | --- |
| MRR | **0,894** (0,842-0,943) | 0,841 (0,778-0,897) | 0,841 (0,777-0,903) |
| Hit@5 / Recall@5 | **0,977 / 0,953** | 0,965 / 0,948 | 0,930 / 0,901 |
| Hit@1 | **0,837** | 0,744 | 0,767 |
| nDCG@5 | 0,773 | **0,768** | 0,700 |
| Derja, Hit@5 / MRR | **0,94 / 0,78** | 0,88 / 0,66 | 0,75 / 0,56 |
| Arabizi, Hit@5 / MRR | 1,00 / 0,93 | 1,00 / 0,82 | 0,94 / 0,95 |
| Écart apparié de MRR contre bge-m3 | : | -0,054 (-0,098, -0,012) | -0,053 (-0,101, -0,008) |
| Rétention / rejet au seuil de dev | 92 % / 10 % | 85 % / 30 % | 97 % / 0 % |
| VRAM Ollama | 897 Mio | 897 Mio | **1 676 Mio** |
| Latence de requête p50 / p95 | 23 / 50 ms | 22 / 50 ms | 23 / 64 ms |
| Indexation (30 fragments) | 1,5 s | 1,4 s | 1,6 s |

Défi code-switching (24 questions, 4 types de mélange) : les trois à Hit@5 = 1,00 et MRR 0,94-0,95, écarts appariés nuls. Follow-up (17) : bge-m3 et Arctic 0,94 de Hit@5, Qwen 0,88, intervalles très larges. Classements identiques sur les 3 répétitions pour les trois modèles.

## Décision
**Garder `bge-m3`.** Aucun candidat ne remplit les critères figés de remplacement : la condition 1 échoue (ΔMRR négatif, borne haute < 0 pour les deux), Arctic échoue aussi la condition 3 (rétention 85 % < 90 %), Qwen la condition 3 (rejet 0 % < 10 %) et la condition 4 (VRAM 1,87 fois celle de bge-m3 contre 1,25 permis). Derja est la langue la plus fragile pour les trois, et celle où Qwen et Arctic perdent le plus (-0,12 à -0,22 de MRR).

## Limites (à lire avant d'utiliser ces chiffres)
- **Corpus de 30 fragments courants** (6 PDF) : la recherche est facile (Hit@10 ≈ 0,98-1,00), les écarts sont petits et ne se généraliseront pas forcément à un catalogue réel.
- Questions écrites par l'assistant, non validées par des locuteurs tunisiens ; Derja 16 et Arabizi 18 questions en held-out, code-switching 20 questions avec réponse en défi, 6 sans réponse en dev : intervalles larges, seuils fragiles.
- **Le seuil de similarité n'abstient presque pas** : le meilleur rejet est 30-50 % des questions sans réponse (Arctic) au prix de 10-29 % de questions perdues. L'abstention doit venir d'ailleurs (contrôle de couverture, vérification de suffisance, LLM) : phase 3 du plan.
- Les mesures de VRAM nvidia-smi sont bruitées (autres processus GPU) : la colonne retenue est la résidence mesurée par Ollama. Le dev a été exécuté 4 fois pendant la mise au point de cette instrumentation (aucune métrique de qualité modifiée) ; held-out, follow-up et défi, une seule fois chacun.
- Pas d'évaluation de la recherche par mots-clés ni du reranking (phase 2 du plan) ; pas de test avec le LLM ; les modèles n'ont pas été comparés sur un corpus plus grand.

## Suite
Phase 2 du plan (architectures de recherche) et phase 3 (abstention, suffisance du contexte) avec `bge-m3`, puis, si le corpus grossit nettement, rejouer ce benchmark (script et critères conservés). Hors décision : le retrait de Qwen3-Embedding libère 639 Mo, et les trois modèles restent installés dans l'Ollama du benchmark.
