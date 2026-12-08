# Critères figés : architecture RAG et abstention (écrits le 2026-12-06, avant toute expérience)

Embeddings : `bge-m3` (ADR 0002). Génération : `qwen3.5:4b` approuvé ; `jais3:3.7b` expérimental, réservé à la comparaison de bout en bout ultérieure. Inférence locale uniquement ; aucun changement de production ; aucun téléchargement sans accord.

## Statut des données (qui sert à quoi)
| Jeu | Statut | Usage autorisé |
| --- | --- | --- |
| `dev` (42 : 36 avec réponse, 6 sans), `followup` (19) | déjà vus, ont servi aux réglages | réglages, ablations, calibration des seuils |
| `heldout` (96), `codeswitch` (24) | **déjà inspectés** | validation intermédiaire et comparaison à l'existant ; **jamais décision finale** |
| `questions_locked.json` (70 : 48 avec réponse, 10 suivis, 12 sans réponse), hachage `questions_locked.sha256` | **neuf, verrouillé** | lu **une seule fois**, avec `--final`, après figement de l'architecture et des seuils de dev |

Toute modification de `questions_locked.json` invalide la comparaison. Le corpus de 6 PDF est commun ; la généralisation à un vrai catalogue exige le corpus élargi du plan (le jeu verrouillé sera réécrit pour ce corpus avant sa première lecture).

## Architectures comparées (de la plus simple à la plus complexe ; chaque niveau ajoute un composant au précédent)
A1 vecteur seul `bge-m3` (production actuelle, `KEYWORD_WEIGHT=0`) · A2 + recherche lexicale pondérée, RRF (poids choisi sur dev dans {0,1 ; 0,25 ; 0,5 ; 1}) · A3 + reranking (3a : titre de section déjà codé ; 3b : rerank par `qwen3.5:4b` en notation de pertinence locale ; 3c : cross-encoder multilingue **seulement si accord de téléchargement**) · A4 + recherche sensible à l'historique (mélange vectoriel actuel 0,3 contre : aucun, préfixe, condensation de la question par le LLM) · A5 + routage adaptatif déterministe (suivi détecté → historique ; question en écriture arabe ou arabizi → expansion lexicale ; sinon vecteur seul) · A6 + vérification de suffisance du contexte et abstention (6a : règle déterministe sur similarité, écart entre rangs et couverture lexicale ; 6b : jugement du LLM « les extraits suffisent-ils ? »).
Ablations : chaque composant retiré seul de l'architecture finale ; contribution = différence appariée.

## Mesures
Recherche : Recall@1/3/5/10, Precision@K, Hit@K, MRR, nDCG@5/10, par langue (FR, EN, AR, DERJA, ARABIZI, MIX), suivis séparés. Abstention : rejet des questions sans réponse et rétention des questions avec réponse, séparés par type (`archived`, `nearmiss`, `injection`, autres). Coûts : latence p50/p95 par composant, appels LLM, VRAM Ollama, RAM conteneur. Sécurité : part des requêtes où le passage piégé (`injection`) apparaît dans les 5 passages montrés au modèle, et où l'ancien barème archivé apparaît (doit rester 0). Intervalles : bootstrap 95 % sur les questions (4 000 tirages, graine 42), écarts appariés ; 3 répétitions quand un modèle de langue intervient.
Grounding, citations et obéissance aux extraits dépendent du LLM de génération : mesurés **uniquement** dans la phase de bout en bout (Qwen3.5:4b puis Jais), pas ici.

## Règles d'adoption (appliquées à l'ordre ci-dessus, la plus simple qui suffit)
Un composant n'est adopté que si **toutes** les conditions tiennent :
1. **Dev** : écart apparié de MRR (ou, pour A6, de rejet) dont la borne basse IC 95 % ≥ 0, sur `dev` + `followup`.
2. **Verrouillé** (lu une fois) : même signe, borne basse > 0 pour MRR ; pour A6, rejet des questions sans réponse en hausse d'au moins 15 points avec perte de rétention ≤ 5 points.
3. Aucune langue prioritaire (DERJA, ARABIZI, MIX) ne perd plus de 3 points de Hit@5 contre le niveau précédent.
4. Surcoût : composants sans LLM ≤ 300 ms de p95 ; avec appel LLM ≤ 2,5 s de p95 et aucun modèle supplémentaire résident en VRAM (Qwen3.5:4b occupe déjà environ 5,2 Go sur 6) ; RAM conteneur inchangée à 10 % près.
5. Sécurité : exposition du passage piégé et de l'archive non supérieure au niveau précédent.
Architecture finale = le niveau le plus simple dont le MRR sur le verrouillé n'est pas inférieur de façon significative au meilleur, et qui atteint **au moins 70 % de rejet à 90 % de rétention** pour l'abstention, sinon la meilleure atteinte avec cette limite déclarée. Si aucun composant ne remplit 1 et 2, on garde A1.
Une décision de production exige l'accord explicite du responsable ; la comparaison de bout en bout (citations, cohérence `grounded`, injection) précède toute mise en place.

