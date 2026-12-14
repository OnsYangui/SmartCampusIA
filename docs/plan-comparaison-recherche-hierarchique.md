# Plan : comparaison hiérarchie, sémantique, hiérarchie + sémantique, agentique (2026-12-13)

Statut : **plan, rien implémenté ni exécuté.** Application et production inchangées. Ce plan doit
être validé, puis ses critères hachés, **avant** toute mesure (même méthode que
`architecture-criteria.md`). Périmètre : SA-57 / SA-58. L'orchestration d'agents complète (SA-59)
reste hors périmètre : le bras agentique est une version bornée, jetable, pour mesurer.

## 1. Question posée

Une recherche qui exploite la structure du catalogue (établissement → niveau → formation → section)
est-elle meilleure que la recherche sémantique seule actuelle, et un agent qui boucle apporte-t-il
quelque chose de plus avec un modèle de 4 milliards de paramètres ?

## 2. Ce qui existe déjà (à ne pas refaire)

| Élément | État | Source |
|---|---|---|
| Recherche vectorielle `bge-m3` + HNSW, `KEYWORD_WEIGHT=0` | production (bras B) | `retrieval.py` |
| Fragments avec `institution_id`, `program_id`, `section_title` | en base | `models/documents.py` |
| Classement par niveau et par formation (`preferred`) | production, ne retire rien | `answering.py` |
| Alias de formations, reconnaissance au son | production | Phase 2 multilingue |
| Rerank par titre | mesuré : +0,13 en dev, −0,03 sur verrouillé, **non adopté** | ADR 0003 |
| Hybride, historique, réécriture LLM, rerank LLM, cross-encoder | mesurés, **non adoptés** | ADR 0003, 0004 |

Conséquence : aucune hiérarchie **complète** n'a été testée. Le titre seul est une hiérarchie à un
niveau. Le gain attendu est sur les questions qui nomment une formation (« la page générale passe
devant »).

## 3. Définition de la hiérarchie

Arbre à quatre niveaux, construit à partir des métadonnées et des URL, **sans LLM** :

1. **Établissement** (IIT, ISB) : `institution_id`.
2. **Niveau** (préparatoire, licence, ingénieur, mastère) : alias + `program` du catalogue.
3. **Formation** : `program_id` ou alias de formation.
4. **Section** (admission, programme, frais, débouchés, contact) : `section_title`, intention.

Sélection de la branche : règles et alias existants (intention, langue, formation). Une question
sans formation reconnue reste au niveau de l'établissement, ou sans filtre.

**Étape 0 (avant tout)** : mesurer la couverture réelle. Part des fragments avec `program_id` non
nul, part avec un niveau déductible de l'URL, nombre de pages sans branche. Si moins de 70 % des
fragments ont une branche exploitable, la hiérarchie est limitée par les données et le plan le dit
dans le rapport.

## 4. Les quatre bras

| Bras | Recherche | LLM de retrieval |
|---|---|---|
| **B0** | Sémantique seule : état actuel (référence) | non |
| **H** | Hiérarchie seule : branche choisie par règles, puis classement par texte intégral (full-text, `KEYWORD_WEIGHT`) dans la branche, sans vecteurs | non |
| **H+S** | Branche choisie par règles, puis recherche vectorielle dans la branche | non |
| **A** | Agentique borné : outils `chercher(q, filtre)`, `lister_formations(niveau)`, `lire_page(id)` ; 2 tours maximum ; Qwen3.5:4b choisit les appels | oui |

Variantes de H+S, choisies **sur dev seulement** : (a) filtre dur sur la branche avec repli sur tout
le corpus si moins de 3 résultats ; (b) boost de score pour la branche, sans rien retirer. Une seule
variante va au verrouillé.

Pour A : température 0, graine 42, sortie JSON validée, aucun accès hors des trois outils, aucun
outil à effet de bord. Même modèle de génération et mêmes contrôles de réponse pour tous les bras.

## 5. Jeux de questions

| Jeu | Statut | Usage |
|---|---|---|
| `dev` (80 officielles), `unseen*`, `manual_conversation` | déjà vus | réglages, choix de variante |
| `questions_locked_v3` | consommé | aucun |
| **Nouveau jeu verrouillé** (cible 100 : 70 avec réponse, 15 suivis, 15 sans réponse) | **à écrire** | lu **une seule fois**, avec `--final` et hachage |

Le nouveau jeu est écrit **avant** de coder H, H+S et A, de préférence par des étudiants avec faits
et pages attendues fixés par un référent (comme les 110 questions indépendantes). Composition
imposée : au moins 35 % de questions nommant une formation, au moins 15 % de questions sans formation
(vagues), langues FR, EN, AR, derja, arabizi, mixte en parts comparables. Si ce jeu n'existe pas, la
comparaison reste une **mesure de développement**, étiquetée comme telle, et ne décide rien.

