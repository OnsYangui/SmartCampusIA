# Dossier de validation indépendante : H+S v2 (candidat, non déployé)
| Fichier | Rôle |
|---|---|
| `FIGE-V2.json`, `FIGE-V2.sha256`, `freeze_v2.py` | gel de l'implémentation et de la configuration, vérification `--check` |
| `revue-pages-probables.csv` | 13 pages probables + 3 ambiguës à valider (sources officielles, relations proposées, ambiguïtés, questions dépendantes) |
| `modele-questions-etudiants.csv`, `PROTOCOLE-JEU-INDEPENDANT.md` | gabarit vide du jeu indépendant et règles |
| `PLAN-EVALUATION-AUTOMATISEE.md`, `verify_pages_live.py`, `verification-site-en-direct.csv`, `preuves-site-*/` | **voie sans relecteur humain** (préférée si aucun relecteur) : plan, vérification des 16 pages sur le site en direct, instantanés hachés |
| `DECISION-ET-MIGRATION.md`, `verify_pages_auto.py`, `verification-automatique-16-pages.csv` | décision NO-GO actuelle, plan de migration conditionnel, vérification automatique des 16 pages (≠ approbation humaine) |
| `DISTRIBUTION.md`, `QA-RAPPORT.md` | qui reçoit quoi + messages types ; contrôle qualité avant distribution |
| `WORKFLOW-VALIDATION.md` | **mode d'emploi** : fiches, import, vérification |
| `distribution/`, `appariee/`, `journal/`, `originaux/`, `build_review_packs.py`, `import_reviews.py` | fiches HTML/CSV à envoyer, clé A/B interne, journal, originaux vierges, outils |
| `GUIDE-RELECTURE-30-REPONSES.md` (+ `../comparison/relecture-humaine.csv`) | ancienne relecture non appariée (conservée, remplacée par la relecture appariée) |
| `RAPPORT-B0-vs-HS.md`, `citation_regressions.py`, `citation-regressions.txt` | synthèse B0 / v1 / v2 |
| `CHECKLIST-GO-NOGO.md`, `check_annotations.py` | décision et contrôle des annotations manquantes |
