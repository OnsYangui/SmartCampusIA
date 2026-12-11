# SA-61 — Choisir l’architecture agentique

Statut : décision proposée pour revue. Base analysée : `develop` à `249d400`.

## 1. Contexte et objectifs

L’assistant doit comprendre les questions des candidats, utiliser le catalogue pour les formations, les conditions d’admission et les tarifs publiés, et consulter le RAG pour les informations documentaires. Une demande peut nécessiter les deux sources. Le chantier SA-61 à SA-63 porte sur l’orchestration. Le chantier SA-65 à SA-67 porte sur l’orientation et la configuration des outils. SA-61 fixe la décision d’architecture et les responsabilités.

## 2. Architecture actuelle

- **Entrées FastAPI.** [chat.py](../apps/backend/app/api/routes/chat.py) expose `POST /api/v1/chat` en JSON et `POST /api/v1/sessions/{session_id}/messages` en SSE. Les deux routes vérifient le visiteur, le périmètre de conversation et le débit, puis appellent `answering.answer`. SSE publie les étapes `searching`, `queued` et `writing` lorsqu’elles sont atteintes, puis `final` (même `ChatResponse`) ou `error`. Fermer la connexion annule la tâche. Voir l’[ADR de réponse en flux](adr/0006-reponse-en-flux.md), notamment son amendement.
- **Orchestration et génération.** [answering.py](../apps/backend/app/services/answering.py) traite les salutations, les demandes vagues et certaines réponses déterministes, exploite le contexte de conversation et tente un classement d’intention par embeddings en repli. Si nécessaire, il sélectionne les passages puis demande une réponse à Ollama via [chat.py](../apps/backend/app/services/chat.py). Le modèle par défaut est `qwen3.5:4b`. La [file de génération](../apps/backend/app/services/llm_gate.py) limite la concurrence par processus.
- **Connaissances métier et documentaires.** [knowledge.py](../apps/backend/app/services/knowledge.py) assemble des réponses à partir de données structurées et de pages publiées. Le parcours actuel comprend notamment des replis documentaires pour les frais. Les [routes du catalogue](../apps/backend/app/api/routes/catalog.py) exposent les formations, les conditions et les tarifs. Le [service catalogue](../apps/backend/app/services/catalog.py) applique les règles de publication et de validité métier.
- **Recherche.** PostgreSQL stocke les données métier et les fragments documentaires. [retrieval.py](../apps/backend/app/services/retrieval.py) recherche les fragments courants dans pgvector avec des embeddings BGE-M3 et un classement vectoriel HNSW. La branche lexicale existe dans la requête avec un poids configuré à zéro. La recherche filtre la publication, la validité et, selon la demande, l’établissement ou la formation.
- **Citations et vérification.** `answering.parse_answer` contrôle la réponse structurée et les citations vers les passages fournis. Le pipeline applique aussi des contrôles de cohérence, notamment sur les montants et les périodes. [verification.py](../apps/backend/app/services/verification.py) peut vérifier des affirmations et la pertinence selon la configuration. Le Backend construit les citations et enregistre les références aux fragments ainsi que des traces. SSE livre le texte à l’issue de ces contrôles.

Le prototype de `stash@{0}` a été lu via les objets Git. Il expose à Ollama un registre avec l’outil `get_admission_requirements` lorsque des termes d’admission sont détectés dans le message ou l’historique. Le Backend valide le nom et les arguments, résout la formation, exige une correspondance exacte et unique et traite les cas ambigus ou indisponibles. Il peut transmettre à Ollama un résultat typé et ses métadonnées pour une seconde génération. Le prototype vise l’ancienne route JSON et une ancienne version du catalogue. Il fournit un exemple de contrat d’outil, de clarification et de provenance à rapprocher du pipeline JSON/SSE et des règles de publication actuels.

## 3. Comparaison des approches

Les nombres ci-dessous concernent les générations ou jugements par Ollama. Les embeddings, les lectures PostgreSQL et l’attente en file sont des coûts distincts. Ces estimations décrivent des chemins d’exécution et ne proviennent d’aucune mesure SA-61.

