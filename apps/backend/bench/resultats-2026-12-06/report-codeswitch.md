# Résultats : codeswitch-1


## codeswitch / challenge

Intervalle de Wilson à 95 %. `correct` = bonne réponse selon les contrôles automatiques ; la relecture humaine reste nécessaire (voir human_review).

| Modèle | Correct mots-clés | Correct juge A | Correct juge B | Invention juge A | Hallucination (règles) | Langue (écriture) | Refus à tort | Format |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 54% (43%-65%, n=72) | 62% (43%-79%, n=24) | 75% (55%-88%, n=24) | 25% (12%-45%, n=24) | 88% (69%-96%, n=24) | - | - | - |
| gemma3:4b | 58% (47%-69%, n=72) | 62% (43%-79%, n=24) | 83% (64%-93%, n=24) | 12% (4%-31%, n=24) | 75% (55%-88%, n=24) | - | - | - |
| jais-3-3.7b | 58% (47%-69%, n=72) | 79% (60%-91%, n=24) | 83% (64%-93%, n=24) | 4% (1%-20%, n=24) | 50% (31%-69%, n=24) | - | - | - |

**Performance et matériel** (mêmes appels)

| Modèle | TTFT p50/p95 s | Total p50/p95 s | tok/s | VRAM + Mio | RAM cont. Mio | Couches GPU | Chargement à froid s | Erreurs |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 1.08/1.26 | 11.3/59.4 | 4.8 | 366 | 2957 | 0/33 | 22.5 | 0/72 |
| gemma3:4b | 0.10/0.14 | 0.5/2.3 | 48.7 | 4797 | 4382 | 35/35 | 8.5 | 0/72 |
| jais-3-3.7b | 0.05/0.11 | 0.9/1.8 | 42.7 | 3659 | 1146 | 37/37 | 8.9 | 0/72 |

**Correct par langue, mots-clés**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | - | - | - | - | - | 39/72 |
| gemma3:4b | - | - | - | - | - | 42/72 |
| jais-3-3.7b | - | - | - | - | - | 42/72 |

**Correct par langue, juge A (qwen3:8b)**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | - | - | - | - | - | 15/24 |
| gemma3:4b | - | - | - | - | - | 15/24 |
| jais-3-3.7b | - | - | - | - | - | 19/24 |

**Correct par langue, juge B (gemma3:4b)**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX |
|---|---|---|---|---|---|---|
| qwen3.5:4b | - | - | - | - | - | 18/24 |
| gemma3:4b | - | - | - | - | - | 20/24 |
| jais-3-3.7b | - | - | - | - | - | 20/24 |

**Stabilité** (réponse identique sur toutes les répétitions) : qwen3.5:4b 24/24, gemma3:4b 22/24, jais-3-3.7b 23/24

## À valider par un humain

24 questions (dialectes, code-switching, abstention) : voir `human_review` dans raw.jsonl.
