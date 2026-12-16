# Check-list GO / NO-GO : H+S (a) +probables v2

Cocher uniquement avec une preuve. `[x]` = vérifié aujourd'hui ; `[ ]` = en attente d'une action humaine.

## A. Préparation (faite)
- [x] Implémentation et configuration gelées, empreintes dans `FIGE-V2.json` / `.sha256` ; `python freeze_v2.py --check` → « GEL INTACT ».
- [x] Résultats de développement documentés (`RAPPORT-B0-vs-HS.md`), production, base, schéma et modèles inchangés.
- [x] Gabarit de jeu indépendant vide (220 lignes) et protocole (`PROTOCOLE-JEU-INDEPENDANT.md`).
- [x] Dossier de validation des pages (`revue-pages-probables.csv`, 13 probables + 3 ambiguës).

## B. Prérequis humains (aucun n'est fait)
- [ ] 16 pages (13 probables + 3 ambiguës) : décision + validateur pour chacune (`revue-pages-probables.csv`) ; les « rejeter/corriger » modifient le mapping **avant** le gel final (nouveau gel, ancien conservé).
- [ ] 3 pages ambiguës : tranchées ou laissées hors filtre strict (statut actuel).
- [ ] Échantillon représentatif (24 réponses identiques) relu (`WORKFLOW-VALIDATION.md` §2b).
- [ ] 35 paires relues à l'aveugle par 2 relecteurs (`WORKFLOW-VALIDATION.md` §2) ; l'ancienne relecture des 30 réponses n'est plus bloquante.
- [ ] ≈ 160 questions `answerable` + 40 `unanswerable` + 20 `wrong_institution` écrites par des étudiants, attestations signées.
- [ ] Pages attendues fixées par deux relecteurs, en aveugle, depuis le site (accord documenté) ; fichier verrouillé et haché **avant** exécution.
- [ ] `python check_annotations.py` → code de sortie 0.

## C. Exécution unique (après B)
- [ ] `freeze_v2.py --check` intact (sinon nouveau gel documenté) ; B0 et H+S v2 exécutés une fois, mêmes conditions.

## D. Critères de GO pour poursuivre vers une intégration (fixés avant exécution)
Reprendre `CRITERES-COMPARAISON.md` sans retouche, sur le jeu indépendant :
- [ ] ΔMRR (ou Hit@3) contre B0 : IC 95 % bas ≥ 0 et ≥ +0,03.
- [ ] Mauvais établissement : 0 réponse donnée ; sans page : pas plus de réponses que B0.
- [ ] Citations : au plus 2 points sous B0 ; aucune régression systématique par langue (n ≥ 20 par langue au minimum de lecture).
- [ ] Exactitude relue : aucun fait faux de plus que B0 sur l'échantillon relu.
- [ ] Latence p95 ≤ B0 + 0,3 s ; VRAM supplémentaire ≤ 300 Mio, marge ≥ 400 Mio.

## E. Décision
- **NO-GO si** un seul critère D échoue, ou si une case B reste vide : B0 reste en production.
- **GO** ouvre seulement une tâche d'intégration séparée (migration `program_id`, `web_pages.py`, passage du programme dans le chat), à approuver à part. Rien de tout cela n'est fait ici.
