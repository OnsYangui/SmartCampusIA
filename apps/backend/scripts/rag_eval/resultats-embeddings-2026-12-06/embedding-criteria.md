# Critères figés : évaluation des embeddings (écrits avant toute mesure, 2026-12-06)

Périmètre : recherche seule (aucun LLM de génération), corpus et pipeline de production, base de test annulée. Candidats : `bge-m3` (référence), `qwen3-embedding:0.6b`, `snowflake-arctic-embed2:568m`, tous en 1024 dimensions.

## Jeux et fuites
- `dev` (36 questions avec réponse, 6 sans) sert à toute décision : seuil, choix de l'instruction de requête (une seule formulation, fixée ici, non réglée sur les résultats).
- `heldout` (86 avec réponse, 10 sans) et `followup` (17, 2) ne sont lus qu'une fois, avec `--final`, après figement du seuil de dev par modèle (`<modèle>-threshold-dev.json`).
- Les questions de dev et de held-out ne partagent aucun identifiant ; le corpus (6 PDF) est commun : la mesure juge la recherche sur ce corpus, pas la généralisation à d'autres documents.

## Mesures
Recall@1/3/5, Precision@1/3/5, Hit@1/3/5, MRR, nDCG@5 (gain binaire, section attendue = pertinente), par langue (FR, EN, AR, DERJA, ARABIZI) et par catégorie ; temps d'indexation, latence d'embedding de requête p50/p95, latence de recherche, pic de VRAM au-dessus du repos, RAM du conteneur, dimension. 3 répétitions par modèle (embeddings GPU non strictement déterministes) ; intervalles bootstrap sur les questions (4 000 tirages, graine 42), différences appariées contre `bge-m3`.
Le code-switching n'a pas de jeu dédié dans ce corpus de retrieval : il n'est mesuré qu'indirectement (arabizi, derja) et déclaré comme limite.

## Seuil de similarité (dev uniquement)
Meilleure similarité du rang 1 par question ; seuil = celui qui garde au moins 95 % des questions avec réponse et rejette le plus de questions sans réponse (à égalité, le plus bas). Ensuite appliqué tel quel au held-out : on rapporte rétention et rejet, sans réajuster. Limite : 6 questions sans réponse en dev, estimation fragile.

## Décision (held-out, après lecture unique)
Un candidat remplace `bge-m3` seulement si toutes les conditions sont remplies :
1. Delta de MRR apparié (held-out, questions avec réponse) avec borne basse de l'IC 95 % > 0, et delta de Recall@5 ≥ 0.
2. Aucune langue prioritaire (DERJA, ARABIZI, AR) ne perd plus de 3 points de Hit@5 contre `bge-m3`.
3. Rejet des questions sans réponse au seuil figé au moins égal à celui de `bge-m3`, à rétention des questions avec réponse ≥ 90 %.
4. Pic de VRAM au-dessus du repos ≤ 1,25 × celui de `bge-m3`, et latence de requête p95 ≤ 2 × celle de `bge-m3`.
5. Licence autorisant l'usage commercial et l'hébergement local.
Si aucun candidat ne remplit les conditions, on garde `bge-m3` ; aucune décision de production sans accord du responsable, et un changement de modèle impose de réindexer tous les documents. Résultats de dev non concluants → pas de lecture du held-out pour ce candidat.

## Amendement 1 (2026-12-06, avant toute mesure d'embedding)
Ajouts demandés par le responsable, sans changer barrières ni décision : mesures à K = 1/3/5/10 (Recall, Precision, Hit) et nDCG@5 et @10 ; défi code-switching **séparé** (`questions_codeswitch.json`, 24 questions : 4 types de mélange x 5 avec réponse + 1 sans réponse ; mêmes règles que held-out : seuil de dev figé, lu une seule fois avec `--final`) ; il ne sert pas à la décision de remplacement, seulement à signaler une dégradation (> 3 points de Hit@5 contre `bge-m3` = avertissement dans l'ADR). Le corpus ne fait que 31 fragments : la recherche est facile, les écarts attendus sont faibles et les intervalles larges (limite déclarée).
