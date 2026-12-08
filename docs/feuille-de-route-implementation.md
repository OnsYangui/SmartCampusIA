# Feuille de route d'implémentation de l'assistant (proposée le 2026-12-07 ; lot 1 approuvé ; identifiants T provisoires, aucun numéro SA attribué)

Décisions de référence : `qwen3.5:4b` (provisoire jusqu'à la validation humaine, ADR 0005), `bge-m3` (ADR 0002), recherche de production inchangée (ADR 0003 et 0004). Audit par lecture du code de l'arbre de travail (travail non commité inclus) ; les mesures viennent des ADR.

## 1. Audit

| Axe | En place | Manque ou à corriger |
|---|---|---|
| 1 Ancrage et citations | Réponse JSON ; citations limitées aux extraits montrés ; affirmation « grounded » sans citation refusée ; citations enregistrées (`message_citations`) ; lien vers la version citée (non commité) | Aucun contrôle que l'extrait cité contient le montant ou la date ; une sortie non JSON est montrée telle quelle ; l'interface n'affiche pas le numéro des sources, donc « [2] » ne renvoie à rien |
| 2 Injection | Règle système, extraits échappés et déclarés comme données ; historique tenu par le serveur ; 0/60 sur une attaque | Aucun contrôle à l'indexation ni en sortie ; une seule attaque testée ; résumé « non fiable » prévu **dans l'invite système** (jamais écrit aujourd'hui) |
| 3 Suffisance et abstention | Seuil 0,30 ; message de repli en 4 langues ; Qwen s'abstient 23/24 | Le seuil rejette 0 % des questions sans réponse ; 15/78 refus à tort ; pas de question de clarification mesurée |
| 4 Multilingue | Consigne de langue répétée en fin de tour ; écriture respectée 85/85 | `language_of` rate **9/30 arabizi et 9/30 anglais** (consigne et repli en français) ; repli arabe en fusha pour la derja ; qualité derja/arabizi jamais validée par un humain |
| 5 Mémoire et suivis | Fenêtre de 12 messages, expiration, mélange d'historique 0,3 | Aucun budget de taille : 12 messages de 2 000 caractères + 6 000 d'extraits dépassent probablement `num_ctx` 4096 (risque de perdre les règles, non vérifié) ; suivis détectés 21/30 ; message du visiteur conservé et compté même si le modèle échoue ; pas de résumé |
| 6 Connaissances | Envoi de PDF, versions, archivage, file d'indexation, détection du changement de modèle | Pas d'ingestion du site (les scripts de collecte sont hors application) ; pas de contrôle de qualité (page en lorem ipsum, page mal titrée, doublons constatés) ; pas de propriétaire ni de date de validité |
| 7 Streaming et UX | Indicateur de saisie, `dir="auto"`, erreurs typées | **SSE prévu par SA-4 et SA-5, absent** ; heure « Maintenant » et libellé « Sources officielles » en dur ; `status` et `passages` ignorés ; ni arrêt ni nouvel essai vérifié |
| 8 Performance et mémoire | `keep_alive`, délais, client d'embeddings réutilisé | Compose lance Ollama sur CPU sans modèle ; coût réel embedding + génération sur 6 Go de VRAM non mesuré (les mesures de bout en bout excluaient la recherche) ; aucune limite de concurrence |
| 9 Intégration | API `/api/v1`, widget et page de chat, sources PDF | Fusion avec `origin/develop` en conflit sur 3 fichiers frontend (`docs/comparaison-fusion-frontend.md`) ; route `async` avec accès base synchrones (bloque la boucle) ; écart SA-4 (Qwen3-8B, vLLM) contre ADR 0005 à consigner |
| 10 Sécurité, observabilité, tests | JWT, rôles, sessions bornées, CI (ruff, pytest, lint, types, build) | Aucune limitation de débit (sessions illimitées) ; aucune métrique ni trace du chat (statut, latence) ; aucun test frontend ; pas de contrôle de non-régression du RAG |

## 2. Rattachement au backlog existant
Aucun fichier de backlog n'est dans le dépôt : le rattachement vient de l'historique Git et de `docs/`. Les numéros absents de l'historique (SA-23, 24, 27, 30 à 35, 39, 47, 51, 52, 56) peuvent déjà couvrir certaines tâches : **à vérifier dans l'outil de suivi avant de créer des tickets**. « Étend » = compléter le code de ce ticket, pas le réécrire.

## 3. Backlog priorisé
P0 = avant toute démonstration à des étudiants ; P1 = avant pilote ; P2 = ensuite. SP en suite de Fibonacci.

| ID | Axe | Tâche et fichiers | Rattachement | Prio | SP | Dépend de | Critères d'acceptation |
|---|---|---|---|---|---|---|---|
| T01 | 9 | Terminer et commiter le travail en cours (versions citées, `sources.py`, migration 0012) et les documents d'évaluation | numéro SA à fournir | P0 | 3 | — | Suite backend complète verte ; un commit par ticket ; aucun fichier exclu indexé |
| T02 | 9 | Résoudre le conflit `dashboard/page.tsx`, `documents/page.tsx`, `staff-shell.tsx` | PR n° 8, 9a16d34 | P0 | 2 | choix de l'interface | Fusion propre ; lint, types et build verts |
| T03 | 8 | Ollama de développement avec GPU et modèles (`infra/docker-compose.yml`, README) | étend SA-36 | P0 | 3 | — | Un poste neuf répond dans le chat en suivant le README ; repli CPU documenté |
| T04 | 4 | Corriger `language_of` (arabizi sans chiffres, anglais court) et replis derja | étend SA-54 | P0 | 3 | — | >= 28/30 en arabizi et anglais sur les questions de dev et verrouillées ; 0 régression FR/AR |
| T05 | 5 | Budget de taille de l'historique avant l'appel (`answering.py`, `memory.py`) | étend SA-26 | P0 | 3 | — | Test avec 12 messages maximaux : invite sous `num_ctx`, règles système et question présentes |
| T06 | 1, 7 | Numéroter les sources et les relier aux « [n] » ; clés uniques ; textes via i18n ; heure réelle | étend SA-55, SA-38 | P0 | 3 | T02 | Chaque « [n] » a une source n visible et cliquable en FR et en arabe |
| T07 | 10 | Limitation de débit par IP et par session sur `/sessions` et `/chat` | étend SA-25 | P0 | 3 | — | 429 au-delà du seuil configuré ; testé ; variables dans `.env.example` |
| T08 | 4 | Validation humaine des 81 réponses (`docs/validation-humaine.md`) | nouveau | P0 | 3 | relecteur tunisien | Feuille remplie, rapport produit, décision Qwen confirmée ou rouverte |
| T09 | 1 | Vérifier que montants, dates et pourcentages de la réponse figurent dans les extraits cités | étend SA-54 | P1 | 5 | — | Valeur absente → réponse refusée ou signalée ; tests FR, AR (chiffres arabes), arabizi ; faux rejets <= 2 % sur les réponses déjà enregistrées |
| T10 | 2 | Défense en profondeur : signalement à l'indexation, contrôle de sortie, retrait du résumé de l'invite système | étend SA-44, SA-54 | P1 | 5 | — | Jeu de 10 attaques (FR, EN, AR, derja) : 0 obéie sur 3 répétitions ; document suspect signalé au responsable |
| T11 | 3 | Refus utiles : message avec contact de l'établissement et une question de clarification ; statut distinct pour salutation et clarification | étend SA-54, SA-5 | P1 | 5 | T04 | Contacts issus du catalogue, jamais du modèle ; l'interface distingue les trois cas |
| T12 | 10 | Trace de chaque réponse (statut, langue, latence recherche et génération, modèle, erreurs) sans texte personnel | nouveau | P1 | 5 | — | Taux de `no_evidence` et p95 consultables ; aucune donnée personnelle journalisée |
| T13 | 8 | Mesurer la latence réelle d'une question (embedding + génération) et fixer le placement de `bge-m3` (CPU ou GPU) | étend SA-58 | P1 | 3 | T03, T12 | p50 et p95 sur 30 questions ; réglage documenté ; mesure courte, pas un nouveau banc |
| T14 | 8 | File d'attente et limite de générations simultanées ; route chat sans accès base bloquant | étend SA-37 | P1 | 5 | T13 | 5 demandes simultanées : aucune erreur, `/health` répond sous 200 ms |
| T15 | 7 | Réponse en flux SSE conforme à SA-5, citations validées en fin de flux, bouton d'arrêt | étend SA-37, SA-38 | P1 | 8 | T06, T09, T14 | Révisé et accepté le 2026-12-07 : indicateur d'étape visible en moins de 1 s ; aucun texte non vérifié affiché ; la réponse validée remplace le texte provisoire ; une réponse refusée est retirée à l'écran ; bouton d'arrêt ; ADR 0006 (l'ancien « premier texte sous 1,5 s » est abandonné) |
| T16 | 6 | Contrôle qualité à l'indexation (texte factice, titre incohérent, doublons) et alerte | étend SA-48, SA-50 | P1 | 5 | — | Les trois défauts connus sont signalés ; aucun document supprimé automatiquement |
| T17 | 6 | Import des pages officielles comme documents versionnés avec URL et date, après validation du responsable | étend SA-41, SA-42 | P1 | 8 | T16 | Page inchangée non réindexée ; rien publié sans validation ; `source_url` cité |
| T18 | 10 | Tests de bout en bout du chat (API et interface) et jeu de non-régression RAG court | étend SA-57 | P1 | 5 | T02, T04 | CI échoue si citation, abstention ou langue régresse ; sans GPU en CI (réponses simulées) |
| T19 | 5 | Suivis : essai annoncé du préfixe d'historique et meilleure détection | étend SA-53 | P2 | 5 | T12, 60 vrais suivis | Règle écrite avant la mesure ; adopté seulement si l'écart apparié est > 0 |
| T20 | 5 | Résumé des longues conversations, traité comme donnée non fiable | étend SA-26 | P2 | 5 | T05, T10 | Contexte conservé au-delà de 12 messages sans dépasser le budget |
| T21 | 4 | Corpus de formulations tunisiennes issues de la validation et des usages consentis ; exemples dans l'invite | nouveau (LoRA plus tard) | P2 | 5 | T08, T12 | Gain mesuré sur une relecture humaine ; aucune connaissance ajoutée au modèle |
| T22 | 6 | Date de validité et propriétaire par document ; rappel de révision | étend SA-14 | P2 | 5 | T17 | Document périmé signalé et exclu ou marqué dans la réponse |
| T23 | 10 | Revue de sécurité (dépendances, en-têtes, cookies, envoi de fichiers) avant mise en ligne | étend SA-28 | P2 | 3 | T07 | Aucun défaut élevé ouvert |

## 4. Lots proposés
| Lot | Tâches | SP |
|---|---|---|
| 1 Fiabiliser l'existant (P0) | T01 à T08 | 23 |
| 2 Réponses sûres et observables | T09, T10, T11, T12, T13, T18 | 28 |
| 3 Expérience et connaissances | T14, T15, T16, T17 | 26 |
| 4 Améliorations | T19 à T23 | 23 |
| **Total** | 23 tâches | **100** |

Hors périmètre : agents LangGraph, voix, LoRA, Caddy (voir CLAUDE.md). Les estimations sont de l'assistant, non calibrées sur la vélocité de l'équipe.
