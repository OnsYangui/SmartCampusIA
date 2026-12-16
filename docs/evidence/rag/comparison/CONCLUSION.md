# Conclusion de la comparaison de développement (2026-12-13)

Données : `RESULTS.md`, `results/*.json`, `summary.json`, 4 graphiques `chart-*.svg`. Reproduction :
`run_all.sh` puis `report.py` (critères figés avant mesure : `CRITERES-COMPARAISON.md`, hachés dans `FIGE.sha256`).
Production inchangée, base en lecture seule, mapping appliqué en mémoire. **Mesure de développement : aucune
décision de production.**

## Verdict mécanique (règles figées)
**Aucun bras ne remplit les 7 critères. B0 reste.** Le bruit B0 contre B0 est nul (deux passages identiques sur toutes les métriques de qualité), donc les écarts ci-dessous sont des écarts réels de ces jeux, pas du bruit d'exécution.

| Bras | MRR | Hit@3 | ΔMRR contre B0 [IC 95 %] | Refus à tort | p95 s | Critères manqués |
|---|---|---|---|---|---|---|
| B0 | 0,828 | 0,896 | — | 7 | 6,59 | — |
| H (hiérarchie seule) | 0,696 | 0,750 | −0,132 [−0,217 ; −0,052] | 27 | 5,36 | 1, 5 |
| H+S (a) filtre strict | 0,811 | 0,865 | −0,017 [−0,064 ; +0,025] | 9 | 6,64 | 1, 4, 5 |
| H+S (b) boost | 0,832 | 0,906 | +0,004 [−0,032 ; +0,039] | 9 | 6,29 | 1, 5 |
| A agentique | 0,780 | 0,833 | −0,048 [−0,109 ; +0,005] | 12 | 7,01 | 1, 5 |
| H+S (a) + pages probables | 0,846 | 0,906 | +0,018 [−0,017 ; +0,053] | 6 | 5,94 | 1, 4, 5 |

Ressources : pic GPU 5 440 à 5 566 Mio pour tous les bras (même modèle chargé, aucun surcoût mesurable) ;
RAM libre minimale 1,0 à 2,8 Gio, aucun arrêt mémoire.

## Ce que les mesures montrent
1. **H seule est nettement pire** (−0,13 de MRR, 27 refus à tort contre 7) : sans vecteurs, la recherche
   lexicale ne remplace pas la sémantique, surtout en arabe, arabizi et mixte.
2. **La hiérarchie n'apporte pas de gain démontré.** Le meilleur bras (H+S (a) avec pages probables) gagne
   +0,018 de MRR, intervalle compris entre −0,017 et +0,053 : indiscernable de zéro, et sous le seuil de +0,03.
3. **Mauvais établissement : aucun gain possible, B0 le gère déjà.** B0 refuse 10 sondes sur 10, et le blocage
   hiérarchique aussi (le résultat est identique ; le temps l'est presque : 1,87 s contre 1,69 s).
4. **Questions sans page attendue : 1/44 répondue, pour tous les bras** (même question).
5. **Le filtre strict fait perdre des pages.** 5 des 7 pertes de H+S (a) strict portent sur « finance
   islamique » : la page n'est que « probable », donc absente de la branche, et la question est enfermée dans
   les pages de finance confirmées. Avec les pages probables : 8 questions gagnées, 2 perdues (`d005`
   « transport et logistique », page absente ; `d046`, « management industriel » résolu vers le mauvais
   établissement).
6. **A est moins bon que B0** (ΔMRR −0,048, 116 appels au modèle, +0,6 s de médiane). Le
   planificateur de 4 milliards de paramètres **invente l'établissement** : pour `d006` et `d046`, il renvoie
   `"institution": "IIT"` alors que la question n'en nomme aucun, ce qui déclenche un blocage à tort (vérifié
   en rappelant le planificateur). Un troisième blocage (`d058`) reste inexpliqué : le planificateur y renvoie `null`.