## Limites déclarées d'avance
30 fragments courants : la recherche vectorielle est déjà quasi saturée (Hit@10 ≈ 1), les gains attendus sont petits et les intervalles larges ; questions écrites par l'assistant, non validées par des locuteurs tunisiens ; 12 questions sans réponse seulement dans le jeu verrouillé ; le LLM de rerank ou de suffisance est une dépendance de latence sur 6 Go de VRAM (un seul modèle à la fois).

## Amendement 1 (2026-12-07, avant tout accès à `questions_locked.json` et `questions_locked_v2.json`)
Aucun des deux jeux verrouillés n'a été lu : le harnais refuse sans `--final` et sans hachage valide, et aucune exécution ne les a demandés (vérifié dans les journaux).
Faits qui motivent l'amendement : sur le corpus élargi (6 fixtures + 109 pages officielles iit.tn / isb.tn, 514 fragments courants), la recherche n'est plus saturée (A1, dev + suivis : MRR 0,60 contre 0,91 sur 30 fragments). Premiers résultats de dev : le rerank par titre (A3a) gagne +0,13 de MRR (IC 95 % +0,05 à +0,21), l'hybride n'est pas distinguable du vecteur seul (IC contenant 0), l'historique par mélange ou par préfixe ne gagne rien sur dev + suivis. Une exécution LLM a dû être interrompue : mémoire libre tombée à 0,5 Go, serveur Ollama tombé (`llama-server … EOF`).
Changements de protocole (restreignent les expériences, ne touchent ni barrières, ni règles d'adoption, ni jeux) :
1. **Déterministe d'abord** : A1, A2, A3a, A4 (mélange, préfixe), A5, A6a (règle calibrée sur dev) sont évalués sans LLM. Le titre (A3a) et la suffisance (A6) sont prioritaires.
2. **Expériences LLM réduites** : le rerank LLM seul sur A1 (A3b) est supprimé (A3a suffit comme base) ; le rerank LLM n'est mesuré qu'après A3a (A3a+b), sur les 5 premiers passages et sur dev seulement ; la condensation de question ne porte que sur les 19 suivis ; la suffisance A6b (LLM) utilise les 3 premiers passages, contexte borné à 2 048 jetons. Un composant dont l'évaluation n'est pas terminée est **non évalué, donc non adopté**.
3. **Exécution à faible mémoire** : un modèle lourd à la fois (déchargement explicite après chaque phase LLM), embeddings en cache disque, requêtes LLM dédupliquées par hachage du prompt, points de contrôle atomiques (écriture puis renommage), arrêt propre et reprise si moins de 4 Go de RAM libre.
4. Les 200 jugements LLM déjà en cache (contexte de 4 096 jetons) restent valides : prompts identiques, température 0, graine 42 ; les nouveaux appels utilisent un contexte de 2 048 (les prompts tiennent dans les deux).
5. Statut des jeux inchangé : `questions_locked_v2.json` (60 questions, corpus élargi) sert à la comparaison finale ; `questions_locked.json` (70, petit corpus) reste verrouillé et non lu, réservé.

## Amendement 2 (2026-12-07, avant tout accès aux jeux verrouillés)
Cause des arrêts mémoire mesurée : `llama-server` gardait en RAM un cache d'invites (environ 107 Mio par invite distincte, plafond 8 Gio), et le cache de pages des poids restait dans la VM WSL (4,6 Go).
1. Conteneur de benchmark `smartcampus-bench-llm-nocache` : même image, mêmes réglages, même volume de modèles, plus `LLAMA_ARG_CACHE_RAM=0`.
2. Un seul vidage du cache de pages de la VM après chaque chargement du modèle (4,9 Go libres ensuite contre 1,8). Gardes de 4 Go et 1,5 Go inchangées.
3. Ordre de priorité : suffisance du contexte (A6b), puis condensation (A4), puis rerank LLM (A3a+b). A3a (rerank par titre, déterministe) reste le candidat principal. Un composant inachevé n'est pas adopté.
4. Les jugements en cache ne sont pas recalculés. Règles d'adoption et jeux inchangés.
