# Rapport final — évaluation automatisée AUTO-IND : B0 contre H+S v2

Date : 2026-12-14. Statut : évaluation **automatisée, non humaine** (questions d'origine IA). Aucun changement de production.

## 1. Décision

**NO-GO. B0 (recherche sémantique de production) est conservé. H+S v2 n'est pas activé.**

Le candidat gelé, H+S (a) v2 avec pages `confirme` + `probable`, ne reproduit pas sur un jeu neuf le gain mesuré en développement (ΔMRR +0,032 [+0,009 ; +0,061]). Sur AUTO-IND, le gain de MRR est de +0,008 [−0,006 ; +0,021] : trop faible (seuil figé +0,03) et statistiquement indiscernable de zéro. Le critère 1 échoue dans les 4 portées. Règle figée : un seul critère manqué suffit à conserver B0.

## 2. Ce qui a été comparé

| | B0 | H+S v2 (candidat) | H+S v2 strict (diagnostic) |
|---|---|---|---|
| Recherche | production, inchangée | hiérarchie issue des menus officiels (en mémoire), résolveur v2, recherche vectorielle limitée à la branche, repli sur B0 | idem, pages `confirme` seules |
| Passes | 2 par tirage (mesure du bruit) | 1 par tirage | 1 par tirage |

Même corpus (93 pages, base en lecture seule), mêmes embeddings bge-m3, même générateur `qwen3.5:4b`, même GPU (RTX 3050 6 Go). Seule l'étape de recherche change. Campagne : 8 passes séquentielles de 220 questions, sans arrêt ni sortie invalide.

## 3. Jeu de données AUTO-IND v1 (gelé le 2026-12-14 05:25)

- Tirages A et B : 220 questions chacun (160 avec réponse, 40 sans réponse, 20 mauvais établissement), quotas par langue exacts : FR 40, EN 30, AR 30, Derja 30, arabizi 30 pour les questions avec réponse.
- Origine : **IA** (`qwen3.5:4b` local), pas des étudiants. Derja et arabizi sont **synthétiques** (rédigés par réécriture avec exemples écrits par l'assistant).
- Chaque question avec réponse porte une phrase-preuve littérale vérifiée dans l'instantané des pages et dans le texte indexé ; 16 contrôles d'intégrité réussis ; hachages SHA-256 (`SHA256-DATASET.txt`, `FIGE-AUTO-IND.json`).
- Pages exclues du jeu principal : les 10 pages incertaines ou ambiguës du mapping. Tirage diagnostique D séparé : **13 sur 20** (quota non relâché), non utilisé ici.
- Mises en quarantaine pour B : 11 questions (pages exclues, phrases-preuves identiques à A), avec motif tracé.

## 4. Résultats

### 4.1 Écarts appariés contre B0 (IC 95 %, bootstrap 4 000 tirages, graine 42)

| Portée | n | ΔMRR | ΔHit@3 | Critères en échec |
|---|---|---|---|---|
| Tirage A | 160 | +0,007 [−0,011 ; +0,021] | +0,037 [+0,006 ; +0,075] | 1, 2, 3 |
| Tirage B | 160 | +0,009 [−0,014 ; +0,030] | +0,000 [−0,037 ; +0,037] | 1, 5 (arabizi) |
| A+B | 320 | +0,008 [−0,006 ; +0,021] | +0,019 [−0,006 ; +0,044] | 1, 2, 3 |
| A+B sans les 29 questions à faits équivalents | 291 | +0,009 [−0,006 ; +0,022] | +0,017 [−0,007 ; +0,041] | 1, 2, 3 |

Bruit B0 r1 contre B0 r2 : ΔMRR 0,000 [0,000 ; 0,000] dans toutes les portées (B0 est déterministe ici) ; les écarts viennent donc de H+S. Seul signal positif isolé : ΔHit@3 de A (+0,037, borne basse +0,006), non reproduit sur B.

### 4.2 Métriques par bras (A+B)

| Mesure | B0 | H+S v2 | H+S strict |
|---|---|---|---|
| MRR | 0,541 | 0,549 | 0,542 |
| Hit@3 | 0,609 | 0,628 | 0,606 |
| Refus à tort (sur 320 questions avec réponse) | 93 | 92 | 93 |
| Cite une page attendue (parmi les réponses données) | 165/227 | 169/228 | 166/227 |
| Réponses données sans page attendue (sur 120) | 32 | 33 | 33 |
| Mauvais établissement répondu (sur 40) | 1 | 2 | 2 |
| Latence p50 / p95 (s) | 3,14 / 6,50 | 3,14 / 6,43 | 3,17 / 6,46 |

### 4.3 Critères figés (CRITERES-COMPARAISON.md), candidat H+S v2

| Critère | A | B | A+B | Sans les 29 |
|---|---|---|---|---|
| 1 Gain MRR et Hit@3 (IC ≥ 0 et ≥ +0,03) | NON | NON | NON | NON |
| 1b Bruit B0 inférieur au gain (condition écrite) | OK | OK | OK | OK |
| 2 Mauvais établissement ≤ B0 | NON (1 contre 0) | OK | NON (2 contre 1) | NON |
| 3 Réponses sans page ≤ B0 | NON (17 contre 16) | OK | NON (33 contre 32) | NON |
| 4 Citations (pas plus de 2 points sous B0) | OK | OK | OK | OK |
| 5 Langues (aucune ne perd plus de 3 points de Hit@3) | OK | NON (arabizi) | OK | OK |
| 6 Latence p95 et GPU | OK | OK | OK | OK |

Les critères 2 et 3 sont inchangés. Ils se **recouvrent** pour les erreurs de mauvais établissement : ces questions comptent aussi parmi les questions sans page attendue, donc une seule telle erreur fait échouer les deux.

### 4.4 Par langue (A+B ; MRR / Hit@3 ; Derja et arabizi synthétiques)

| Langue | n | B0 | H+S v2 |
|---|---|---|---|
| FR | 80 | 0,642 / 0,725 | 0,653 / 0,738 |
| EN | 60 | 0,533 / 0,600 | 0,544 / 0,650 |
| AR | 60 | 0,632 / 0,700 | 0,644 / 0,717 |
| Derja (synthétique) | 60 | 0,486 / 0,583 | 0,494 / 0,583 |
| Arabizi (synthétique) | 60 | 0,377 / 0,400 | 0,375 / 0,417 |

### 4.5 Par catégorie (A+B ; MRR / Hit@3)

| Catégorie | n | B0 | H+S v2 |
|---|---|---|---|
| Question directe | 250 | 0,597 / 0,672 | 0,597 / 0,680 |
| Suivi (historique de 2 tours) | 70 | 0,340 / 0,386 | 0,376 / 0,443 |

Les suivis sont nettement plus difficiles pour les deux systèmes ; H+S y gagne le plus, sans que l'effectif (70) permette de conclure.

### 4.6 Ressources

GPU : pic 5 310 à 5 396 Mio pour tous les bras (écart sous 300 Mio). RAM libre minimale 3,1 Gio. Aucun appel LLM supplémentaire. Médiane 2,9 à 3,3 s par question.

## 5. Sensibilités et variantes

- **Sans les 29 questions de B à faits équivalents à A** : conclusion inchangée (§4.1).
- **Variante stricte (`confirme` seul), diagnostique uniquement** : encore moins bonne (ΔMRR +0,001 sur A+B ; ΔHit@3 −0,037 [−0,075 ; −0,006] sur B). Elle ne compte pas dans le verdict.
- **Sensibilité « sans les 7 pages incertaines » du plan : non directement mesurable sur AUTO-IND**, car aucune question n'a ces pages comme réponse attendue. Elle n'a pas été évaluée ; la variante stricte est rapportée séparément sans prétendre la remplacer.

## 6. Constat important : le vrai problème n'est pas la hiérarchie

Les deux systèmes refusent de répondre à **29 % des questions avec réponse** (93 sur 320), et à 27 % des questions sans réponse ils répondent quand même (32 sur 120). Le Hit@3 plafonne autour de 0,61 à 0,63. La hiérarchie du mapping déplace très peu ces chiffres ; les gains à chercher sont ailleurs (seuil de refus, couverture du texte indexé, suivis, arabizi), sur la base de questions réelles.

## 7. Limites

- Questions générées par un modèle de 4 milliards de paramètres, qui est aussi celui qui répond : biais possible, recouvrement lexical fort avec les pages.
- Derja et arabizi synthétiques (168 questions par tirage cumulé, rapportées à part).
- 71 pages seulement servent aux questions avec réponse (ISB 184 questions, IIT 136).
- 29 questions de B ont un fait équivalent à une question de A (limite documentée, jamais une règle de rejet) ; A et B ne sont donc pas entièrement indépendants.
- Exactitude factuelle non mesurée : « cite une page attendue » n'est qu'un indicateur de substitution.
- Aucune relecture humaine : le meilleur verdict possible était « validé en évaluation automatisée (non humaine) », et même celui-là n'est pas atteint.
- Colonne p95 du tableau « Ressources » de `AUTO-IND-RESULTATS.md` vide (`None`) : défaut d'affichage ; les p95 des critères sont calculés sur les lignes et corrects.

## 8. Reproductibilité

- Gel : `auto-ind/FIGE-AUTO-IND.json` (version AUTO-IND-v1) et `FIGE-V2.json` ; `python auto-ind/freeze_auto_ind.py --check` et `python freeze_v2.py --check` répondent « GEL INTACT » avant et après la campagne.
- Scripts : `auto-ind/auto_ind_bench.py` (adaptateur du banc gelé), `auto_ind_analysis.py` (analyse), `run_benchmark_campaign.sh` (campagne), empreintes dans `ANALYSE-SHA256.txt`.
- Résultats bruts et rapport machine : `auto-ind/results/` (8 fichiers de passes, `AUTO-IND-RESULTATS.md` et `.json`) ; journal : `auto-ind/campaign.log`.

## 9. Suite recommandée

1. B0 reste en production ; H+S v2 n'est pas poursuivi sous sa forme actuelle.
2. S'attaquer d'abord aux refus à tort et aux réponses données sans page attendue (§6), indépendamment de la hiérarchie.
3. Constituer un jeu de questions d'étudiants réels (mode `shadow` ou relecture humaine) avant toute nouvelle décision d'architecture.
