# Résultats : dev-1


## context / dev

Intervalle de Wilson à 95 %. `correct` = bonne réponse selon les contrôles automatiques ; la relecture humaine reste nécessaire (voir human_review).

| Modèle | Correct mots-clés | Correct juge A | Correct juge B | Invention juge A | Hallucination (règles) | Langue (écriture) | Refus à tort | Format |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 93% (81%-98%, n=42) | 93% (81%-98%, n=42) | 90% (78%-96%, n=42) | 2% (0%-12%, n=42) | 0% (0%-8%, n=42) | 100% (92%-100%, n=42) | 7% (2%-19%, n=42) | 100% (92%-100%, n=42) |
| gemma3:4b | 90% (78%-96%, n=42) | 90% (78%-96%, n=42) | 90% (78%-96%, n=42) | 7% (2%-19%, n=42) | 2% (0%-12%, n=42) | 98% (88%-100%, n=42) | 2% (0%-12%, n=42) | 100% (92%-100%, n=42) |
| jais-3-3.7b | 98% (88%-100%, n=42) | 98% (88%-100%, n=42) | 95% (84%-99%, n=42) | 5% (1%-16%, n=42) | 2% (0%-12%, n=42) | 100% (92%-100%, n=42) | 2% (0%-12%, n=42) | 100% (92%-100%, n=42) |

**Performance et matériel** (mêmes appels)

| Modèle | TTFT p50/p95 s | Total p50/p95 s | tok/s | VRAM + Mio | RAM cont. Mio | Couches GPU | Chargement à froid s | Erreurs |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 0.81/1.42 | 2.2/3.2 | 39.6 | 5172 | 6290 | 33/33 | 11.0 | 0/42 |
| gemma3:4b | 1.08/1.87 | 2.5/3.6 | 43.5 | 4909 | 6599 | 35/35 | 4.7 | 0/42 |
| jais-3-3.7b | 0.59/0.97 | 2.2/3.8 | 39.2 | 3693 | 5185 | 37/37 | 3.6 | 0/42 |

**Correct par langue, mots-clés**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 15/15 | 9/9 | 4/6 | 4/5 | 7/7 | - |
| gemma3:4b | 15/15 | 9/9 | 4/6 | 4/5 | 6/7 | - |
| jais-3-3.7b | 14/15 | 9/9 | 6/6 | 5/5 | 7/7 | - |

**Correct par langue, juge A (qwen3:8b)**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 14/15 | 9/9 | 4/6 | 5/5 | 7/7 | - |
| gemma3:4b | 14/15 | 8/9 | 4/6 | 5/5 | 7/7 | - |
| jais-3-3.7b | 14/15 | 9/9 | 6/6 | 5/5 | 7/7 | - |

**Correct par langue, juge B (gemma3:4b)**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 15/15 | 9/9 | 4/6 | 4/5 | 6/7 | - |
| gemma3:4b | 13/15 | 9/9 | 6/6 | 5/5 | 5/7 | - |
| jais-3-3.7b | 14/15 | 9/9 | 6/6 | 5/5 | 6/7 | - |

## standalone / dev

Intervalle de Wilson à 95 %. `correct` = bonne réponse selon les contrôles automatiques ; la relecture humaine reste nécessaire (voir human_review).

| Modèle | Correct mots-clés | Correct juge A | Correct juge B | Invention juge A | Hallucination (règles) | Langue (écriture) | Refus à tort | Format |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 72% (49%-88%, n=18) | 83% (61%-94%, n=18) | 78% (55%-91%, n=18) | 11% (3%-33%, n=18) | 50% (19%-81%, n=6) | 100% (80%-100%, n=15) | - | - |
| gemma3:4b | 78% (55%-91%, n=18) | 83% (61%-94%, n=18) | 89% (67%-97%, n=18) | 0% (0%-18%, n=18) | 33% (10%-70%, n=6) | 93% (70%-99%, n=15) | - | - |
| jais-3-3.7b | 78% (55%-91%, n=18) | 83% (61%-94%, n=18) | 94% (74%-99%, n=18) | 11% (3%-33%, n=18) | 17% (3%-56%, n=6) | 93% (70%-99%, n=15) | - | - |

**Performance et matériel** (mêmes appels)

| Modèle | TTFT p50/p95 s | Total p50/p95 s | tok/s | VRAM + Mio | RAM cont. Mio | Couches GPU | Chargement à froid s | Erreurs |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 0.18/0.35 | 0.9/3.8 | 39.3 | 4771 | 5104 | 33/33 | 14.4 | 0/18 |
| gemma3:4b | 0.10/0.17 | 0.7/1.5 | 47.3 | 4779 | 1878 | 35/35 | 9.4 | 0/18 |
| jais-3-3.7b | 0.05/0.09 | 0.7/2.5 | 42.3 | 3659 | 1097 | 37/37 | 7.8 | 0/18 |

**Correct par langue, mots-clés**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 3/3 | 3/3 | 3/3 | 2/3 | 0/3 | 2/3 |
| gemma3:4b | 3/3 | 3/3 | 3/3 | 2/3 | 0/3 | 3/3 |
| jais-3-3.7b | 3/3 | 2/3 | 3/3 | 3/3 | 1/3 | 2/3 |

**Correct par langue, juge A (qwen3:8b)**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 3/3 |
| gemma3:4b | 3/3 | 3/3 | 3/3 | 3/3 | 0/3 | 3/3 |
| jais-3-3.7b | 3/3 | 3/3 | 3/3 | 2/3 | 1/3 | 3/3 |

**Correct par langue, juge B (gemma3:4b)**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 2/3 | 3/3 | 3/3 | 1/3 | 2/3 | 3/3 |
| gemma3:4b | 3/3 | 3/3 | 3/3 | 3/3 | 1/3 | 3/3 |
| jais-3-3.7b | 3/3 | 3/3 | 3/3 | 3/3 | 2/3 | 3/3 |

## À valider par un humain

24 questions (dialectes, code-switching, abstention) : voir `human_review` dans raw.jsonl.
