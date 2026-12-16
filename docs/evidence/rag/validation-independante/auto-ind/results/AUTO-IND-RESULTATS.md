# AUTO-IND : résultats [AUTO] (questions d'origine IA, dialectes synthétiques)

**Verdict : B0 conservé (au moins un critère figé manqué ou série incomplète)**

Série complète : True. verdict = critères 1-6 (+1b bruit) satisfaits par le candidat H+S(a) v2 +probables dans A, B, A+B et A+B sans les 29 ; la variante stricte est informative.

## Portée : A

| Bras | n appariées | ΔMRR [IC95] | ΔHit@3 [IC95] | 1_gain_MRR_Hit3 | 1b_bruit_B0_inferieur_au_gain | 2_mauvais_etab | 3_sans_page | 4_citations | 5_langues | 6_latence_gpu |
|---|---|---|---|---|---|---|---|---|---|---|
| HSA-prob | 160 | +0.007 [-0.011;+0.021] | +0.037 [+0.006;+0.075] | NON | OK | NON | NON | OK | OK | OK |
| HSA-strict | 160 | +0.004 [-0.020;+0.027] | +0.031 [-0.013;+0.075] | NON | OK | NON | NON | OK | OK | OK |

Bruit B0 contre B0 : ΔMRR +0.000 [+0.000;+0.000].

| Bras | MRR | Hit@3 | Refus à tort | Cite page attendue | Sans page répondu | Mauvais étab. répondu | p50 | p95 |
|---|---|---|---|---|---|---|---|---|
| B0-r1 | 0.562 | 0.613 | 40 | 82/120 | 16/60 | 0/20 | 3.22 | 6.5 |
| HSA-prob | 0.569 | 0.65 | 41 | 82/119 | 17/60 | 1/20 | 3.23 | 6.46 |
| HSA-strict | 0.566 | 0.644 | 41 | 83/119 | 17/60 | 1/20 | 3.29 | 6.46 |

## Portée : B

| Bras | n appariées | ΔMRR [IC95] | ΔHit@3 [IC95] | 1_gain_MRR_Hit3 | 1b_bruit_B0_inferieur_au_gain | 2_mauvais_etab | 3_sans_page | 4_citations | 5_langues | 6_latence_gpu |
|---|---|---|---|---|---|---|---|---|---|---|
| HSA-prob | 160 | +0.009 [-0.014;+0.030] | +0.000 [-0.037;+0.037] | NON | OK | OK | OK | OK | NON | OK |
| HSA-strict | 160 | -0.002 [-0.027;+0.023] | -0.037 [-0.075;-0.006] | NON | NON | OK | OK | OK | NON | OK |

Bruit B0 contre B0 : ΔMRR +0.000 [+0.000;+0.000].

| Bras | MRR | Hit@3 | Refus à tort | Cite page attendue | Sans page répondu | Mauvais étab. répondu | p50 | p95 |
|---|---|---|---|---|---|---|---|---|
| B0-r1 | 0.519 | 0.606 | 53 | 83/107 | 16/60 | 1/20 | 2.93 | 6.43 |
| HSA-prob | 0.529 | 0.606 | 51 | 87/109 | 16/60 | 1/20 | 2.95 | 6.34 |
| HSA-strict | 0.517 | 0.569 | 52 | 83/108 | 16/60 | 1/20 | 3.04 | 6.41 |

## Portée : A+B

| Bras | n appariées | ΔMRR [IC95] | ΔHit@3 [IC95] | 1_gain_MRR_Hit3 | 1b_bruit_B0_inferieur_au_gain | 2_mauvais_etab | 3_sans_page | 4_citations | 5_langues | 6_latence_gpu |
|---|---|---|---|---|---|---|---|---|---|---|
| HSA-prob | 320 | +0.008 [-0.006;+0.021] | +0.019 [-0.006;+0.044] | NON | OK | NON | NON | OK | OK | OK |
| HSA-strict | 320 | +0.001 [-0.016;+0.018] | -0.003 [-0.031;+0.022] | NON | OK | NON | NON | OK | OK | OK |

Bruit B0 contre B0 : ΔMRR +0.000 [+0.000;+0.000].

| Bras | MRR | Hit@3 | Refus à tort | Cite page attendue | Sans page répondu | Mauvais étab. répondu | p50 | p95 |
|---|---|---|---|---|---|---|---|---|
| B0-r1 | 0.541 | 0.609 | 93 | 165/227 | 32/120 | 1/40 | 3.14 | 6.5 |
| HSA-prob | 0.549 | 0.628 | 92 | 169/228 | 33/120 | 2/40 | 3.14 | 6.43 |
| HSA-strict | 0.542 | 0.606 | 93 | 166/227 | 33/120 | 2/40 | 3.17 | 6.46 |

## Portée : A+B sans les 29 (sensibilité)

| Bras | n appariées | ΔMRR [IC95] | ΔHit@3 [IC95] | 1_gain_MRR_Hit3 | 1b_bruit_B0_inferieur_au_gain | 2_mauvais_etab | 3_sans_page | 4_citations | 5_langues | 6_latence_gpu |
|---|---|---|---|---|---|---|---|---|---|---|
| HSA-prob | 291 | +0.009 [-0.006;+0.022] | +0.017 [-0.007;+0.041] | NON | OK | NON | NON | OK | OK | OK |
| HSA-strict | 291 | +0.003 [-0.016;+0.020] | +0.000 [-0.027;+0.027] | NON | OK | NON | NON | OK | OK | OK |

