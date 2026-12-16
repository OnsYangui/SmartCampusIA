# Fichiers conservés hors de Git (et conséquences pour la reproductibilité)

État : 2026-12-14. Ces 217 fichiers existent localement et dans une sauvegarde hors dépôt ; leurs empreintes SHA-256 sont dans `HORS-GIT-MANIFESTE.sha256`. Ils ne sont pas versionnés pour le moment.

| Groupe | Nombre | Pourquoi hors Git | Ce qui en dépend |
|---|---|---|---|
| `auto-ind/snapshots/*.html` | 93 | copies des pages publiques IIT/ISB (contenu tiers, volumineux) | `validate.py`, `snapshot.py` (comparaison), `freeze_auto_ind.py --check` (hachages des 93 pages) |
| `auto-ind/pages.jsonl` | 1 | texte des mêmes pages + texte indexé de la base | `validate.py`, `generate.py`, `freeze_auto_ind.py --check` |
| `preuves-site-2026-12-13/` | 22 | copies HTML des 16 pages vérifiées en direct | pièces justificatives de `verification-site-en-direct.csv` ; non requis pour un recalcul |
| captures `*.png` | 92 | images volumineuses, sans effet sur le calcul | images citées par les README de `docs/preuves-*` et de `scripts/rag_eval/resultats-*` : liens d'image cassés tant qu'elles ne sont pas restaurées |
| `auto-ind/log-*.txt` | 8 | journaux temporaires de génération | aucun (les rejets sont dans `rejets-*.jsonl`, versionnés) |
| `docs/fusion-frontend-proposition.patch` | 1 | hors périmètre RAG (frontend) | aucun |

## Conséquences
- **Revérifier le gel AUTO-IND sur un clone** (`python freeze_auto_ind.py --check`) échoue tant que `snapshots/` et `pages.jsonl` ne sont pas restaurés : le script hache ces fichiers. Restaurer depuis la sauvegarde, puis vérifier chaque fichier avec `HORS-GIT-MANIFESTE.sha256` et `SNAPSHOT-SHA256.txt`. Reprendre les pages en direct (`snapshot.py`) ne redonnerait pas les mêmes octets : le site peut avoir changé.
- **Relancer `validate.py`** demande les mêmes fichiers.
- **Les jeux A et B, les rapports, les résultats de benchmark, les manifestes et les empreintes sont versionnés** : ils permettent de relire et de comparer les chiffres sans les pages.
- **Gel v2 (`FIGE-V2.json`)** : il hache des fichiers suivis de l'application (`answering.py`, `knowledge.py`, `config.py`, etc.). Il décrit le code du commit `e8ca952` (base de `feat/SA-58-rag-final-validation`). Après fusion de `origin/develop`, `answering.py`, `knowledge.py` et `config.py` changent : `freeze_v2.py --check` indiquera alors « GEL ROMPU » pour ces trois fichiers. Ce n'est pas une corruption : vérifier sur `e8ca952` (`git checkout e8ca952 -- <fichiers>` dans un répertoire de travail séparé) et ne jamais réécrire `FIGE-V2.json`.
- **Base de données** : les expériences ont été faites sur `smartcampus_demo` avec le schéma d'avant les migrations 0018 à 0027 de `develop`. Les rejouer demande ce schéma ou une copie de base équivalente.
