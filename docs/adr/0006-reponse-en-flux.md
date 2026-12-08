# ADR 0006 — Réponse de l'assistant en flux

Statut : accepté (2026-12-07). Tâches T14 et T15.

## Décision

- `POST /api/v1/sessions/{id}/messages` (contrat SA-5), corps `{"message": "…"}`, réponse
  `text/event-stream`. `POST /api/v1/chat` reste inchangé. Mêmes contrôles : cookie visiteur,
  propriété de la conversation, limitation de débit.
- Événements : `stage` (`searching`, `queued`, `writing`), `delta` (`{"text"}`), puis `final`
  (même objet que `/chat`, qui **remplace** les `delta`) ou `error` (`{"status", "message"}`).
- Un `delta` est une phrase terminée qui cite un extrait montré au modèle, sans chiffre ni lien
  absent des extraits, sans recopie des règles ni consigne. La première phrase refusée arrête la
  diffusion. La validation complète reste celle de `answering.parse_answer`.
- Le schéma JSON demandé au modèle et l'invite sont inchangés (configuration évaluée).
- Une génération à la fois, file de 8, attente de 45 s au plus, sinon 503 avec `Retry-After`
  (`LLM_MAX_CONCURRENT`, `LLM_MAX_QUEUE`, `LLM_QUEUE_TIMEOUT_SECONDS`). La file est en mémoire :
  valable pour un seul processus backend.
- Le bouton Arrêter ferme la requête, ce qui interrompt la génération. La question reste dans la
  conversation, sans réponse ni trace.
- `Cache-Control: no-cache, no-transform` : sans cela le proxy Next pourrait retenir le flux.

## Critères d'acceptation révisés

Les réponses validées et un retour immédiat priment sur l'envoi précoce de mots non vérifiés :

1. un indicateur d'étape est visible en moins de 1 s après l'envoi (test navigateur) ;
2. aucun texte non vérifié n'est affiché ;
3. la réponse validée remplace le texte provisoire ; une réponse refusée disparaît ;
4. le bouton Arrêter interrompt la génération.

## Constat à l'origine de la révision

Modèle réel chargé, 6 questions : une seule a diffusé du texte avant la fin (3,4 s sur 6,7 s) ; les
autres ont répondu en 3,1 à 3,9 s. Le modèle répond le plus souvent en une phrase et cite à la fin :
l'ancien critère « premier texte en moins de 1,5 s » imposait d'afficher du texte non vérifié.

## Amendement (2026-12-07)

Les phrases ne sont plus diffusées au fil de l'eau : certains contrôles ne sont possibles que sur la réponse complète. Les événements `stage` et `final` et l'arrêt sont conservés.
