# H+S v2 : décision et plan de migration (état au 2026-12-13)

## 1. Décision actuelle : **NO-GO** (preuve indépendante absente), **B0 reste en production**
- Résultat de développement (140 questions, gelé) : H+S (a) +probables v2 remplit les critères figés (ΔMRR +0,032 [+0,009 ; +0,061], refus à tort 6 contre 7, citations 82/90 contre 82/89, p95 5,95 s contre 6,59 s, VRAM +261 Mio ≤ 300), **mais** jeu exposé, résolveur réglé dessus, 13 pages non validées, exactitude non relue. Cela autorise la validation indépendante, pas l'adoption.
- Statut humain mesuré par `check_annotations.py` : **0 annotation** (16 pages, 35 paires, 24+16 réponses de l'échantillon, 220 questions étudiantes). 311 éléments bloquants. Aucune nouvelle évaluation n'est lancée tant qu'ils ne sont pas levés.

## 2. Vérification des 16 pages : automatique ≠ approbation humaine
- **Automatique** (`verify_pages_auto.py` → `verification-automatique-16-pages.csv`, captures du site déjà sauvegardées, sans réseau, ne touche pas `revue-pages-probables.csv`) : 6 pages « SUPPORTE » (titre concordant + page doublon liée dans un listing officiel : genie-informatique, licence-genie-logiciel…, comptabilite-3, droit-des-affaires, finance-dentreprise…, programme-lba), 7 « PARTIEL » (titre concordant mais **aucune de ces pages n'est liée depuis les listings capturés** : audit-interne, finance-islamique, ingenierie-economique-et-financiere, licence-nationale-en-droit, agroalimentaire, les deux pages IIT management des systèmes industriels), 3 « NON_CONCLUANT » (pages ambiguës, aucun programme proposé).
- Limite : même source (menus et titres capturés) que celle ayant servi à construire le mapping ; c'est une cohérence, pas une indépendance. Les captures ne sont pas le site en direct.
- **Approbation humaine requise : 16 sur 16, aucune donnée.** Surtout : les 7 « PARTIEL » (relation parent/niveau), les 6 doublons (la bonne page est-elle la plus récente ?), et les 3 ambiguës (laisser hors filtre strict si non tranchées).

## 3. Ce qu'il reste à faire par des humains (dans l'ordre)
1. 16 décisions de pages (`distribution/revue-pages.html`) ; une correction rejoue un nouveau gel (l'ancien est conservé).
2. Relecture à l'aveugle : 24 réponses identiques + 35 paires, 2 relecteurs ; critères : exactitude, la réponse traite la question, citation valide.
3. ≈ 160 questions `answerable` + 40 + 20, écrites par des étudiants (FR, EN, AR, Derja, Arabizi), attestations ; pages attendues fixées par 2 relecteurs depuis le site en ligne ; arbitrage ; fichier verrouillé et haché.
4. `check_annotations.py` : code 0 ; `freeze_v2.py --check` : « GEL INTACT ».
5. **Une seule** exécution B0 contre H+S v2 (mêmes questions, corpus, modèle `qwen3.5:4b`, GPU), puis application sans retouche de `CRITERES-COMPARAISON.md` : MRR, Hit@1/3/5, exactitude relue, citations, refus à tort, mauvais établissement, p95, VRAM.

## 4. Règle d'adoption
GO seulement si, sur le jeu indépendant : ΔMRR (ou Hit@3) avec IC 95 % bas ≥ 0 et ≥ +0,03 ; 0 réponse « mauvais établissement » ; pas plus de réponses sans page que B0 ; citations ≤ 2 points sous B0 ; aucun fait faux de plus que B0 sur l'échantillon relu ; p95 ≤ B0 + 0,3 s ; VRAM ≤ +300 Mio ; aucune régression par langue (n ≥ 20). Un seul critère manqué = NO-GO.

## 5. Si NO-GO : B0 conservé ; faiblesses restantes
Résolveur réglé sur des questions vues (alias « transport et logistique » ajouté pour une seule question) ; dépendance à des pages « probables » ; citation `d023` (bonne page classée 1ʳᵉ, autre page citée) ; gains surtout de rang, pas de pages en plus (Hit@3 inchangé sur les questions non circulaires) ; échantillon trop petit si l'effet réel est < +0,03 ; agentique A non retenu avec ce modèle (invente l'établissement). Pistes sans migration : corriger le résolveur sur de nouveaux échecs, ou valider seulement les pages confirmées.

## 6. Si GO : plan de migration sûr (à approuver séparément ; rien n'est modifié ici)
Le bras H+S v2 fonctionne **en mémoire** : aucune modification de schéma ni de `program_id` n'est nécessaire.
1. **Packaging** : porter `Mapping` + `resolve2` + SQL restreint de `comparison/hierarchy_bench.py` dans un module de service ; le mapping validé devient un fichier versionné et haché, chargé au démarrage (pas de table).
2. **Drapeau** : `RAG_HIERARCHY_MODE=off|shadow|on` (défaut `off`) et `RAG_HIERARCHY_CANARY_PERCENT`, documentés dans `.env.example`.
3. **Repli B0 automatique** : exception, délai dépassé, aucun nœud résolu, mapping absent ou périmé, ou moins de passages que le seuil minimal → recherche de production inchangée. Les pages non présentes dans le mapping (nouveau crawl) restent dans B0.
4. **Shadow** (sans effet utilisateur) : calculer H+S en plus de B0, journaliser les écarts de classement et le mode (`scoped`, `blocked`, `fallback-*`), sans les servir ; vérifier latence et VRAM en charge réelle.
5. **Canari** : 5 % → 25 % → 100 % des sessions (hachage de session stable), un palier au moins une semaine, avec relecture d'un échantillon à chaque palier.
6. **Surveillance et seuils d'arrêt** : taux de refus et de « no_evidence », mauvais établissement répondu (doit rester 0), taux de repli, p95 (> B0 + 0,3 s), VRAM (> +300 Mio), erreurs ; au moindre dépassement, retour à `off`.
7. **Retour arrière** : passer `RAG_HIERARCHY_MODE=off` (immédiat, sans déploiement, sans migration de données) ; le mapping versionné permet de revenir à la version précédente.
8. **Gouvernance** : propriétaire du mapping, revue à chaque ré-crawl, test de non-régression (140 + jeu indépendant) dans la CI avant chaque changement du mapping ou du résolveur.
9. Option ultérieure, avec accord explicite : enrichir `program_id` en base (migration) uniquement si le besoin dépasse la mémoire.
