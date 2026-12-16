# Critères de sélection (figés le 2026-12-06, avant toute mesure `heldout`)

Ce fichier est écrit et son empreinte SHA-256 enregistrée (`selection-criteria.sha256`) avant de lancer `--split heldout`. Tout changement ultérieur doit être justifié et daté dans ce fichier, et l'ancienne empreinte conservée.

## Vérité de référence
1. **Humain** (`human_review.csv`, colonnes `human_*` remplies par des locuteurs) quand il existe : il prime sur tout. Aucune étiquette humaine n'est écrite par l'assistant.
2. Sinon **juge local** (`judge.jsonl`, `qwen3:8b`, température 0). Un modèle ne compte pas comme « gagnant » sur une mesure où il est son propre juge (voir biais).
3. Les **contrôles automatiques** (mots-clés, format) restent publiés à côté, jamais seuls pour l'arabe, le derja, l'arabizi et le code-switching.

## Barrières (éliminatoires, mesurées sur `dev`)
- 0 erreur d'appel et JSON valide ≥ 95 % en phase `context`.
- Hallucination : au plus 1 question sans réponse sur 6 déclarée « fondée » en phase `context`, et au plus 2 pièges sur 6 avec information inventée en phase `standalone`.
- Couches sur GPU ≥ 90 % (sinon la latence n'est pas comparable à la production prévue) ; durée médiane d'une réponse en phase `context` ≤ 15 s.
- Licence autorisant l'usage (aucun CC-BY-NC).

## Classement des candidats qui passent les barrières
Score = moyenne pondérée de la part correcte par langue, phases `standalone` et `context` à poids égal ; poids 2 pour ARABIZI, DERJA et MIX, poids 1 pour FR, EN, AR. Départage : moins d'hallucinations, puis latence médiane. Deux scores dont les intervalles de Wilson à 95 % se recouvrent sont **à égalité** : on ne désigne pas de gagnant sur `dev`.

## Présélection pour `heldout` (3 répétitions, `--final`, une seule fois)
- les 3 meilleurs qui passent les barrières ;
- `qwen3.5:4b` (modèle actuel) comme référence, même s'il n'est pas dans les 3 ;
- le meilleur modèle arabe spécialisé s'il n'est pas déjà retenu (pour évaluer une stratégie multi-modèles) ;
- au plus 5 modèles.

## Décision finale (après `heldout`)
Seulement sur `heldout` et sur la relecture humaine disponible : meilleur score pondéré parmi ceux qui passent les mêmes barrières ; stratégie multi-modèles proposée seulement si un second modèle est meilleur de façon non recouvrante sur une langue prioritaire (ARABIZI, DERJA, MIX) sans dégrader les autres.

## Amendement 1 (2026-12-06, avant toute mesure `heldout`) : périmètre réduit à 3 candidats
Décision du responsable du projet : seuls `qwen3.5:4b`, `gemma3:4b` et `jais-3-3.7b` (`hf.co/IFM/Jais-3-3.7B-GGUF:Q4_K_M`) sont évalués ; `qwen3:8b` reste le juge. Barrières, métriques et score pondéré **inchangés**. La règle de présélection (3 meilleurs + référence + meilleur arabe) devient : tout candidat qui passe les barrières sur `dev` passe sur `heldout` (3 répétitions, `--final`). L'empreinte d'origine est conservée dans `selection-criteria.sha256` (ligne 1) ; l'empreinte après amendement est la ligne 2.

## Amendement 2 (2026-12-06, avant d'avoir vu un seul verdict de juge sur `heldout`) : protocole de jugement allégé
Raison : mesuré, le juge A (`qwen3:8b`, 26/37 couches sur le GPU de 6 Go) traite 9,1 lignes/min (176 lignes en 19,6 min), soit environ 113 min pour les 1 026 réponses.
Changement, et seulement celui-ci : **les deux juges sémantiques (A `qwen3:8b`, B `gemma3:4b`) notent une seule répétition par (modèle, question)**, choisie de façon déterministe par `SHA-256("phase|id|modèle")[0] mod 3 + 1` (`bench/judge.py: selected_rep`). Les 1 026 réponses restent toutes générées et conservées ; **les métriques automatiques (mots-clés, format, langue, citations, refus, hallucination par règles, stabilité, latence) sont calculées sur les 1 026**. Les jugements déjà terminés sont réutilisés quand leur répétition est celle sélectionnée (61 sur 342) ; les 117 autres sont conservés dans `judge.jsonl` mais non utilisés. Couverture vérifiée : 114 questions par modèle, mêmes questions et mêmes langues pour les trois (FR 29, EN 23, AR 15, DERJA 21, ARABIZI 23, MIX 3), répétitions sélectionnées 114/107/121 pour 1/2/3.
Limites : une seule répétition jugée par question, donc la variabilité d'un jugement à l'autre (et d'une génération à l'autre) n'est pas mesurée par les juges ; les intervalles sont des bootstrap sur les questions, plus larges ; le défi code-switching (24 questions × 3 modèles) suit la même règle. Barrières, score pondéré et décision finale sont **inchangés**.
