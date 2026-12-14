# Expérience 1 : assemblage du contexte de B0 (C3c et C4) — avant génération

Script : `exp_context.py` (isolé, déterministe, générateur remplacé par un bouchon, base en lecture seule, mêmes sorties de recherche pour toutes les variantes, fenêtre de 4 096 tokens appliquée par la vraie boucle `room_for_history`). Résultats : `exp-context-results.json`. Production, gels et benchmarks inchangés.

## Correction de prémisse
B0 garde **déjà** jusqu'à 2 fragments par document (`CHUNKS_PER_DOCUMENT = 2`). La variante « 2 fragments par document » (V2L) est donc identique à B0 sur les 440 questions (vérifié). Mon rapport précédent se trompait sur ce point (corrigé dans `RAPPORT-CAUSES-REFUS-B0.md`). V2 a donc été redéfinie : mêmes 2 fragments, mais choisis par similarité plutôt que par ordre d'arrivée.

## Résultats : phrase-preuve présente dans le contexte final
| Groupe | n | B0 (V0) | V1 saut du passage trop long | V2 choix par similarité | V3 = V1+V2 |
|---|---|---|---|---|---|
| C3c | 13 | 0 | 0 | 0 | 0 |
| C4 | 10 | 0 | 0 | 0 | 0 |
| Autres refusées | 70 | 24 | 24 | 24 | 24 |
| Toutes avec réponse | 320 | 142 | 143 | 142 | 143 |
| Page attendue dans le contexte (C3c) | 13 | 0 | 1 | 0 | 1 |

- Régressions (phrase-preuve perdue) : 0 pour V1, V2 et V3. Gain : +1 sur 320 pour V1 et V3, hors C3c et C4. V2 est identique à B0 partout (l'ordre d'arrivée est déjà l'ordre de similarité).
- Contexte (259 questions où la recherche a lieu) : V0 4 470 caractères, V1/V3 4 697 ; tokens restants dans la fenêtre : moyenne 727 (V0) contre 609 (V1/V3), minimum 11 dans tous les cas ; fenêtre tronquée sur 5 questions (V0) contre 7 (V1/V3).
- Témoins négatifs (120) : V2 ne change aucun contexte. V1/V3 modifient 20/120 contextes (27 documents ajoutés, 2 787 contre 2 690 caractères en moyenne) ; la facette absente du corpus n'apparaît dans aucun contexte et la page du vrai établissement n'apparaît dans aucun (0 → 0). Cela ne prouve pas l'absence de réponse non fondée : aucune génération n'a eu lieu.

## Pourquoi si peu de gain
- **C3c** : la page attendue est classée 3e à 10e et coupée surtout par la limite de 5 documents (rang 6 à 10 pour 10 cas sur 13), pas par le budget de caractères ; sauter un passage trop long ne la ramène pas. Plafond : phrase-preuve présente parmi les passages disponibles pour 7/13 seulement.
- **C4** : la phrase-preuve n'est dans aucun des 2 fragments retenus ; elle n'est même pas dans la recherche brute pour 5/10 cas (plafond de toute sélection : 4/10 après `preferred()`). Le levier est la recherche, pas l'assemblage.
- **Fenêtre déjà saturée** : 11 tokens restants au minimum, 727 en moyenne ; relever la limite de passages demande de réduire la taille de chaque passage.

## Recommandation
**Aucun candidat retenu** : V1/V3 apportent +1 sur 320 sans régression mesurée, au prix de contextes plus longs sur 20 questions sans réponse ; ce n'est pas une amélioration étayée. V2 n'apporte rien. Rien n'est intégré.

Suite possible (non lancée) : (a) variante à limite de documents relevée avec réduction déterministe de chaque passage aux phrases les plus proches de la question, pour rester dans les 4 096 tokens ; (b) pour C4, vérifier pourquoi le fragment portant le fait n'est pas récupéré (limite de 16 passages, requête). Même méthode, sans génération.

Limites : questions IA ; le rejeu ne mesure que la présence de la phrase-preuve dans le contexte, pas la réponse du générateur ni les réponses non fondées.
