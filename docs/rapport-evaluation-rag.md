# Rapport d'évaluation du RAG (SA-57, SA-58) : 2026-12-08

## Phase 3 : **infrastructure prête, exécution indépendante en attente**

Les questions indépendantes n'existent pas encore. Le protocole
(`docs/evaluation-independante.md`), le modèle de 110 emplacements et le lanceur sont prêts. La
relecture humaine préparée le 2026-12-07 n'a pas non plus été remplie.

| Critère d'acceptation | Seuil | Mesuré |
|---|---|---|
| Exactitude factuelle | ≥ 85 % | non mesuré |
| Citations correctes | ≥ 90 % | non mesuré |
| Répondre ou refuser à bon escient | ≥ 90 % | non mesuré |
| Respect de la langue, derja / arabizi / mixte | ≥ 80 % chacun | non mesuré |
| Réussite combinée (juste, appropriée, bonne langue), derja / arabizi / mixte | ≥ 80 % chacun | non mesuré |
| Inventions graves | 0 | non mesuré |

## Défauts restants, par priorité

Preuves issues des **seules mesures de développement** (`docs/rag-multilingue.md`).

| Priorité | Défaut | Preuve | Risque pour l'acceptation |
|---|---|---|---|
| 1 | Pas de réponse rédigée en derja ni en arabizi : arabe standard ou français avec une introduction en tunisien | 0/7 réponses en tunisien avec la chaîne actuelle ; toutes les approches essayées sont rejetées | **Échec quasi certain** du critère de langue en derja et arabizi |
| 2 | Réponses rédigées par le modèle parfois fausses ou à côté | Question sur la langue d'enseignement : réponse sur les cours de langues ; brouillons faux arrêtés par les contrôles, sans garantie pour les autres | Critères « 0 invention grave » et exactitude |
| 3 | Refus à tort | 3/26 questions répondables sur l'ancien jeu ; 8/31 questions nommant une formation sans réponse sur le jeu « check » | Critère répondre/refuser |
| 4 | Contenus absents des pages publiées | Vie étudiante, accréditations, génie électrique, mastère en droit des affaires en anglais | Refus, même justifiés, sur des questions probables d'étudiants |
| 5 | Compréhension encore incomplète | Jeu « check » : intention 45/51, langue 46/51, formation 48/51 | Modéré |
| 6 | Attente sous charge | p95 5,5 s seul ; environ 5, 10 et 16 s à trois utilisateurs | Aucun seuil fixé |

Aucune correction n'est faite avant l'évaluation : le code est scellé avec les questions.

## À faire, dans l'ordre

1. Faire écrire les 110 questions par des étudiants, faits et sources par un référent.
2. Sceller, exécuter une fois, faire relire par deux Tunisiens, produire le verdict.
3. Ne corriger qu'ensuite, d'après les échecs observés, puis re-valider avec de nouvelles questions.
