# Causes des refus à tort de B0 sur AUTO-IND (enquête en lecture seule)

Périmètre : 320 questions avec réponse (tirages A+B), passe `B0-r1`. **Taux réel de refus à tort : 93/320 = 29,1 %** (et non ~41 % : ce chiffre venait d'une division par les réponses données). Aucun benchmark relancé, aucune modification de B0, de la base, du gel ou des résultats.

## Méthode et niveau de preuve
- **Confirmé par trace sauvegardée** : statut, garde (`guard`), mode et classement brut de la recherche (`ranked`) du benchmark.
- **Confirmé par rejeu déterministe** (`replay_pre_llm.py`) : les étapes d'avant le générateur sont rejouées avec le code de production inchangé, le générateur étant remplacé par un bouchon (aucune génération, base en lecture seule). Fidélité vérifiée : même mode recherche/sans recherche sur 320/320, même présence de la page attendue dans la recherche brute sur 259/259. Le rejeu enregistre la sortie de `relevant()`, `preferred()` et `select_evidence()`, que le benchmark ne gardait pas.
- **Hypothèse** : tout ce qui se passe dans le générateur (sortie brute non sauvegardée) ou qui relève de la qualité des questions IA.

## Fréquence des causes (93 refus)
| Cause | n | % | Statut | Exemples |
|---|---|---|---|---|
| C1 Page attendue non récupérée (absente des 7 à 15 documents de la recherche brute) | 23 | 25 % | confirmé | A007, A051, A056, A057, A077 |
| C5 Réponse générée puis rejetée par un contrôle : `unsupported_claim` 11, `off_question` 7, `off_topic` 3, `unsupported_term` 1 | 22 | 24 % | confirmé (le garde est tracé) ; justesse du rejet inconnue | A082, A126, B004, B069, A064, A019 |
| C6 Phrase-preuve dans le contexte final, refus sans garde | 15 | 16 % | confirmé jusqu'au générateur ; cause interne **non déterminée** | A031, A078, A100, A167, A218 |
| C3c Page attendue récupérée puis écartée par `select_evidence()` | 13 | 14 % | confirmé | A009, A035, A090, B068, B220 |
| C4 Page attendue dans le contexte mais fragment retenu sans la phrase-preuve | 10 | 11 % | confirmé (phrase présente dans 2 à 3 autres fragments de la page) | A024, A037, A093, B067 |
| C0 Clarification demandée sans recherche | 9 | 10 % | confirmé (mode `none`) ; règle déclenchante = hypothèse | A069, A118, A144, A188, A193 |
| C3a Page attendue retirée par `relevant()` | 1 | 1 % | confirmé | A216 |

Détails confirmés :
- **C3c** : la similarité de la page attendue est toujours ≥ 0,43 (jamais sous le seuil de 0,30). Elle est écartée parce qu'elle est classée 3e à 10e (par document) alors que `MAX_PASSAGES = 5` et le budget de 6 000 caractères s'appliquent ; pour A009, A090 et B068 (rang 3 à 5, 2 à 3 passages retenus) c'est le budget de caractères, dont la boucle s'arrête (`break`) au premier passage trop long, qui fait perdre les suivants.
- **C4** : **(corrigé après l'expérience contexte)** `one_per_document` garde déjà jusqu'à 2 fragments par document (`CHUNKS_PER_DOCUMENT = 2`), fusionnés ; la phrase-preuve n'est dans aucun des deux. Elle figure pourtant dans la recherche brute pour 5/10 cas (4/10 après `preferred()`) ; pour les 5 autres, le fragment qui la porte n'a jamais été récupéré.
- **Contraste** : la phrase-preuve est dans le contexte final pour 118/227 des questions répondues contre 24/93 des refusées ; elle n'est donc ni nécessaire (57 réponses sans elle) ni suffisante (C6).

## Où les refus se concentrent
| Coupe | Refus / total |
|---|---|
| Derja (synthétique) | 27/60 (45 %) |
| Arabizi (synthétique) | 20/60 (33 %) |
| Arabe | 17/60 (28 %) |
| Français | 17/80 (21 %) |
| Anglais | 12/60 (20 %) |
| Suivis (2 tours) | 26/70 (37 %) contre directes 67/250 (27 %) |
| Page attendue IIT | 43/136 (32 %) ; ISB 50/184 (27 %) |
| Tirage A / B | 25 % / 33 % |

- Dérivé des causes : C1 concentre Derja + arabizi (14/23) et les suivis (11/23) ; C3c touche surtout ISB (10/13) ; C0 touche surtout IIT (7/9) et l'arabe (4/9) ; C5 est réparti partout (IIT 11, ISB 11).
- Les suivis n'ont jamais C0 ni C6 : leurs échecs sont la recherche (C1 11, C3c 5, C4 3) et les contrôles (C5 7).
- Limite : une partie des refus peut venir de questions IA ambiguës ou trop vagues (ex. A100 « nombre total d'étudiants ISB acceptés à l'étranger »). Non quantifiable sans relecture humaine.

## Trois améliorations prioritaires (sans nouveau modèle, sans GPU supplémentaire)
1. **Assemblage du contexte (C3c + C4, 23 refus, 25 %)** : cause confirmée et déterministe. Pistes minimales : remplacer le `break` du budget par `continue` ou tronquer le passage trop long ; relever `MAX_PASSAGES` dans la limite des 4 096 tokens ; garder 2 fragments par document, ou le fragment qui recouvre le mieux la question. Risque à mesurer : plus de réponses données à tort (27 % déjà sur les questions sans page).
2. **Rappel de la recherche pour dialectes et suivis (C1, 23 refus, 25 %)** : Derja/arabizi et suivis en sont l'essentiel. Piste (hypothèse) : seconde requête vectorielle en français via un glossaire déterministe (comme le fait déjà `search_query` pour l'arabe) et ancrage du suivi sur la question précédente. Les causes exactes (embedding, vocabulaire, pages génériques) restent à établir au rejeu.
3. **Contrôles et refus du générateur (C5 + C6, 37 refus, 40 %)** : le plus gros volume, mais cause non établie. Étape 1 sans risque : journaliser, pour chaque rejet, la réponse candidate, la phrase retenue ou refusée par `grounded_claims` / `verification.addresses` et la sortie brute du générateur, afin de dire si le rejet était justifié. Aucune modification de seuil avant cette mesure.
Hors top 3 : C0 (9) à examiner avec `unknown_words` / `is_incomplete` ; limite haute de chaque levier = nombre de refus de sa catégorie (aucune prévision de gain).

## Expériences isolées proposées (B0 reste la référence)
- Banc de rejeu `replay_pre_llm.py` étendu : variantes (1) et (2) évaluées **sans génération** sur « phrase-preuve dans le contexte » pour les 320 questions avec réponse, et sur la présence de pages hors sujet pour les 120 questions sans réponse ; copie de la logique dans un module d'expérience, jamais dans `answering.py`.
- Seulement si le contexte s'améliore : une passe de génération limitée aux questions modifiées, sur un nouveau tirage, avec les critères figés 2 et 3 (réponses à tort) comme garde-fou.
- Pour (3) : une passe de journalisation sur les 93 refus uniquement, après accord.

## Limites
Rejeu = une exécution déterministe de l'amont du générateur ; le générateur lui-même (non déterministe) n'est pas rejoué ; questions d'origine IA, Derja et arabizi synthétiques ; pas de relecture humaine.

Fichiers : `trace_analysis.py`, `replay_pre_llm.py`, `classify.py`, `details.py`, `details2.py`, `refus-B0-traces.json`, `replay-pre-llm.json`, `causes-refus.json`.
