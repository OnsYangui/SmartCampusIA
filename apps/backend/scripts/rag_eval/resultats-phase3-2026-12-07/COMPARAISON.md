# Phase 3 : comparaison (2026-12-07)

Pages officielles, 514 fragments, cosinus exact. IC bootstrap 95 %.

## dev officiel

| Niveau | MRR (IC) | Hit@1 | Hit@5 | écart sur le sous-ensemble visé | écart global |
|---|---|---|---|---|---|
| B0 production | 0.735 (0.639-0.821) | 0.633 | 0.883 |  |  |
| C1 préfixe | 0.766 (0.679-0.846) | 0.650 | 0.933 | +0.153 (-0.083, +0.403) | +0.031 (-0.017, +0.089) |
| C2 normalisation | 0.806 (0.712-0.886) | 0.750 | 0.900 | +0.142 (+0.056, +0.239) | +0.071 (+0.024, +0.125) |
| C3 reranker | 0.788 (0.693-0.874) | 0.717 | 0.900 | -0.018 (-0.094, +0.061) | -0.018 (-0.094, +0.061) |

## verrouillé v3

| Niveau | MRR (IC) | Hit@1 | Hit@5 | écart sur le sous-ensemble visé | écart global |
|---|---|---|---|---|---|
| B0 production | 0.739 (0.652-0.821) | 0.667 | 0.833 |  |  |
| C1 préfixe | 0.780 (0.699-0.854) | 0.705 | 0.897 | +0.176 (+0.038, +0.336) | +0.041 (+0.008, +0.084) |
| C2 normalisation | 0.746 (0.660-0.827) | 0.679 | 0.833 | +0.013 (-0.060, +0.082) | +0.007 (-0.027, +0.039) |
| C3 reranker | 0.786 (0.708-0.862) | 0.718 | 0.885 | +0.040 (-0.021, +0.105) | +0.040 (-0.021, +0.105) |

C1 : sous-ensemble = suivis ; C2 : DERJA, ARABIZI, MIX ; C3 : tout. Référence = niveau précédent adopté.

## Ablation de l'architecture gelée (B0 + C2) : retrait de C2

| Jeu | sous-ensemble | contribution de C2 |
|---|---|---|
| dev officiel | tout | +0.071 (+0.024, +0.125) |
| dev officiel | FR | +0.000 (+0.000, +0.000) |
| dev officiel | EN | +0.000 (+0.000, +0.000) |
| dev officiel | AR | +0.000 (+0.000, +0.000) |
| dev officiel | DERJA | +0.242 (+0.067, +0.433) |
| dev officiel | ARABIZI | +0.133 (+0.000, +0.333) |
| dev officiel | MIX | +0.050 (+0.000, +0.150) |
| verrouillé v3 | tout | +0.007 (-0.027, +0.039) |
| verrouillé v3 | FR | +0.000 (+0.000, +0.000) |
| verrouillé v3 | EN | +0.000 (+0.000, +0.000) |
| verrouillé v3 | AR | +0.000 (+0.000, +0.000) |
| verrouillé v3 | DERJA | -0.067 (-0.202, +0.000) |
| verrouillé v3 | ARABIZI | +0.068 (+0.000, +0.200) |
| verrouillé v3 | MIX | +0.038 (+0.000, +0.115) |

## Abstention

Règle calibrée sur dev : meilleur score du reranker >= -4.96 (le seuil de similarité n'ajoute rien).

| Jeu | rétention | rejet |
|---|---|---|
| dev (calibration) | 90% | 90% |
| verrouillé v3 | 83% | 96% |
| production (similarité >= 0,30), dev officiel | 100% | 0% |
| production (similarité >= 0,30), verrouillé v3 | 100% | 0% |

## Latence

| Mesure | p50 | p95 | limite |
|---|---|---|---|
| rerank CPU, 10 passages entiers, 8 fils (n=182) | 3.76 s | 4.82 s | 1,5 s |
| rerank CPU, 2000 caractères, fils par défaut (n=8, arrêt anticipé) | 5.12 s | 5.61 s | 1,5 s |
| rerank CPU, 1200 caractères, fils par défaut (n=8, arrêt anticipé) | 5.07 s | 5.58 s | 1,5 s |
| rerank CPU, 800 caractères, fils par défaut (n=8, arrêt anticipé) | 3.79 s | 4.44 s | 1,5 s |
| rerank CPU, 500 caractères, fils par défaut (n=8, arrêt anticipé) | 2.68 s | 3.20 s | 1,5 s |
| embedding d'une question (C1, C2) | | 18 ms | 300 ms |

![MRR](heatmap_mrr.png)

![Hit@5](heatmap_hit5.png)

![Écarts](deltas.png)

![Latence](latence.png)