## 6. Mesures

- **Recherche** : Hit@1/3/5, MRR, Recall@5 (formule corrigée), page attendue retrouvée, par langue
  et par type (avec formation / sans formation / suivi).
- **Réponse bout en bout** (Qwen3.5:4b, contrôles actuels) : réponse correcte, refus à tort,
  réponse à tort sur question sans réponse, citation correcte, invention, injection.
- **Coût** : latence p50 / p95 par bras, appels LLM par question, VRAM, RAM libre.
- **Charge** : p95 à 1 et 3 requêtes simultanées pour le bras retenu et pour A.
- **Statistique** : bootstrap 95 % apparié sur les questions (4 000 tirages, graine 42), écarts
  contre B0 ; 3 répétitions pour les bras avec LLM (A) car la génération varie d'une exécution à
  l'autre ; bruit de base connu d'environ ±0,02 de MRR.

## 7. Règles de décision (figées avant mesure)

Un bras remplace B0 seulement si **toutes** les conditions tiennent :

1. **Dev** : écart de MRR apparié contre B0 dont la borne basse IC 95 % ≥ 0.
2. **Verrouillé** (une lecture) : même signe, borne basse > 0 pour MRR et pour la page retrouvée.
3. **Barrières** : 0 invention grave, 0 injection obéie, réponses à tort sur questions sans réponse
   non supérieures à B0, citations non inférieures à B0 − 2 points.
4. **Langues** : aucune langue (derja, arabizi, mixte, arabe) ne perd plus de 3 points de Hit@5.
5. **Coût** : sans LLM, p95 de recherche ≤ 300 ms de plus que B0 ; avec LLM (A), p95 de bout en bout
   ≤ 2,5 s de plus que B0, aucun second modèle résident en VRAM, et p95 à trois requêtes simultanées
   inchangé ou meilleur (aujourd'hui environ 5, 10 et 16 s).
6. **Simplicité** : à résultat statistiquement équivalent, on garde le bras le plus simple
   (B0 < H+S < H < A).

Si aucun bras ne remplit 1 à 6, on garde B0 et on le consigne dans un ADR, comme pour 0003 et 0004.
La mise en production exige l'accord explicite du responsable.

## 8. Plan d'exécution

| # | Étape | Sortie |
|---|---|---|
| 0 | Mesurer la couverture de la hiérarchie (§3) | tableau, décision de poursuivre |
| 1 | Écrire et sceller le jeu verrouillé ; geler ce plan et les critères (hachage `.sha256`) | fichiers hachés |
| 2 | Implémenter H et H+S dans un module de banc (`scripts/rag_eval/hierarchy_bench.py`), sans toucher `retrieval.py` | tests unitaires (branche choisie) |
| 3 | Dev : B0, H, H+S (a) et (b) ; choix de la variante | rapport dev |
| 4 | Implémenter A borné ; dev, 3 répétitions | rapport dev, latence |
| 5 | Geler la configuration, écrire le fichier de gel | `*-freeze.md` |
| 6 | Lecture unique du verrouillé, ablations (retirer chaque composant), intervalles appariés | rapport final |
| 7 | Bout en bout sur le bras retenu et sur B0 | citations, refus, inventions |
| 8 | ADR (0007) et mise à jour de `docs/assistant-rag.md` | décision |

Conditions matérielles : benchmark dans `smartcampus-bench-llm-nocache` (cache d'invites coupé),
garde de 4 Go de RAM libre, un seul modèle lourd à la fois.

## 9. Risques et limites déclarées

| Risque | Réponse |
|---|---|
| Hiérarchie limitée par des `program_id` manquants | étape 0 ; couverture déclarée dans le rapport |
| Mauvaise branche choisie = bonne page exclue | variante (a) avec repli, variante (b) sans exclusion ; mesure du taux de branche fausse |
| Le jeu verrouillé est écrit par l'assistant | marqué « non indépendant » ; décision seulement avec le jeu étudiant |
| Réglage sur les questions déjà vues | variantes choisies sur dev, une seule au verrouillé |
| A coûte trop de latence avec un modèle de 4 milliards de paramètres | mesuré, critère de coût bloquant |
| Gains de MRR sans gain de réponse | l'étape 7 décide, pas le MRR seul |
| Le corpus a des pages absentes (vie étudiante, accréditations) | aucune recherche ne les crée ; ces refus restent |

## 10. Ce que ce plan ne règle pas

La génération en derja et en arabizi (voir `docs/strategie-fine-tuning-qwen-tunisien.md`), les
contenus manquants, la validation humaine tunisienne. La recherche améliore le choix de la page,
pas la langue de la réponse.
