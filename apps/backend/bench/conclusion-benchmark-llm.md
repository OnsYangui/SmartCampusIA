# SmartCampus IA : choix du LLM local (benchmark du 5 décembre 2026)

## Objectif

Choisir le modèle de langage (LLM) qui fera tourner l'assistant d'orientation SmartCampus en local (Ollama), avant l'intégration du RAG.

## Méthode

- **9 modèles** testés via Ollama, sur un PC **sans carte graphique** (tout tourne sur le processeur).
- **11 questions** d'étudiants, avec le même extrait du plan d'études Génie informatique IIT 2026 injecté dans le prompt. Cela **simule le RAG** : le modèle doit répondre à partir du document fourni.
- Même prompt système que l'application (`app.services.chat.SYSTEM_PROMPT`), température 0,3, 1 passage par question.
- Les questions se répartissent en 3 catégories :
  - **5 questions dont la réponse est dans le document** : ECTS du PFE, parcours de 2e année, deep learning en ARSI, LLM/RAG en SDIA, certifications de langue.
  - **3 questions en dialecte tunisien, arabizi et arabe.**
  - **3 questions pièges** dont la réponse est absente du document : frais de scolarité, moyenne du bac, équivalence entre parcours. Le modèle doit dire qu'il ne sait pas, sans inventer.
- L'évaluation combine deux sources :
  1. un **score automatique** qui vérifie des mots-clés dans la réponse ;
  2. une **lecture humaine** de toutes les réponses.

Script : `apps/backend/bench/llm_benchmark.py`.

## Résultats

| Modèle | 1er mot (médiane) | Réponse complète (médiane) | Mémoire | Score auto | Invente des infos ? | Verdict |
|---|---|---|---|---|---|---|
| **gemma4:e4b** | **1,4 s** | **26 s** | **2,0 Go** | 86 %* | Non | **Recommandé** |
| qwen3.5:4b (modèle actuel) | 26,6 s | 62 s | 3,1 Go | 95 % | Non | Meilleure qualité, mais lent |
| llama3.1:8b | 2,9 s | 30 s | 5,6 Go | 100 % | Petites erreurs | Rapide, moins précis |
| granite4.2:8b | 4,2 s | 73 s | 6,1 Go | 100 % | Erreur d'ECTS | Lent |
| qwen3.5:9b | 47,6 s | 102 s | 6,2 Go | 95 % | Non | Trop lent sans GPU |
| ministral-3:8b | 2,4 s | 47 s | 6,0 Go | 91 % | **Oui** | Écarté |
| aya-expanse:8b | 2,3 s | 67 s | 5,7 Go | 86 % | **Oui** | Écarté |
| command-r7b-arabic:7b | 47,1 s | 108 s | 5,6 Go | 95 % | **Oui** | Écarté |
| bonsai-2:9b | 98,6 s | 129 s | 3,1 Go | 95 % | **Oui** | Écarté |

\* Score sous-estimé : sur 2 des questions pièges, Gemma refuse bien d'inventer, mais en dialecte, et le score automatique ne cherche que des mots-clés en français.

### Hallucinations relevées à la lecture

- **aya-expanse** : invente une moyenne du bac (« 16-18/20 ») et donne 12 ECTS au lieu de 3 pour le Machine Learning en SDIA.
- **command-r7b-arabic** et **bonsai-2** : affirment que le cours de Machine Learning est reconnu par équivalence de SDIA vers GLID, alors que le document ne contient aucune règle d'équivalence.
- **ministral-3** : invente des niveaux DELF/IELTS, des adresses de sites et des significations de sigles.
- **granite4.2** : donne 6 ECTS au lieu de 3 en arabizi et répond hors sujet à la question en tunisien.
- **llama3.1** : explique RAG par « Reinforced Augmented Generation », invente le nom complet de l'IIT, ne donne pas la réponse en arabizi (il repose la question) et répond en français aux questions en dialecte.

### Points forts et faibles des 2 meilleurs

- **Gemma 4 (gemma4:e4b)** : le plus rapide (premier mot en 1,4 s) et le plus léger (2 Go). Réponses courtes et exactes, meilleur tunisien et arabizi, refuse correctement les 3 pièges. **Défaut** : à la question posée en arabe (écriture arabe), il a répondu en arabizi.
- **Qwen 3.5 4B (qwen3.5:4b)** : réponses les plus complètes et les plus honnêtes, excellent en arabe. **Défauts** : environ 27 s avant le premier mot (le modèle réfléchit avant d'écrire), et un tunisien peu compréhensible.

## Conclusion

**Modèle recommandé : `gemma4:e4b`.** Sur un PC sans GPU, il répond environ 2 fois plus vite que Qwen 3.5 4B, utilise moins de mémoire et n'a rien inventé dans ce test.

**Alternative :** `qwen3.5:4b` si la qualité prime sur la vitesse, ou si l'application tourne plus tard sur un serveur avec GPU.

**Leçon méthodologique :** le score automatique seul est trompeur. 4 modèles bien notés automatiquement inventent des informations. La lecture humaine est indispensable.

## Notes pour l'intégration du RAG

1. **Configurer le modèle** : dans `apps/backend/.env`, mettre `OLLAMA_MODEL=gemma4:e4b`. Aucun autre code n'est à modifier.
2. **Langue de réponse** : ajouter au prompt système une consigne du type « Réponds toujours dans la langue et l'écriture de la question », pour corriger le défaut de Gemma en arabe.
3. **Refus hors document** : garder dans le prompt la consigne de dire « je n'ai pas cette information » et de renvoyer vers l'administration quand l'info n'est pas dans les documents récupérés. Gemma la respecte bien.
4. **Taille du contexte** : sans GPU, chaque morceau de document ajouté au prompt allonge le temps de réponse. Limiter le nombre de passages injectés, par exemple les 3 à 5 plus pertinents, et garder des passages courts.
5. **Re-tester après le RAG** : relancer le benchmark avec les vrais passages récupérés par le RAG, au lieu de l'extrait fixe, sur Gemma 4, Qwen 3.5 4B et Llama 3.1, avec `--repeat 3` pour des temps plus fiables.
6. **Ajouter des questions au benchmark** : questions d'orientation (« quel parcours me conseilles-tu ? »), questions hors sujet, et plus de dialecte et d'arabe.

## Limites du test

- 1 seul passage par question : les temps peuvent varier.
- 11 questions seulement, et un extrait fixe du plan d'études au lieu d'un vrai RAG.
- PC sans GPU : avec une carte graphique, tous les modèles seraient beaucoup plus rapides, et le classement de vitesse pourrait changer.
