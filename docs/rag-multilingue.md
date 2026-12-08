# Assistant RAG multilingue : état au 2026-12-08 (SA-53, SA-54, SA-55, SA-58)

**Non validé :** ni l'exactitude factuelle ni l'acceptation multilingue n'ont fait l'objet d'une
validation indépendante. **La génération naturelle en derja et en arabizi reste non résolue.**
Tous les chiffres ci-dessous sont des mesures de développement. **L'acceptation indépendante
du RAG est en attente.**

## Ce qui a changé

- Formations et niveaux reconnus en arabe, derja et arabizi ; en dernier recours par les
  consonnes du nom, seulement quand le message parle d'études et qu'un seul domaine convient.
- Les pages du niveau et du domaine demandés remontent dans le classement ; aucune n'est retirée.
- Détection d'intention élargie (avec des exemples « aucune de ces intentions »), détection de
  langue, changement de formation en cours de conversation.
- Une période (par mois, par an, au total) que la page ne donne pas est retirée de la réponse.
- Vecteurs des exemples d'intention mis en cache (731 ms → 27 ms pour cette étape).
- Mémoire GPU : `LLAMA_ARG_IMAGE_MAX_TOKENS=64` (modèle 7,9 → 3,0 Go, mêmes réponses).
- Recall@K corrigé : le dénominateur est le nombre de pages attendues publiées, quel que soit K.

## Résultats de développement

Questions écrites par Claude avant les changements, `questions_dev_phase2.json`, jeu « check »
(51 questions, non consulté pendant la mise au point, mais **pas indépendant**).

| Mesure | Avant | Après |
|---|---|---|
| Intention correcte | 34/51 | 45/51 |
| Langue correcte | 39/51 | 46/51 |
| Formation correcte | 43/51 | 48/51 |
| MRR | 0,76 | 0,94 |
| Recall@1 / @3 / @5 | 0,48 / 0,65 / 0,68 | 0,61 / 0,79 / 0,82 |
| Réponses citant une page du domaine | 16/31 | 22/31 |
| Répondu / refusé / précision demandée | 22 / 24 / 5 | 28 / 18 / 5 |
| Temps médian / p95 | 2,4 / 5,5 s | 2,0 / 5,5 s |

Jeu de 40 questions tunisiennes plus ancien : MRR 0,87 inchangé, 0/14 réponse là où il faut
refuser, refus à tort 2 → 3 (l'ancienne réponse perdue était fausse).

## Approches rejetées

| Approche | Raison |
|---|---|
| Génération directe, règles ou exemples en derja/arabizi | Sens altéré ou beaucoup moins de réponses |
| Adaptation libre d'une réponse française | Sens altéré |
| Adaptation contrôlée (faits verrouillés, phrase par phrase) | Arabe standard, marocain ou texte cassé, accepté par les contrôles |
| Réécriture de la question par le modèle | Établissements inventés |
| Domaine le plus proche par embedding | 5/10, surtout là où la recherche réussissait déjà |
| Recherche par mots-clés (poids > 0), reclassement par modèle | Sans gain pour l'arabizi ; latence |
| `OLLAMA_NUM_PARALLEL=2` | Attente moyenne plus longue |

Les réponses en derja sont donc en arabe standard, celles en arabizi en français, avec une
introduction en tunisien.

## Limites

- Les textes fixes en arabe, derja et arabizi ne sont pas relus (`validated: []`).
- « Les cours sont en français ou en anglais ? » (arabizi) reçoit une réponse à côté.
- Certaines tournures sont encore manquées (« how pricey? »).
- Vérification inchangée : 3 rejets de pertinence sur 55, dont un clairement à tort.
- Contenus absents des pages : vie étudiante, accréditations, page de génie électrique.
- Trois utilisateurs simultanés attendent environ 5, 10 et 16 s.

## Reste à faire par des personnes

1. Jeu d'acceptation écrit par quelqu'un qui n'a pas vu ce travail, idéalement des étudiants.
2. Relecture tunisienne des réponses et des textes fixes.
3. Vérification factuelle des réponses par l'établissement.
