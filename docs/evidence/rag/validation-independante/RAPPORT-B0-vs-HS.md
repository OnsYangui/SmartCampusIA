# B0 contre H+S v1 / v2 : synthèse (développement, 140 questions)

Source : `../comparison/RESULTS.md`, `analysis-v2.txt` (`../comparison/`), `citation-regressions.txt`. Aucun benchmark n'a été relancé pour ce document. Gel : `FIGE-V2.json`.

## Résultats (96 questions avec réponse attendue)
| Bras | MRR | Hit@3 | ΔMRR contre B0 [IC 95 %] | Refus à tort | Cite l'attendue | p95 s | Pic GPU Mio |
|---|---|---|---|---|---|---|---|
| B0 | 0,828 | 0,896 | — | 7 | 82/89 | 6,59 | 5 443 |
| H+S (a) strict v1 | 0,811 | 0,865 | −0,017 [−0,064 ; +0,025] | 9 | 78/87 | 6,64 | 5 558 |
| H+S (a) +probables v1 | 0,846 | 0,906 | +0,018 [−0,017 ; +0,053] | 6 | 81/90 | 5,94 | 5 492 |
| H+S (a) strict v2 | 0,852 | 0,917 | +0,024 [+0,003 ; +0,051] | 6 | 82/90 | 6,27 | 5 625 |
| **H+S (a) +probables v2** | **0,860** | **0,927** | **+0,032 [+0,009 ; +0,061]** | 6 | 82/90 | 5,95 | 5 704 |

## Régressions de citation (page attendue citée par B0 mais pas par le bras)
| Bras | Régressions | Détail |
|---|---|---|
| strict v1 | 5 | d006, d047, h052 (refus « no_evidence » : bonne page exclue), d046, d023 |
| +probables v1 | 2 | d046, d023 |
| strict v2 | 1 | d023 |
| +probables v2 | 1 | d023 |
`d023` (« licence en gestion », AR) : la page attendue `isb.tn/management` est **classée 1ʳᵉ** par H+S, mais la réponse cite `isb.tn/lng` : le filtre ne garde que la branche « licence nationale » et le générateur choisit une autre page de ce périmètre. C'est une erreur de citation, pas de recherche ; elle n'est pas corrigée par v2. Seul gain de citation : `d019`.
Critère figé n° 4 (au plus 2 points sous B0) : respecté (82/90 contre 82/89).

## Marge de VRAM
GPU RTX 3050 : 6 144 Mio. Pic B0 5 443 (marge 701 Mio) ; +probables v2 5 704 (marge 440 Mio, surcoût +261 Mio) ; critère figé : surcoût ≤ 300 Mio. H+S (b) v2 (5 764, +321) échoue de 21 Mio. Le pic est mesuré sur toute la carte, par échantillonnage : il inclut les autres processus et n'est pas imputable au seul bras (les modèles chargés sont les mêmes ; H+S n'appelle aucun LLM supplémentaire). La RAM libre minimale n'est pas comparable entre séries (état de la machine différent).

## Risque de surajustement
- Le résolveur v2 a été écrit après observation des échecs de v1 sur ces mêmes questions : 7 questions « motivantes » (d005, d006, d046, d047, h011, h047, h052). La règle R3 (alias « transport et logistique ») a été ajoutée pour d005 seule.
- Hors ces 7 questions : ΔMRR +0,033 [+0,006 ; +0,065] ; sur les 55 questions du jeu de développement non circulaires : +0,022 [0,000 ; +0,056], ΔHit@3 nul (le gain est un meilleur rang dans le top 5, pas des pages en plus).
- Les sondes (h…) et le mapping partagent la même source : leur gain est circulaire.
- d005, d006, d046 : v1 les avait dégradées ; v2 les ramène au rang de B0 (3, 1, 1), sans gain.

## Limites
Jeu de développement exposé ; 96 réponses attendues (≈ 157 nécessaires pour +0,03) ; 13 pages « probables » non validées ; exactitude factuelle non relue (30 réponses, 0 annotée) ; une seule machine, un seul modèle (`qwen3.5:4b`, température 0) ; 24 questions sur 140 n'atteignent jamais la recherche ; v1 re-vérifié après refactor du code : non (les résultats v1 viennent de l'exécution d'origine, conservés intacts).

## Décision
**NO-GO production.** B0 reste en production. **GO uniquement pour la validation indépendante** de H+S (a) +probables v2, gelé tel quel. Voir `CHECKLIST-GO-NOGO.md`.
