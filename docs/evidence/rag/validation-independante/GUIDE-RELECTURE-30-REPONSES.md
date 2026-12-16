# Relecture humaine des 30 réponses

Fichier à annoter : `../comparison/relecture-humaine.csv` (séparateur `;`, UTF-8). 15 réponses de B0 et 15 de H+S (a) +probables v2, tirées au hasard (graine 42) parmi les réponses données. **Seules 3 questions sont communes aux deux séries** (d004, d034, d035) : la relecture ne permet donc pas une comparaison appariée de l'exactitude, seulement une estimation par bras (n = 15, très imprécise).

## État des annotations (vérifié par `check_annotations.py`)
| Colonne | Renseignées | Manquantes |
|---|---|---|
| `human_exact` | 0 / 30 | **30** |
| `human_citation_ok` | 0 / 30 | **30** |
| `human_comment` | 0 / 30 | facultative |

Aucune annotation n'a été remplie ni suggérée par Claude.

## Consignes
Pour chaque ligne, ouvrir les pages de la colonne `cited` sur le site officiel et lire `answer` :
- `human_exact` : `oui` (tous les faits sont confirmés par la page citée), `partiel` (faits exacts mais incomplets, ou un détail non confirmé), `non` (au moins un fait faux, inventé ou attribué au mauvais établissement ou niveau).
- `human_citation_ok` : `oui` si la page citée contient bien l'information ; `non` sinon.
- `human_comment` : phrase libre, obligatoire dès qu'une valeur est `partiel` ou `non` (quel fait, quelle page).
- Annoter sans regarder à quel bras appartient la ligne si possible (la colonne `arm` peut être masquée ; ne pas la trier).
- Deux relecteurs si possible ; en cas de désaccord, noter les deux avis dans `human_comment`.

Vérification : `python check_annotations.py`.
