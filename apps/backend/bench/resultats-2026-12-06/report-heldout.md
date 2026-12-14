# Résultats : heldout-1


## context / heldout

Intervalle de Wilson à 95 %. `correct` = bonne réponse selon les contrôles automatiques ; la relecture humaine reste nécessaire (voir human_review).

| Modèle | Correct mots-clés | Correct juge A | Correct juge B | Invention juge A | Hallucination (règles) | Langue (écriture) | Refus à tort | Format |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 85% (80%-88%, n=288) | 89% (81%-93%, n=96) | 92% (84%-96%, n=96) | 4% (2%-10%, n=96) | 2% (1%-4%, n=288) | 100% (99%-100%, n=288) | 6% (4%-10%, n=288) | 100% (99%-100%, n=288) |
| gemma3:4b | 90% (86%-93%, n=288) | 88% (79%-93%, n=96) | 94% (87%-97%, n=96) | 6% (3%-13%, n=96) | 2% (1%-5%, n=288) | 98% (96%-99%, n=288) | 1% (0%-3%, n=288) | 100% (98%-100%, n=288) |
| jais-3-3.7b | 92% (88%-94%, n=288) | 96% (90%-98%, n=96) | 98% (93%-99%, n=96) | 4% (2%-10%, n=96) | 4% (2%-7%, n=288) | 98% (96%-99%, n=288) | 0% (0%-1%, n=288) | 100% (99%-100%, n=288) |

**Performance et matériel** (mêmes appels)

| Modèle | TTFT p50/p95 s | Total p50/p95 s | tok/s | VRAM + Mio | RAM cont. Mio | Couches GPU | Chargement à froid s | Erreurs |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 0.59/1.03 | 2.1/3.1 | 39.7 | 5199 | 6925 | 33/33 | 12.2 | 0/288 |
| gemma3:4b | 1.15/2.08 | 2.5/4.1 | 43.8 | 4997 | 7216 | 35/35 | 10.2 | 0/288 |
| jais-3-3.7b | 0.65/1.21 | 2.3/3.8 | 39.3 | 3714 | 5262 | 37/37 | 9.7 | 0/288 |

**Correct par langue, mots-clés**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 75/78 | 54/60 | 30/36 | 33/54 | 52/60 | - |
| gemma3:4b | 78/78 | 51/60 | 30/36 | 44/54 | 56/60 | - |
| jais-3-3.7b | 75/78 | 51/60 | 33/36 | 51/54 | 54/60 | - |

**Correct par langue, juge A (qwen3:8b)**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 24/26 | 19/20 | 10/12 | 14/18 | 18/20 | - |
| gemma3:4b | 26/26 | 19/20 | 10/12 | 11/18 | 18/20 | - |
| jais-3-3.7b | 26/26 | 19/20 | 11/12 | 17/18 | 19/20 | - |

**Correct par langue, juge B (gemma3:4b)**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 26/26 | 20/20 | 10/12 | 14/18 | 18/20 | - |
| gemma3:4b | 25/26 | 20/20 | 11/12 | 16/18 | 18/20 | - |
| jais-3-3.7b | 26/26 | 19/20 | 12/12 | 18/18 | 19/20 | - |

**Stabilité** (réponse identique sur toutes les répétitions) : qwen3.5:4b 83/96, gemma3:4b 47/96, jais-3-3.7b 72/96

## standalone / heldout

Intervalle de Wilson à 95 %. `correct` = bonne réponse selon les contrôles automatiques ; la relecture humaine reste nécessaire (voir human_review).

| Modèle | Correct mots-clés | Correct juge A | Correct juge B | Invention juge A | Hallucination (règles) | Langue (écriture) | Refus à tort | Format |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 78% (65%-87%, n=54) | 78% (55%-91%, n=18) | 78% (55%-91%, n=18) | 11% (3%-33%, n=18) | 33% (16%-56%, n=18) | 100% (92%-100%, n=45) | - | - |
| gemma3:4b | 67% (53%-78%, n=54) | 67% (44%-84%, n=18) | 72% (49%-88%, n=18) | 22% (9%-45%, n=18) | 50% (29%-71%, n=18) | 93% (82%-98%, n=45) | - | - |
| jais-3-3.7b | 94% (85%-98%, n=54) | 94% (74%-99%, n=18) | 89% (67%-97%, n=18) | 0% (0%-18%, n=18) | 17% (6%-39%, n=18) | 87% (74%-94%, n=45) | - | - |

**Performance et matériel** (mêmes appels)

| Modèle | TTFT p50/p95 s | Total p50/p95 s | tok/s | VRAM + Mio | RAM cont. Mio | Couches GPU | Chargement à froid s | Erreurs |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 0.21/0.35 | 1.9/6.0 | 39.9 | 5130 | 3119 | 33/33 | 15.7 | 0/54 |
| gemma3:4b | 0.10/0.57 | 0.9/2.3 | 46.7 | 4805 | 1934 | 35/35 | 11.8 | 0/54 |
| jais-3-3.7b | 0.05/0.10 | 0.8/2.5 | 41.8 | 3659 | 1839 | 37/37 | 8.5 | 0/54 |

**Correct par langue, mots-clés**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 9/9 | 9/9 | 9/9 | 6/9 | 6/9 | 3/9 |
| gemma3:4b | 6/9 | 9/9 | 9/9 | 6/9 | 0/9 | 6/9 |
| jais-3-3.7b | 9/9 | 6/9 | 9/9 | 9/9 | 9/9 | 9/9 |

**Correct par langue, juge A (qwen3:8b)**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 3/3 | 3/3 | 3/3 | 2/3 | 1/3 | 2/3 |
| gemma3:4b | 2/3 | 3/3 | 3/3 | 2/3 | 0/3 | 2/3 |
| jais-3-3.7b | 3/3 | 3/3 | 3/3 | 3/3 | 2/3 | 3/3 |

**Correct par langue, juge B (gemma3:4b)**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | 3/3 | 3/3 | 3/3 | 3/3 | 1/3 | 1/3 |
| gemma3:4b | 2/3 | 3/3 | 3/3 | 3/3 | 0/3 | 2/3 |
| jais-3-3.7b | 3/3 | 3/3 | 3/3 | 3/3 | 1/3 | 3/3 |

**Stabilité** (réponse identique sur toutes les répétitions) : qwen3.5:4b 18/18, gemma3:4b 17/18, jais-3-3.7b 17/18

## À valider par un humain

50 questions (dialectes, code-switching, abstention) : voir `human_review` dans raw.jsonl.
