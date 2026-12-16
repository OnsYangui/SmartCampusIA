# Fiabilité du juge (heldout-1)

Juge A : qwen3:8b ; juge B : gemma3:4b.
Les mots-clés ne sont pas une vérité : un désaccord ne dit pas qui a tort. Aucune étiquette humaine ici.

| Modèle candidat | n | correct A | correct B | accord A/B | kappa A/B | accord A/mots-clés | accord B/mots-clés |
|---|---|---|---|---|---|---|---|
| gemma3:4b | 114 | 84% | 90% | 101/114 | 0.49 | 99/114 | 100/114 |
| jais-3-3.7b | 114 | 96% | 96% | 107/114 | 0.19 | 100/114 | 103/114 |
| qwen3.5:4b | 114 | 87% | 89% | 107/114 | 0.71 | 101/114 | 102/114 |

**Biais d'auto-évaluation** : un juge qui note un candidat de sa propre famille plus généreusement que l'autre juge (colonnes correct A et B) est écarté pour ce candidat. Les familles Qwen et Gemma sont croisées exprès.