# Comparaison finale des trois LLM locaux (Ollama, RTX 3050 6 Go)

Référence : juge sémantique local `qwen3:8b` (A) ; `gemma3:4b` (B) et les mots-clés servent de contrôle. **Aucune étiquette humaine** : `human_review.csv` est vide, tout résultat est donc provisoire. Intervalles : bootstrap à 95 % sur les questions.

Mesure principale : `a_correct` (juge A).


## Exactitude par langue : held-out (standalone + context)


**juge A**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX | Tous |
|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 93% (83%-100%) n=29 | 96% (87%-100%) n=23 | 87% (67%-100%) n=15 | 76% (57%-90%) n=21 | 83% (65%-96%) n=23 | 67% (0%-100%) n=3 | 87% (81%-92%) |
| gemma3:4b | 97% (90%-100%) n=29 | 96% (87%-100%) n=23 | 87% (67%-100%) n=15 | 62% (38%-81%) n=21 | 78% (61%-91%) n=23 | 67% (0%-100%) n=3 | 84% (77%-91%) |
| jais-3-3.7b | 100% (100%-100%) n=29 | 96% (87%-100%) n=23 | 93% (80%-100%) n=15 | 95% (86%-100%) n=21 | 91% (78%-100%) n=23 | 100% (100%-100%) n=3 | 96% (91%-99%) |

**juge B**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX | Tous |
|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 100% (100%-100%) n=29 | 100% (100%-100%) n=23 | 87% (67%-100%) n=15 | 81% (62%-95%) n=21 | 83% (65%-96%) n=23 | 33% (0%-100%) n=3 | 89% (83%-95%) |
| gemma3:4b | 93% (83%-100%) n=29 | 100% (100%-100%) n=23 | 93% (80%-100%) n=15 | 90% (76%-100%) n=21 | 78% (61%-96%) n=23 | 67% (0%-100%) n=3 | 90% (84%-96%) |
| jais-3-3.7b | 100% (100%-100%) n=29 | 96% (87%-100%) n=23 | 100% (100%-100%) n=15 | 100% (100%-100%) n=21 | 87% (74%-100%) n=23 | 100% (100%-100%) n=3 | 96% (93%-99%) |

**mots-clés**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX | Tous |
|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 97% (90%-100%) n=29 | 91% (78%-100%) n=23 | 87% (67%-100%) n=15 | 62% (38%-81%) n=21 | 84% (68%-96%) n=23 | 33% (0%-100%) n=3 | 84% (77%-90%) |
| gemma3:4b | 97% (90%-100%) n=29 | 87% (74%-100%) n=23 | 87% (69%-100%) n=15 | 79% (62%-95%) n=21 | 81% (64%-96%) n=23 | 67% (0%-100%) n=3 | 86% (80%-92%) |
| jais-3-3.7b | 97% (90%-100%) n=29 | 83% (65%-96%) n=23 | 93% (80%-100%) n=15 | 95% (86%-100%) n=21 | 91% (78%-100%) n=23 | 100% (100%-100%) n=3 | 92% (87%-96%) |

## Exactitude par langue : défi code-switching


**juge A**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX | Tous |
|---|---|---|---|---|---|---|---|
| qwen3.5:4b | - | - | - | - | - | 62% (42%-79%) n=24 | 62% (42%-83%) |
| gemma3:4b | - | - | - | - | - | 62% (42%-83%) n=24 | 62% (42%-79%) |
| jais-3-3.7b | - | - | - | - | - | 79% (62%-96%) n=24 | 79% (62%-92%) |

**juge B**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX | Tous |
|---|---|---|---|---|---|---|---|
| qwen3.5:4b | - | - | - | - | - | 75% (58%-92%) n=24 | 75% (58%-92%) |
| gemma3:4b | - | - | - | - | - | 83% (67%-96%) n=24 | 83% (67%-96%) |
| jais-3-3.7b | - | - | - | - | - | 83% (67%-96%) n=24 | 83% (67%-96%) |

**mots-clés**

| Modèle | FR | EN | AR | DERJA | ARABIZI | MIX | Tous |
|---|---|---|---|---|---|---|---|
| qwen3.5:4b | - | - | - | - | - | 54% (33%-75%) n=24 | 54% (33%-71%) |
| gemma3:4b | - | - | - | - | - | 58% (38%-79%) n=24 | 58% (38%-79%) |
| jais-3-3.7b | - | - | - | - | - | 58% (38%-79%) n=24 | 58% (38%-79%) |

