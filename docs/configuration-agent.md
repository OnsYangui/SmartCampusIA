# SA-67 — Configuration de l’assistant

La configuration contrôle le registre et les sources côté Backend. Le catalogue, les conditions d’admission, les tarifs et les documents RAG correspondent à des connecteurs prédéfinis.

## API

Les administrateurs et responsables académiques actifs peuvent consulter la configuration. Les écritures globales sont réservées aux administrateurs actifs, avec le jeton `X-CSRF-Token` prévu par le projet.

| Méthode | Route | Contrat |
| --- | --- | --- |
| GET | `/api/v1/manage/agent/configuration` | Révision, activation globale, catégories autorisées, outils et sources. |
| GET | `/api/v1/manage/agent/tools` | Outils prédéfinis, rôles, sources, schémas d’arguments et disponibilité. |
| GET | `/api/v1/manage/agent/sources` | Connecteurs prédéfinis et disponibilité. |
| PATCH | `/api/v1/manage/agent/tools/{tool_id}` | `revision` et `enabled`. |
| PATCH | `/api/v1/manage/agent/sources/{source_id}` | `revision` et `enabled`. |
| PATCH | `/api/v1/manage/agent/configuration` | `revision` et au moins un champ parmi `enabled`, `audiences`, `tools` et `sources`. Mise à jour atomique. |

Exemple de mise à jour groupée après lecture de la révision 3.

```json
{
  "revision": 3,
  "tools": {"get_program_fees": false},
  "sources": {"rag_documents": false}
}
```

Chaque PATCH renvoie la configuration actualisée. Un accès sans session renvoie 401. Un rôle insuffisant ou un jeton CSRF absent renvoie 403. Une révision périmée renvoie 409 et invite à relire la configuration. Les paramètres inconnus ou incohérents renvoient 422. Une panne du stockage renvoie 503.

Les quatre sources acceptées sont `catalogue`, `admission`, `fees` et `rag_documents`. Les catégories correspondent au visiteur et aux quatre rôles existants. Cette liste peut restreindre les droits propres à chaque outil. Le chat actuel utilise la catégorie `visitor`. La révision 0 active les outils et sources prédéfinis. La date et l’auteur sont nuls jusqu’à la première modification.

## Application des règles

`enabled` représente le réglage demandé et `available` la disponibilité après contrôle de l’activation globale et des dépendances. Les tarifs et conditions utilisent le catalogue pour identifier la formation. Le registre déduit les sources d’une consultation groupée de ses arguments validés. Les permissions, quotas et confirmations SA-63 continuent de s’appliquer.

Chaque tour de chat et chaque invocation du registre lisent l’état validé en base. Le chat relit aussi cet état avant de lancer une recherche documentaire ou un repli documentaire, y compris après un appel catalogue. Une réponse mixte conserve les résultats métier déjà obtenus et leurs citations si la recherche documentaire est bloquée. Une recherche déjà entamée peut se terminer.

## Persistance et Dashboard

Chaque changement ajoute dans `audit_logs` une révision complète signée par l’identifiant de l’administrateur. Un verrou transactionnel sérialise les modifications. La comparaison de la révision empêche un formulaire ancien d’écraser un changement. Cette configuration globale et peu fréquemment modifiée réutilise le journal en ajout seul et son index d’auteur. Elle ne requiert aucune migration.

L’intégration prévue se situe dans le [suivi de l’assistant](../apps/frontend/app/dashboard/assistant/page.tsx). Un formulaire administrateur pourra afficher séparément le réglage demandé et la disponibilité, envoyer la révision lue puis recharger les données après un 409. Le responsable académique pourra afficher le même état en lecture seule.
