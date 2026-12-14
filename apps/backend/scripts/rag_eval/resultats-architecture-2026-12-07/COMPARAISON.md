# Comparaison d'architectures RAG (2026-12-07)

Corpus élargi : 115 documents, 514 fragments courants. Écarts appariés de MRR, IC bootstrap 95 %.

## Tous les composants contre A1

| Variante | dev + suivis | verrouillé v2 |
|---|---|---|
| A2 hybride w=0.1 | -0.002 (-0.049, +0.046) | -0.015 (-0.057, +0.027) |
| A2 hybride w=0.25 | +0.026 (-0.045, +0.095) | +0.008 (-0.052, +0.069) |
| A2 hybride w=0.5 | +0.039 (-0.043, +0.120) | -0.013 (-0.090, +0.061) |
| A2 hybride w=1.0 | +0.066 (-0.028, +0.158) | -0.038 (-0.129, +0.049) |
| A3a rerank titre | +0.130 (+0.051, +0.214) | -0.032 (-0.108, +0.037) |
| A4 historique mélange 0.3 | +0.013 (-0.023, +0.060) | +0.046 (+0.007, +0.099) |
| A4 historique préfixe | -0.035 (-0.113, +0.036) | +0.114 (+0.040, +0.204) |
| A5 adaptatif (w=0.25) | +0.022 (-0.025, +0.078) | +0.027 (-0.024, +0.084) |
| A3a+b titre puis rerank LLM | -0.043 (-0.140, +0.052) | non évalué (écarté sur dev) |
| A4 historique condensation LLM | +0.020 (-0.038, +0.075) | non évalué (écarté sur dev) |

## Ablation de l'architecture figée (A1 + A3a)

| Jeu | sous-ensemble | n | contribution de A3a |
|---|---|---|---|
| dev + suivis | tout | 53 | +0.130 (+0.051, +0.214) |
| dev + suivis | FR | 19 | +0.125 (-0.018, +0.279) |
| dev + suivis | EN | 12 | +0.118 (-0.056, +0.306) |
| dev + suivis | AR | 6 | +0.133 (+0.000, +0.400) |
| dev + suivis | DERJA | 7 | +0.071 (+0.000, +0.214) |
| dev + suivis | ARABIZI | 9 | +0.198 (+0.019, +0.415) |
| verrouillé v2 | tout | 50 | -0.032 (-0.108, +0.037) |
| verrouillé v2 | FR | 11 | -0.084 (-0.348, +0.167) |
| verrouillé v2 | EN | 8 | +0.067 (-0.050, +0.250) |
| verrouillé v2 | AR | 7 | -0.094 (-0.250, +0.037) |
| verrouillé v2 | DERJA | 8 | -0.054 (-0.129, +0.000) |
| verrouillé v2 | ARABIZI | 10 | -0.013 (-0.150, +0.113) |
| verrouillé v2 | MIX | 6 | +0.000 (+0.000, +0.000) |
| verrouillé v2 | suivis | 8 | -0.048 (-0.337, +0.218) |
| verrouillé v2 | sans historique | 42 | -0.029 (-0.099, +0.038) |

Rerank LLM ajouté à A3a (dev + suivis) : -0.173 (-0.258, -0.092).

## Hit@5 des langues prioritaires (verrouillé v2)

| Langue | n | A1 | A3a | historique mélange 0.3 (production) | historique préfixe |
|---|---|---|---|---|---|
| DERJA | 8 | 0.875 | 0.875 | 0.875 | 0.875 |
| ARABIZI | 10 | 0.700 | 0.800 | 0.700 | 0.900 |
| MIX | 6 | 0.833 | 0.833 | 0.833 | 0.833 |

## Coût

- Embedding de 10 titres (bge-m3, non caché, 40 essais) : p50 130 ms, p95 168 ms.
- Qwen3.5:4b chargé : VRAM 5 752 Mio / 6 144, RAM Windows libre 4,6 Go ; chargement 26,5 s ; condensation à chaud médiane 0,79 s (max 1,19 s) ; suffisance environ 0,65 s par appel.

## Abstention (verrouillé v2, classement A3a, règles figées)

| Règle | rétention | rejet | n |
|---|---|---|---|
| seuil de production 0,30 | 98% | 0% | 50/10 |
| seuil bge-m3 0,425 | 90% | 20% | 50/10 |
| A6a (similarité >= 0.391) | 94% | 10% | 50/10 |

Questions sans réponse par catégorie : unanswerable = 10.

## Abstention (dev + suivis, dont suffisance LLM)

| Règle | jeu | rétention (avec réponse) | rejet (sans réponse) | n |
|---|---|---|---|---|
| seuil actuel 0,30 | dev | 100% | 0% | 36/6 |
| seuil bge-m3 0,425 (ADR 0002) | dev | 97% | 0% | 36/6 |
| A6a règle (sim≥0.391, couverture≥0.0) | dev | 100% | 0% | 36/6 |
| A6b suffisance par Qwen3.5:4b | dev | 44% | 100% | 36/6 |
| seuil actuel 0,30 | followup | 100% | 0% | 17/2 |
| seuil bge-m3 0,425 (ADR 0002) | followup | 82% | 0% | 17/2 |
| A6a règle (sim≥0.391, couverture≥0.0) | followup | 88% | 0% | 17/2 |
| A6b suffisance par Qwen3.5:4b | followup | 41% | 100% | 17/2 |

![MRR](mrr.png)

![Écarts](delta.png)

![Abstention](abstention.png)
