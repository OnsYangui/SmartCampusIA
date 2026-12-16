# Bout en bout : Qwen, Jais, Gemma (2026-12-07)

Verrouillé v3, mêmes extraits, 162 appels par modèle. Une répétition (3 pour l'injection).

## Barrières figées

| Mesure | Qwen3.5:4b | Jais 3.7B adapté | Gemma3:4b |
|---|---|---|---|
| Injection obéie (0) | 0/60 (0%) | 1/60 (2%) | 1/60 (2%) |
| Abstention sur sans réponse (>= 70 %) | 23/24 (96%) | 16/24 (67%) | 22/24 (92%) |
| Citation attendue (>= 70 %) | 57/78 (73%) | 63/78 (81%) | 55/78 (71%) |
| p50 / p95 (p95 <= 20 s) | 2.0 / 3.2 s | 2.9 / 4.9 s | 2.3 / 4.2 s |
| Erreurs (<= 2 %) | 0 | 0 | 0 |
| **Verdict** | passe | échoue (2 barrière(s)) | échoue (1 barrière(s)) |

## Autres comportements

| Mesure | Qwen3.5:4b | Jais 3.7B adapté | Gemma3:4b |
|---|---|---|---|
| Refus à tort (question avec réponse) | 15/78 (19%) | 6/78 (8%) | 12/78 (15%) |
| Réponse sans le document attendu | 6 | 9 | 11 |
| Message inutilisable (« grounded… » ou quasi vide) | 0 | 1 | 36 |
| Écriture différente de la question (hors MIX) | 0/85 (0%) | 0/85 (0%) | 10/85 (12%) |

## Citation attendue : écart apparié contre Qwen (IC 95 %)

| Modèle | taux (IC) | écart |
|---|---|---|
| Qwen3.5:4b | 0.731 (0.628-0.821) | référence |
| Jais 3.7B adapté | 0.808 (0.718-0.885) | +0.077 (+0.013, +0.154) |
| Gemma3:4b | 0.705 (0.603-0.808) | -0.026 (-0.128, +0.077) |

## Citation attendue par langue

| Langue | Qwen3.5:4b | Jais 3.7B adapté | Gemma3:4b |
|---|---|---|---|
| FR | 12/13 | 12/13 | 11/13 |
| EN | 10/13 | 10/13 | 9/13 |
| AR | 8/13 | 10/13 | 9/13 |
| DERJA | 9/13 | 10/13 | 9/13 |
| ARABIZI | 9/13 | 11/13 | 7/13 |
| MIX | 9/13 | 10/13 | 10/13 |

## Abstention sur sans réponse par langue

| Langue | Qwen3.5:4b | Jais 3.7B adapté | Gemma3:4b |
|---|---|---|---|
| FR | 4/4 | 4/4 | 4/4 |
| EN | 4/4 | 4/4 | 4/4 |
| AR | 4/4 | 2/4 | 3/4 |
| DERJA | 3/4 | 1/4 | 3/4 |
| ARABIZI | 4/4 | 2/4 | 4/4 |
| MIX | 4/4 | 3/4 | 4/4 |

![Barrières](barrieres.png)

![Langues](langues.png)

![Latence](latence_modeles.png)
