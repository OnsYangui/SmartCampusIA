# Expérience : fragments adjacents bornés (avant génération)

Script `exp_adjacent.py`, résultats `exp-adjacent-results.json`. Contrôle B0 inchangé ; production, base, gels intacts ; aucune génération.
Variantes : A1 / A2 ajoutent les fragments de position ±1 des fragments déjà retenus par B0, pour le premier / les deux premiers documents du contexte B0, uniquement dans le budget que B0 laisse libre (≤ 6 000 caractères et tokens libres de la fenêtre 4 096 moins 30). Ordre : documents dans l'ordre B0, fragments retenus dans l'ordre d'arrivée, position−1 puis position+1 ; un candidat qui ne tient pas est sauté.

Règle GO déclarée avant les résultats : gain net ≥ 8 sur 320 ET C4 ≥ 3/10 ET 0 perte ET 0 document perdu ET 0 troncature de fenêtre en plus ET ≤ 6 000 caractères ET négatifs sans facette ni page du programme nouvelles.

| | C4 /10 | 320 phrase-preuve | gains | pertes | documents perdus | troncatures en plus | caractères max / moyen | ajout moyen |
|---|---|---|---|---|---|---|---|---|
| B0 | 0 | 142 | – | – | – | – | 5 996 / 4 470 | 0 |
| A1 | 1 | 150 | 8 | 0 | 0 | 0 | 5 996 / 5 057 | 585 |
| A2 | 1 | 151 | 9 | 0 | 0 | 0 | 5 997 / 5 292 | 819 |

Négatifs (120) : contextes modifiés A1 71, A2 78 ; facette absente du corpus dans le contexte 0 ; page du programme du vrai établissement 0 → 0.
C4 : seul **B177** (arabe) est récupéré, par A1 et A2 (positions 0 et 3 ajoutées). Les 9 autres restent absents : leur fragment porteur n'est pas voisin d'un fragment retenu ou ne tient pas dans le budget restant (tokens libres de B0 : 275 à 1 321). Gains hors C4 (A2) : A013, A112, A142, A156, A177, A186, A200, B217.

**Verdict selon la règle déclarée : NO-GO** pour une évaluation avec génération, car C4 = 1/10 (< 3). Le bénéfice mesuré est réel mais ailleurs que sur la cible : +9 sur 320 (2,8 %), 0 perte, 0 document perdu, budget respecté. Réserve : 71 à 78 contextes négatifs sur 120 sont modifiés (en moyenne +441 à +682 caractères) ; leur innocuité ne peut être jugée qu'avec génération. Rien n'est intégré.
