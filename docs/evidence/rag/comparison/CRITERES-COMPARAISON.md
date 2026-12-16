# Critères figés de la comparaison B0 / H / H+S / A (écrits le 2026-12-13, avant toute mesure)

Statut : **comparaison de développement**. Elle ne décide aucun changement de production. Elle désigne
l'architecture qui mérite une validation indépendante. B0 reste en production.

## Données et équité
- Même corpus (`smartcampus_demo`, 93 pages, 495 fragments courants), mêmes embeddings `bge-m3`, même
  générateur `qwen3.5:4b` (température 0), mêmes contrôles de réponse (`answering.answer`), même GPU
  (RTX 3050 6 Go), transaction en lecture seule. Seule l'étape de recherche (`answering.search`) change.
- Mapping : `mapping-final.csv` (36 confirmées, 13 probables, 3 ambiguës) appliqué **en mémoire**.
- Questions : (1) `questions_dev_official.json`, 80 questions, **déjà exposées et déjà utilisées pour régler
  la chaîne** : preuve de développement seulement ; (2) `questions_hierarchy_dev.json`, 60 sondes écrites par
  l'assistant (hachage `questions_hierarchy_dev.sha256`) : non indépendantes. Aucune n'est une preuve
  indépendante.

## Bras
| Bras | Recherche |
|---|---|
| B0 | production, inchangée |
| H | branche déterminée par règles, puis classement lexical (full-text) **dans** la branche, sans vecteurs ; sans branche reconnue : lexical sur l'établissement |
| H+S (a) | branche déterminée par règles, recherche vectorielle **limitée** à la branche + pages d'établissement ; repli sur B0 si branche inconnue ou moins de 2 résultats |
| H+S (b) | résultats de B0, pages de la branche remontées, rien retiré |
| A | un appel de qwen3.5:4b planifie (établissement, niveau, formation), puis H+S (a) ; un second appel seulement si la meilleure similarité < 0,45 ; 2 appels au plus |

Variante de statut : **stricte** (pages `confirme` seulement dans la branche) ; sensibilité : `confirme + probable`.
Les pages `ambigu` ne sont dans aucune branche.

## Mesures
- Recherche : Hit@1/3/5, MRR (page attendue = au moins une des pages du nœud, ou `gold_docs` du jeu de 80).
- Réponse : statut `answered`, citation d'une page attendue (parmi les réponses données), refus à tort,
  réponse à tort (questions sans page attendue).
- **Attribution à un mauvais établissement** : (i) sondes `wrong_school` : réponse affirmative = échec ;
  (ii) toute question nommant un établissement : une page de l'autre établissement dans les 3 premiers
  résultats.
- Langues : FR, EN, AR, DERJA, ARABIZI, MIX séparées.
- Coût : latence p50/p95 par question (recherche + génération), appels LLM, mémoire GPU, RAM libre.
- Exactitude factuelle : **non mesurable automatiquement** sur ce jeu (pas de faits attendus). Elle est
  approchée par « cite une page attendue » et les contrôles existants, et un échantillon est écrit pour relecture
  humaine. Aucun score factuel n'est inventé.
- Écarts appariés contre B0 : bootstrap 95 % (4 000 tirages, graine 42). B0 est exécuté deux fois pour
  mesurer le bruit.

## Règle : un bras mérite la validation indépendante seulement si **toutes** les conditions tiennent
1. MRR et Hit@3 : écart apparié contre B0 avec borne basse IC 95 % ≥ 0 sur les questions avec réponse
   (80 + sondes), et gain moyen d'au moins 0,03 de MRR (le bruit de B0 vs B0 est mesuré et doit être inférieur).
2. Sondes `wrong_school` : pas plus de réponses affirmatives que B0.
3. Questions sans page : pas plus de réponses que B0.
4. Citations d'une page attendue (parmi les réponses) : pas plus de 2 points sous B0.
5. Aucune langue ne perd plus de 3 points de Hit@3 (petits effectifs : lecture indicative).
6. Latence p95 : au plus B0 + 0,3 s pour un bras sans LLM, B0 + 2,5 s pour A ; mémoire GPU supplémentaire
   au plus 300 Mio.
7. Complexité : à résultat équivalent, le plus simple (B0 < H+S(b) < H+S(a) < H < A).
Aucun bras remplissant 1 à 7 ⇒ B0 reste, et ce résultat est consigné tel quel.

## Limites déclarées d'avance
Jeux exposés ou écrits par l'assistant ; 93 pages ; effectifs par langue petits ; exactitude factuelle non
mesurée automatiquement ; mapping de 13 pages probables ; génération non strictement déterministe d'une
exécution à l'autre.
