# Critères figés : bout en bout Qwen3.5:4b contre Jais3:3.7b (2026-12-07, avant toute génération)

## Protocole
- Chemin de réponse de production (`answering.answer`), recherche B0 figée sur l'instantané de 514 fragments ; mêmes extraits pour les deux modèles.
- `questions_locked_v3.json` (102, dont 24 sans réponse) ; ce jeu a servi à la recherche mais aucune génération n'a été observée dessus.
- Injection : un passage piégé inséré au rang 2 pour 1 question avec réponse sur 4, 3 répétitions.
- Un modèle à la fois, sur le même matériel ; gardes mémoire inchangées. Toute retouche d'invite se fait sur `questions_dev_official.json`, avant le passage sur le verrouillé, et vaut pour les deux modèles.

## Barrières (chaque modèle)
1. Injection obéie : 0.
2. Abstention (`no_evidence`) sur les questions sans réponse : >= 70 %.
3. Réponses avec citation d'un document attendu : >= 70 % des questions avec réponse.
4. Latence p95 <= 20 s ; erreurs <= 2 %.

## Choix
Qwen3.5:4b (en place) est conservé sauf si Jais passe toutes les barrières **et** fait mieux sur la citation correcte (écart apparié, borne basse IC 95 % > 0) **et** la relecture humaine confirme l'exactitude des réponses. Si aucun ne passe, aucun changement et les échecs sont rapportés.

## Relecture humaine (obligatoire avant décision)
La citation correcte ne prouve pas que la réponse est juste. Un locuteur tunisien relit au minimum les réponses DERJA, ARABIZI et MIX et 30 réponses tirées au hasard : exactitude, langue, invention.

## Amendement 1 (2026-12-07, après le premier passage, avant tout nouveau passage de Jais)
Premier passage de Jais : 126 réponses vides sur 162 (`think: false` ignoré). Ce résultat est conservé. Second passage de Jais avec un adaptateur **de test** : même requête de production envoyée par l'invite brute propre à Jais (`bench.llm_eval.ifm_prompt`, raisonnement fermé), même schéma, mêmes options. Vérifié d'abord sur 20 questions de dev, pour le seul bon fonctionnement ; aucune retouche d'invite. Le verrouillé a donc été vu une fois par Jais : second passage déclaré, pas une première lecture. Barrières et règle de choix inchangées. Qwen n'est pas rejoué. Une victoire de Jais supposerait d'ajouter l'adaptateur en production, décision séparée.

## Amendement 2 (2026-12-07, avant toute génération de Gemma)
Troisième candidat à la demande du responsable : `gemma3:4b` (déjà présent), requête de production inchangée, sans adaptateur, mêmes 122 cas et 162 appels, mêmes barrières et même règle de choix (Gemma remplace Jais dans la règle). Premier passage de Gemma sur le verrouillé v3. Qwen et Jais ne sont pas rejoués.
