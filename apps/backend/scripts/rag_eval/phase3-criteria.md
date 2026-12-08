# Critères figés, phase 3 de la recherche RAG (2026-12-07, avant toute expérience sur ces jeux)

## Jeux
| Jeu | Contenu | Usage |
|---|---|---|
| `questions_dev_official.json` | 80 : 60 avec réponse (dont 12 suivis), 20 sans | réglages et seuils |
| `questions_locked_v3.json` | 102 : 78 avec réponse (dont 18 suivis), 24 sans | une seule lecture, après gel |

Pages officielles uniquement, réponse attendue au niveau du document (doublons du site inclus). Familles de documents disjointes entre dev et verrouillé ; aucune commune avec les réponses du verrouillé v2. Anciens jeux : non rejoués.

## Candidats, empilés dans cet ordre sur le dernier niveau adopté
- **B0** production : vecteur `bge-m3`, mélange d'historique 0,3, seuil 0,30.
- **C1** suivis : préfixe (question précédente + courante) à la place du mélange.
- **C2** arabizi et derja : normalisation déterministe (translittération et lexique écrits à partir de dev seulement), vecteur = moyenne de l'original et du normalisé. Sans LLM.
- **C3** reranking : `bge-reranker-v2-m3` sur les 10 premiers candidats.
- **C4** abstention : seuil sur le meilleur score de C3 (calibré sur dev). Seulement si C3 est servi.

Exclus car déjà rejetés : hybride, rerank par titre, rerank LLM, condensation LLM, suffisance LLM, routage adaptatif. Aucun appel à un LLM de génération.

## Adoption (toutes les conditions)
1. Dev : écart apparié de MRR contre le niveau précédent, borne basse IC 95 % > 0 (C1 : calculé sur les suivis ; C2 : sur DERJA, ARABIZI, MIX ; puis non négatif sur l'ensemble).
2. Verrouillé v3 : même sous-ensemble, écart > 0 avec borne basse > 0 ; MRR global non diminué.
3. Aucune langue ne perd plus de 5 points de Hit@5 ; DERJA, ARABIZI, MIX pas plus de 3.
4. Coût p95 ajouté : C1, C2 <= 300 ms ; C3 <= 1,5 s **sur CPU** (Qwen occupe 5,75 Go des 6 Go de VRAM), VRAM inchangée.
5. C4 : au moins 70 % de rejet à 90 % de rétention, sur dev puis verrouillé v3.
6. Exposition au passage piégé et à l'archive non augmentée.

Gardes mémoire inchangées (4 Go avant chargement, 1,5 Go ensuite). Bootstrap 4 000 tirages, graine 42. Un candidat non terminé n'est pas adopté.

## Limites déclarées d'avance
Questions rédigées par l'assistant, qui connaît les résultats du verrouillé v2 : indépendance partielle. Derja et arabizi non validés par des locuteurs tunisiens. Sous-ensembles petits (30 suivis au total) : seuls de grands effets seront détectables.

## Amendement 1 (2026-12-07, avant toute expérience sur ces jeux)
1. Index reconstruit une seule fois depuis les vecteurs en cache puis figé sur disque ; recherche par cosinus exact (déterministe) au lieu de HNSW.
2. Longueur de passage donnée au reranker : la plus longue qui respecte la limite de latence, choisie sur la latence seule, avant toute mesure de qualité.
3. C4 peut combiner deux seuils, score du reranker et similarité vectorielle, calibrés sur dev. C4 exige que la latence de C3 soit respectée, même si le reclassement de C3 n'est pas adopté.
4. C2 : lexique vers le français dont chaque entrée figure dans une question de dev (vérifié par le code), appliqué seulement si un marqueur derja ou arabizi est présent.

## Amendement 2 (2026-12-07, après la mesure de latence, avant toute mesure de qualité)
Latence CPU de C3 hors limite à toutes les longueurs et à 4, 6, 8 et 12 fils (au mieux médiane 1,64 s à 500 caractères). C3 et C4 sont donc **non adoptables**. Leur qualité est mesurée à titre descriptif seulement (passages entiers, 8 fils), pour juger l'intérêt d'un autre matériel.
