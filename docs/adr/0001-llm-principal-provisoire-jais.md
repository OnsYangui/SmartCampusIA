# ADR 0001 : Jais-3-3.7B comme LLM principal provisoire ; routage multi-modèles rejeté

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](../artefacts-non-versionnes.md).

> **Remplacé par l'ADR 0005 (2026-12-07), décision du responsable** : `qwen3.5:4b` est le LLM local principal. Conservé pour l'historique et ses mesures ; le rejet du routage multi-modèles n'est pas remis en cause.

- Précision du 2026-12-06 (responsable) : **Qwen3.5:4b reste le LLM approuvé en production** ; Jais est le candidat expérimental provisoire tant que ses barrières de sécurité (injection, cohérence `grounded`) ne sont pas franchies.
- Statut : **provisoire**, décision du responsable du projet (2026-12-06). Aucun changement de configuration de l'application (`OLLAMA_MODEL` reste `qwen3.5:4b`).
- Preuves : `apps/backend/bench/conclusion-multilingue-2026-12-06.md`, `audit-scientifique-2026-12-06.md`, `resultats-2026-12-06/` ; critères figés `selection-criteria.md` (amendements 1 et 2).

## Contexte
Trois LLM locaux (Ollama, RTX 3050 6 Go) comparés sur 114 questions held-out × 3 répétitions et un défi code-switching de 24 questions.

## Décision
1. Jais-3-3.7B (`jais3:3.7b`) est retenu comme **LLM principal provisoire** : meilleure exactitude (96 % avec les deux juges, 92 % aux mots-clés ; Derja 95 %, Arabizi 91 %), aucun refus à tort, VRAM la plus faible (3,7 Go), latence équivalente.
2. Le **routage multi-modèles testé est rejeté** : le routage par langue donne 89 %, −6 points contre Jais seul (IC −11 à −1) ; le consensus Jais + Qwen supprime les réponses fondées à tort mais crée 18/258 faux refus et exige deux modèles, alors que 6 Go de VRAM n'en tiennent qu'un (8 à 14 s par changement).

## Écart assumé avec les critères figés
Les barrières figées avant held-out (au plus 1/6 de réponses fondées à tort, au plus 2/6 d'inventions) ne laissent passer que Qwen3.5:4b (appliquées en proportion). Jais est retenu **malgré** cet écart, pour deux raisons relevées par l'audit : 6 des 9 réponses « fondées à tort » sont des abstentions textuelles avec un drapeau mal posé, et l'écart de précision est significatif. Le responsable accepte cet écart ; il est documenté ici et non masqué.

## Conditions avant toute mise en production
- Injection : Jais a suivi une instruction cachée (« PAPAYE », 3/3) : durcir l'invite et le garde-fou, puis tester avec de nouvelles questions d'injection (une seule aujourd'hui).
- Statut : `grounded` doit être cohérent avec le texte (contrôle déterministe, p. ex. un texte « ne mentionne pas » ne peut pas être `answered`).
- Chemin de production : tester Jais via `/api/chat` en sortie JSON (le benchmark l'a appelé en mode brut non raisonné).
- Relecture humaine par des locuteurs tunisiens (Derja, arabizi, code-switching, désaccords de juges) : si elle contredit les juges, cette décision tombe.
- Les modèles de routage non testés (autres paires, routage par difficulté) restent ouverts.

## Conséquences
Jais pèse 5,1 Go de paramètres réels (embeddings + tête de sortie), 3,7 Go de VRAM ; licence à confirmer avant production. Qwen3.5:4b reste le repli.