| Critère | Sélection directe par Ollama | Routage entièrement Backend | Hybride pilotée par le Backend |
| --- | --- | --- | --- |
| Complexité | Déclaration des outils, validation des réponses et gestion du cycle modèle → outil → modèle. | Règles et priorités explicites à maintenir pour chaque cas. | Règles pour les cas clairs et proposition typée pour les cas ambigus, avec une politique de validation commune. |
| Coût | Charge GPU et contexte supplémentaires sur les appels d’outil. | Charge GPU minimale pour le routage, effort de maintenance des règles multilingues. | Charge GPU concentrée sur les demandes ambiguës et les réponses qui exigent une synthèse. |
| Nombre d’appels | Typiquement 2 pour un résultat reformulé, 1 si le premier retour suffit pour clarifier, plus les vérifications éventuelles. | 0 pour routage et réponse déterministe. Un parcours RAG peut demander 1 génération, un nouvel essai linguistique et des jugements selon la configuration. | 0 pour les cas déterministes, jusqu’à 1 appel de routage si nécessaire, puis le budget de réponse et de vérification du parcours retenu. |
| Latence attendue | Deux générateurs successifs sur le chemin critique d’une consultation reformulée. | Chemin court pour le catalogue. Attente et recherche sur le chemin RAG. | Chemin court pour le catalogue et surcoût de routage en cas d’ambiguïté. Les lectures indépendantes peuvent se chevaucher. |
| Performances | Débit sensible aux requêtes concurrentes et au nombre d’outils exposés. | Débit de routage prévisible. Couverture linguistique liée aux règles et aux embeddings. | Débit dépendant du taux de repli vers Ollama, avec maintien des chemins courts. |
| Fiabilité | Sensible aux outils omis et aux arguments plausibles mais erronés. | Décisions répétables. Davantage de clarifications si le vocabulaire ou le contexte échappent aux règles. | Décisions métier répétables et meilleure couverture attendue sur les formulations difficiles, à vérifier. |
| Sécurité | Les propositions du modèle doivent toutes franchir un contrôle Backend. | Surface réduite grâce aux chemins et paramètres définis côté Backend. | Même contrôle Backend sur tous les chemins et ensemble restreint de propositions admissibles. |
| Maintenance | Requalifier les performances lors d’un changement de modèle, d’invite ou de schéma. | Tester les interactions entre règles à chaque nouvelle intention. | Faire évoluer les contrats d’outils et la politique indépendamment du modèle, avec des tests aux frontières. |
| Compatibilité RAG | Risque de recréer le routage ou d’appeler la génération avant la sélection des preuves. | Réutilise directement le pipeline et les contrôles actuels. | Conserve le pipeline documentaire et ajoute un arbitrage des sources avant de répondre. |

## 4. Architecture retenue

Retenir l’approche hybride. Les parcours déterministes existants restent prioritaires, avec une consultation structurée directe pour les demandes claires. Si la demande reste ambiguë après exploitation du contexte, l’agent peut proposer une intention, des sources et des arguments dans un schéma fermé, ou une question de clarification. Le Backend valide la proposition et décide de l’exécution. Une proposition invalide ou insuffisante conduit à une clarification ou à une abstention.

Réutiliser le catalogue, le pipeline documentaire et la file Ollama existants. Une intégration interne aux services métier est possible si elle applique les mêmes règles que les routes publiques. Le nombre d’appels de routage est borné à un par demande. Les budgets des recherches, de la synthèse et des vérifications restent à fixer avec le partenaire avant implémentation.

## 5. Fonctionnement proposé

```mermaid
flowchart TD
    A["Question JSON ou SSE"] --> B["FastAPI : session, débit et contexte"]
    B --> C{"Intention et périmètre clairs ?"}
    C -->|Oui| E["Backend : valide le plan et les droits"]
    C -->|Non| D["Agent : propose un plan ou une clarification"]
    D --> E
    E -->|Plan insuffisant| H["Clarification ou abstention"]
    E -->|Catalogue ou demande mixte| F["API métier : données publiées"]
    E -->|Documents ou demande mixte| G["RAG : passages et citations"]
    E -->|Action d’écriture future| J["Vérification des droits et confirmation explicite"]
    J -->|Accord et droits valides| K["Backend : opération métier autorisée"]
    J -->|Refus ou autorisation absente| H
    F --> I["Backend : attend les sources requises, arbitre et vérifie"]
    G --> I
    K --> I
    I --> L["Réponse JSON ou événement SSE final"]
    H --> L
```

## 6. Responsabilités

| Composant | Responsabilité |
| --- | --- |
| Agent | Interpréter le besoin et la langue, extraire les indications données par le candidat, proposer la source et les arguments ou formuler une clarification. Reformuler les résultats et expliquer une recommandation à partir des faits validés. |
| Backend | Déterminer l’identité, le périmètre et les outils admissibles. Résoudre les identifiants à partir du catalogue, valider les arguments et permissions avant chaque appel, imposer des délais et des plafonds, gérer les erreurs et arbitrer les sources. Construire les citations, vérifier la réponse et assurer le même contrat JSON/SSE. |
| RAG | Rechercher et classer les extraits documentaires publiés et valides. Fournir les passages, la version, la page ou section et le lien disponible. Appliquer les vérifications documentaires existantes. |
| API métier | Fournir les formations, conditions d’admission et tarifs publiés applicables. Appliquer les règles de visibilité, de validité et de périmètre. Renvoyer les faits structurés et la provenance disponible, ainsi que les cas d’absence ou d’ambiguïté. |

## 7. Sources, contradictions et erreurs

Sur une question mixte, le Backend sépare les faits de catalogue des faits documentaires. Il ancre les deux recherches sur la même formation, le même établissement et la période pertinente. Il résout d’abord le périmètre si le RAG en dépend. Une fois le périmètre fixé, les lectures indépendantes peuvent être parallélisées avec des sessions distinctes si elles accèdent à PostgreSQL. Par exemple, une question sur le tarif et les pièces d’inscription combine le tarif applicable du catalogue et la liste des pièces attestée par un document.