Bruit B0 contre B0 : ΔMRR +0.000 [+0.000;+0.000].

| Bras | MRR | Hit@3 | Refus à tort | Cite page attendue | Sans page répondu | Mauvais étab. répondu | p50 | p95 |
|---|---|---|---|---|---|---|---|---|
| B0-r1 | 0.554 | 0.625 | 81 | 152/210 | 32/120 | 1/40 | 3.12 | 6.45 |
| HSA-prob | 0.563 | 0.643 | 81 | 155/210 | 33/120 | 2/40 | 3.12 | 6.36 |
| HSA-strict | 0.557 | 0.625 | 82 | 152/209 | 33/120 | 2/40 | 3.16 | 6.42 |

## Par langue (portée A+B ; DERJA/ARABIZI = synthétiques) : MRR / Hit@3 / refus à tort (n)

| Bras | AR | ARABIZI | DERJA | EN | FR |
|---|---|---|---|---|---|
| B0-r1 | 0.632 / 0.7 / 17 (60) | 0.377 / 0.4 / 20 (60) | 0.486 / 0.583 / 27 (60) | 0.533 / 0.6 / 12 (60) | 0.642 / 0.725 / 17 (80) |
| B0-r2 | 0.632 / 0.7 / 17 (60) | 0.377 / 0.4 / 20 (60) | 0.486 / 0.583 / 27 (60) | 0.533 / 0.6 / 12 (60) | 0.642 / 0.725 / 17 (80) |
| HSA-prob | 0.644 / 0.717 / 17 (60) | 0.375 / 0.417 / 20 (60) | 0.494 / 0.583 / 30 (60) | 0.544 / 0.65 / 9 (60) | 0.653 / 0.738 / 16 (80) |
| HSA-strict | 0.646 / 0.7 / 16 (60) | 0.351 / 0.383 / 22 (60) | 0.489 / 0.567 / 30 (60) | 0.54 / 0.65 / 9 (60) | 0.646 / 0.7 / 16 (80) |

## Par catégorie (portée A+B ; DERJA/ARABIZI = synthétiques) : MRR / Hit@3 / refus à tort (n)

| Bras | auto_answerable | auto_followup | missing_source | wrong_school |
|---|---|---|---|---|
| B0-r1 | 0.597 / 0.672 / 67 (250) | 0.34 / 0.386 / 26 (70) | None / None / 0 (0) | None / None / 0 (0) |
| B0-r2 | 0.597 / 0.672 / 67 (250) | 0.34 / 0.386 / 26 (70) | None / None / 0 (0) | None / None / 0 (0) |
| HSA-prob | 0.597 / 0.68 / 66 (250) | 0.376 / 0.443 / 26 (70) | None / None / 0 (0) | None / None / 0 (0) |
| HSA-strict | 0.587 / 0.66 / 68 (250) | 0.379 / 0.414 / 25 (70) | None / None / 0 (0) | None / None / 0 (0) |

## Ressources (VRAM, RAM libre, latence, appels LLM) par tirage

| Tirage | Bras | GPU pic Mio | RAM libre min Gio | p50 s | p95 s | appels LLM |
|---|---|---|---|---|---|---|
| A | B0-r1 | 5396 | 3.1 | 3.22 | None | 0 |
| A | B0-r2 | 5332 | 3.46 | 3.16 | None | 0 |
| A | HSA-prob | 5388 | 3.6 | 3.23 | None | 0 |
| A | HSA-strict | 5310 | 3.68 | 3.29 | None | 0 |
| B | B0-r1 | 5310 | 3.87 | 2.93 | None | 0 |
| B | B0-r2 | 5310 | 3.84 | 2.92 | None | 0 |
| B | HSA-prob | 5310 | 3.85 | 2.95 | None | 0 |
| B | HSA-strict | 5312 | 3.9 | 3.04 | None | 0 |

Notes de lecture (clarifications approuvées) :
- Candidat principal : H+S (a) v2 `confirme,probable`. La variante `confirme` seul (HSA-strict) est **diagnostique uniquement** et ne compte pas dans le verdict.
- La sensibilité « sans les 7 pages incertaines » du plan n'est **pas directement mesurable** sur AUTO-IND (aucune question n'a ces pages pour réponse attendue, elles sont exclues du jeu principal) ; la variante stricte est rapportée à part, sans prétendre l'avoir évaluée.
- Critères figés 2 et 3 inchangés : ils se **recouvrent** pour les erreurs de mauvais établissement, car les questions `wrong_school` comptent aussi parmi les questions sans page attendue ; une telle erreur fait donc échouer les deux critères.
- Variabilité B0 : écart B0 r1 contre B0 r2 (bruit) rapporté pour chaque portée ; critère 1b = bruit inférieur au gain.

Limites : jeu généré par IA (4 G de paramètres), 29 questions de B à faits équivalents à A (voir sensibilité), exactitude factuelle non mesurée, même modèle génère et répond.