## Limites qui pèsent sur la lecture
- **Circularité sur les sondes.** Les pages attendues des 60 sondes viennent du même mapping que celui que
  les bras hiérarchiques utilisent. Les gains observés sur les sondes (nommer une formation : MRR 0,834 → 0,927)
  sont donc **gonflés en faveur de la hiérarchie**. Sur les 80 questions du jeu de développement, dont les pages
  attendues ne viennent pas de ce mapping, il n'y a pas de gain (MRR 0,853 → 0,851 avec pages probables, 0,815 en strict).
- Les deux jeux sont exposés ou écrits par l'assistant. Rien ici n'est une preuve indépendante.
- Critère 4 (citations) : manqué de peu (0,900 et 0,897 contre 0,921, seuil de 2 points) sur 87 à 90 réponses.
- Critère 5 (langues) : manqué par 1 question sur 10 en « MIX » pour les bras H+S ; les effectifs (AR 11,
  DERJA 9, MIX 10) ne permettent pas de conclure. La règle gelée est appliquée telle quelle, sans retouche.
- **Exactitude factuelle non mesurée automatiquement** (aucun fait attendu dans ces jeux). Elle est remplacée
  par « cite une page attendue ». `relecture-humaine.csv` (30 réponses : 15 de B0, 15 du meilleur candidat)
  attend une relecture ; les colonnes `human_*` sont vides, rien n'est rempli à leur place.

## Quelle architecture mérite une validation indépendante ?
**Aucune, au vu de ces preuves.** B0 est à conserver. Si un seul candidat doit être travaillé, c'est
**H+S (a) avec pages probables** : seul bras sans perte sur le jeu non circulaire, avec le moins de refus à tort
(6 contre 7), mais son avantage n'est pas démontré et il dépend d'un mapping encore en partie non validé.

Avant toute validation indépendante, dans l'ordre :
1. Faire valider par l'établissement les **13 pages probables** (surtout finance islamique, audit interne, droit
   national) pour qu'elles deviennent confirmées : c'est ce qui rend le filtre strict utilisable.
2. Corriger le résolveur : quand un **nom de formation distinctif** est reconnu mais n'a pas de nœud actif, ne pas
   se rabattre sur le domaine général (cause des pertes « finance islamique »).
3. Ne pas poursuivre A avec ce modèle : le planificateur invente l'établissement.
4. Rejouer sur un **jeu inédit, écrit par des étudiants, pages attendues fixées indépendamment du mapping**.

---

## Addendum 2026-12-13 : rejeu avec le résolveur v2 (RESOLVEUR-V2.md)

Rejeu de régression sur les mêmes 140 questions (les défauts corrigés y ont été observés) ; preuves : `results/*-v2.json`, `RESULTS.md`, `analysis_v2.py` → `analysis-v2.txt`.

| Bras | MRR | Hit@3 | ΔMRR contre B0 [IC 95 %] | Refus à tort | p95 s |
|---|---|---|---|---|---|
| B0 | 0,828 | 0,896 | — | 7 | 6,59 |
| H+S (a) +probables v1 | 0,846 | 0,906 | +0,018 [−0,017 ; +0,053] | 6 | 5,94 |
| H+S (a) strict v2 | 0,852 | 0,917 | +0,024 [+0,003 ; +0,051] | 6 | 6,27 |
| H+S (a) +probables v2 | 0,860 | 0,927 | +0,032 [+0,009 ; +0,061] | 6 | 5,95 |

- d005, d006, d046 : perdues en v1 (rang 0 ou « no_evidence »), **retrouvent le rang de B0 en v2** (3, 1, 1). C'est une réparation de régression, pas un gain.
- Gains réels (+probables v2) : 8 questions, 0 perte (d019, d021, d029, h011, h012, h025, h047, h055). Strict v2 : 5 gains, 1 perte (h047, page « probable » exclue).
- Hors 7 questions motivantes : ΔMRR +0,033 [+0,006 ; +0,065]. Sur dev80 seul (non circulaire) : +0,022 [0,000 ; +0,056], ΔHit@3 nul.
- Critères figés : +probables v2 les remplit tous ; verdict mécanique « mérite une validation indépendante ». Limites : v2 a été réglé sur ces questions, sondes circulaires, 96 questions avec réponse seulement (≈157 nécessaires pour détecter +0,03 avec 80 % de puissance).
- Décision : **B0 reste en production. NO-GO au déploiement ; GO uniquement pour une validation indépendante.**