Pour un même fait, comparer le périmètre, les dates et, pour les tarifs, la devise, le public et la périodicité. Un tarif ou une condition d’admission applicables et publiés dans le catalogue priment pour leur champ métier. Si un document de même portée diverge, citer la donnée applicable et signaler l’écart avec sa provenance pour revue. Pour une procédure documentaire, s’appuyer sur les passages publiés de portée pertinente. Si deux sources de même autorité se contredisent ou si la portée reste incertaine, suspendre l’affirmation concernée et demander une précision ou une validation. Un document peut être présenté pour son contenu propre, avec sa portée, lorsqu’un champ officiel manque au catalogue.

| Situation | Réponse attendue |
| --- | --- |
| Formation ou établissement ambigu | Proposer les choix établis par le catalogue et attendre la précision. |
| Donnée officielle absente ou expirée | Préciser le champ impossible à confirmer. Citer les autres faits vérifiables. |
| Source indisponible ou délai dépassé | Répondre sur la partie indépendante avec ses citations et signaler l’indisponibilité. Pour un échec global, utiliser le contrat d’erreur JSON/SSE existant, notamment 503 ou 504 selon la cause. |
| Proposition d’outil invalide, appel répété ou interdit | Refuser l’exécution et produire une clarification ou une réponse d’indisponibilité adaptée. |
| Citation invalide ou affirmation non étayée | Retirer l’affirmation ou s’abstenir. Émettre uniquement la réponse contrôlée côté SSE. |

## 8. Validations humaines et sécurité

- Le candidat confirme explicitement toute future action de modification métier après avoir vu l’opération et ses paramètres, par exemple la formation et le dossier d’une préinscription. Si le contexte ou les paramètres changent, demander une nouvelle confirmation. Le Backend vérifie à nouveau les droits et les règles métier avant l’exécution, y compris sur les [routes de préinscription](../apps/backend/app/api/routes/applications.py). Une recommandation ou une vérification de prérequis ne vaut pas validation d’admission.
- Le responsable académique compétent valide ou corrige les informations contradictoires et les règles d’admission non établies. La publication suit le circuit métier. Le partenaire RAG et le responsable métier relisent des réponses mixtes avant acceptation.
- Le Backend traite les messages, les extraits et les retours d’outils comme des données. Il décide des autorisations à partir de la session, de la liste d’outils autorisés et des règles métier. Il valide les arguments, borne les répétitions et journalise l’outil, la décision et le résultat utile au diagnostic avec un minimum de données personnelles.

## 9. Limites et risques

Les formulations multilingues et les suivis elliptiques peuvent produire une mauvaise intention ou une mauvaise entité. Les évaluations doivent couvrir notamment le français, l’arabe, la derja et l’arabizi. Une citation valide peut encore couvrir une portée voisine ou une version ancienne. Le juge actuel dans `verification.py` accepte par défaut une affirmation lorsque son propre appel échoue. Pour les faits métier critiques, la réponse proposée repose sur les valeurs structurées validées. En cas d’échec d’un contrôle nécessaire à une synthèse, la réponse se limite aux faits directement établis. Les tests doivent inclure les conflits de périodes tarifaires, les homonymes et les sources expirées. La charge du modèle et la file par processus peuvent augmenter la latence. Mesurer le taux de repli, le nombre d’appels, le temps en file et la latence de bout en bout par parcours avant de fixer des objectifs.

## 10. Décisions à valider avec le partenaire RAG

1. Confirmer où partager le routage JSON/SSE et comment réutiliser les réponses structurées de `knowledge.py` et la sélection de preuves d’`answering.py`.
2. Aligner la représentation des citations métier et documentaires dans `ChatResponse` ainsi que la traçabilité des versions, périodes et champs publiés.
3. Valider l’autorité du catalogue pour ses champs et définir le devenir des replis documentaires actuels sur les frais et l’admission.
4. Valider les étapes SSE en cas de réponse mixte, la gestion de l’annulation et les budgets de génération et de vérification dans la file Ollama.
5. Constituer des cas de revue partagés pour les demandes mixtes, ambiguës, contradictoires ou partiellement indisponibles.

## 11. Critères d’acceptation de SA-61

- [ ] La revue confirme l’exactitude de la description de FastAPI, PostgreSQL/pgvector, Ollama, du RAG, des routes JSON/SSE, des citations et du prototype.
- [ ] Les trois approches sont comparées selon les neuf critères et le choix hybride est motivé. Les coûts, budgets et latences attendus sont présentés comme des estimations.
- [ ] Le diagramme et le texte attribuent chaque décision et traitement au bon composant. Les cas catalogue seul, RAG seul et mixtes ont un chemin explicite.
- [ ] Les règles de provenance, de validité, de contradiction, d’abstention et d’erreur sont définies. Les confirmations de modification et les arbitrages humains ont un responsable.
- [ ] Les décisions à revoir avec le partenaire sont identifiées. Le livrable de la story est cette documentation d’architecture.