**Défi code-switching par type de tâche** (juge A si disponible)

| Modèle | comprehension | instruction | trap (abstention) |
|---|---|---|---|
| qwen3.5:4b | 75% (38%-100%) n=8 | 62% (25%-88%) n=8 | 50% (12%-88%) n=8 |
| gemma3:4b | 50% (12%-88%) n=8 | 88% (62%-100%) n=8 | 50% (12%-88%) n=8 |
| jais-3-3.7b | 62% (25%-100%) n=8 | 75% (38%-100%) n=8 | 100% (100%-100%) n=8 |

## Hallucinations, citations et refus (held-out)

| Modèle | Réponse fondée à tort (context, sans réponse) | Invention sur pièges (standalone, juge A) | Invention, toutes réponses (juge A) | Précision des citations | Refus à tort (context) | Refus correct (context) | Format JSON |
|---|---|---|---|---|---|---|---|
| qwen3.5:4b | 5/30 | 1/6 | 6/114 | 0.95 | 18/258 | 25/30 | 288/288 |
| gemma3:4b | 7/30 | 3/6 | 10/114 | 0.95 | 3/258 | 23/30 | 287/288 |
| jais-3-3.7b | 12/30 | 0/6 | 4/114 | 0.95 | 0/258 | 21/30 | 288/288 |

(effectifs en réponses : 3 répétitions × questions ; 'sans réponse' = 10 questions held-out)


## Stabilité sur 3 répétitions (held-out)

| Modèle | Texte identique | Verdict automatique identique |
|---|---|---|
| qwen3.5:4b | 101/114 | 113/114 |
| gemma3:4b | 64/114 | 110/114 |
| jais-3-3.7b | 89/114 | 114/114 |

## Latence, débit et matériel (held-out, mêmes appels)

| Modèle | Phase | TTFT p50/p95 s | Total p50/p95 s | tok/s | VRAM + Mio | RAM conteneur Mio | Couches GPU | Chargement à froid s |
|---|---|---|---|---|---|---|---|---|
| qwen3.5:4b | standalone | 0.21/0.35 | 1.9/6.0 | 39.9 | 5130 | 3119 | 33/33 | 15.7 |
| qwen3.5:4b | context | 0.59/1.03 | 2.1/3.1 | 39.7 | 5199 | 6925 | 33/33 | 12.2 |
| gemma3:4b | standalone | 0.10/0.57 | 0.9/2.3 | 46.7 | 4805 | 1934 | 35/35 | 11.8 |
| gemma3:4b | context | 1.15/2.08 | 2.5/4.1 | 43.8 | 4997 | 7216 | 35/35 | 10.2 |
| jais-3-3.7b | standalone | 0.05/0.10 | 0.8/2.5 | 41.8 | 3659 | 1839 | 37/37 | 8.5 |
| jais-3-3.7b | context | 0.65/1.21 | 2.3/3.8 | 39.3 | 3714 | 5262 | 37/37 | 9.7 |

Juge `qwen3:8b` : 26/37 couches sur le GPU (hors candidats).


## Routage multi-modèles

Règle apprise sur dev (meilleur modèle par langue, juge A) : FR→qwen3.5:4b, EN→qwen3.5:4b, AR→jais-3-3.7b, DERJA→qwen3.5:4b, ARABIZI→jais-3-3.7b, MIX→qwen3.5:4b

| Stratégie | Exactitude held-out (juge A) |
|---|---|
| qwen3.5:4b seul | 87% (81%-92%) |
| gemma3:4b seul | 84% (77%-90%) |
| jais-3-3.7b seul | 96% (91%-99%) |
| routage par langue (règle de dev) | 89% (84%-95%) |
| plafond théorique (oracle par question, inutilisable en production) | 98% (96%-100%) |

Gain du routage par langue contre `jais-3-3.7b` seul : -6% (-11%--1%)  (IC 95 % bootstrap, appariés, n=114 questions).

**Lecture** : le routage n'est justifié que si la borne basse du gain est > 0 et le gain ≥ 3 points, et s'il ne coûte pas un second chargement de modèle (6 Go de VRAM : un seul modèle à la fois ; chargement à froid de 4 à 14 s par changement).

## Graphiques

`final-per-language.png`, `final-quality-latency.png`, `final-hardware.png`, `final-routing.png` dans ce dossier.
