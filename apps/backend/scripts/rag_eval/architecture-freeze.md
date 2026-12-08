# Gel de l'architecture (2026-12-07, écrit avant toute lecture des jeux verrouillés)

Décision prise sur `dev` + `followup` uniquement (corpus élargi, 514 fragments, 53 questions avec réponse).

## Architecture figée
A1 (vecteur `bge-m3`, `KEYWORD_WEIGHT=0`) + A3a : les 10 candidats sont reclassés par `similarité + 0,5 × cos(question, titre de section)`.
Abstention : seuil de production 0,30 inchangé (aucune règle adoptée).

## Composants écartés sur dev (règle 1 : borne basse IC 95 % >= 0)
| Composant | Résultat dev | Motif |
|---|---|---|
| A2 hybride (0,1 à 1,0) | ΔMRR -0,002 à +0,066, IC contenant 0 | non démontré |
| A3a+b rerank LLM | MRR 0,539 contre 0,712 pour A3a | dégrade, 5 appels LLM par question |
| A4 mélange / préfixe / condensation LLM | ΔMRR +0,013 / -0,035 / +0,020, IC contenant 0 | non démontré |
| A5 adaptatif | ΔMRR +0,022, IC contenant 0 | non démontré |
| A6a règle déterministe | 0 % de rejet | inopérante |
| A6b suffisance LLM | rejet 100 %, rétention 44 % (dev) et 41 % (suivis) | perte de rétention > 5 points |

## Ce qui sera exécuté sur `questions_locked_v2.json`, une seule fois
Variantes déterministes seulement (`--no-llm`). Les composants LLM échouent à la règle 1 : le verrouillé ne peut plus les faire adopter, ils ne sont pas évalués.
Ablation : l'architecture figée n'a qu'un composant ajouté ; la retirer donne A1.
Règle A6a figée (similarité >= 0,391, couverture >= 0,0) : rapportée à titre descriptif.
A3a est adopté seulement si ΔMRR contre A1 a une borne basse > 0, sans perte de plus de 3 points de Hit@5 en DERJA, ARABIZI, MIX, et sans exposition accrue.

## Écarts déclarés
- Les composants ont été mesurés un par un contre A1, pas empilés (sauf A3a+b). A3a combiné au mélange d'historique de production n'a pas été mesuré.
- Une seule génération par invite (température 0, graine 42, cache), pas 3 répétitions.
- `questions_locked.json` (petit corpus) reste non lu.
