# Correctif du résolveur (v2), figé avant le rejeu (2026-12-13)

## Statut : rejeu de RÉGRESSION en développement, pas une preuve
Les défauts corrigés ont été **observés sur ces mêmes 140 questions** (voir `CONCLUSION.md`). Un meilleur score
sur ces questions ne démontre donc rien sur des questions nouvelles. Les critères de décision sont
**inchangés** (`CRITERES-COMPARAISON.md`, hachage dans `FIGE.sha256`). Les résultats v1 sont conservés tels quels
(`results/HSA.json`, `HSB.json`, `HSA-probable.json`) ; v2 s'ajoute (`*-v2.json`), activé par `--resolver v2`.

## Défauts observés (v1)
1. Un nom de formation distinctif reconnu **sans page active** (page « probable » en mode strict) laissait le
   résolveur se rabattre sur le domaine général (« finance »), et la recherche était enfermée hors de la bonne
   page. Cas : `d006`, `d047`, `h011`, `h047`, `h052` (finance islamique) ; `d046` (management industriel).
2. Le pluriel empêchait la reconnaissance (« industriel » contre « industriels »).
3. Le libellé « Transport et Logistique » du listing officiel ISB n'était relié à aucune page (`d005`).

## Règles de v2 (les seules modifications)
- **R1 veto.** La reconnaissance par nom est calculée sur **tous** les nœuds officiels, actifs ou non, y compris
  ceux sans page. Si le meilleur nom reconnu (nombre de mots distinctifs, puis fraction) est **strictement
  meilleur** que le meilleur nom reconnu parmi les nœuds actifs, et qu'il est inactif, aucun filtre n'est posé :
  repli sur la recherche de production (B0). On ne filtre pas quand on sait que la bonne page est exclue.
- **R1 bis, mauvais établissement.** Si le meilleur nom reconnu (actif ou non) n'existe que dans l'autre
  établissement que celui nommé, la recherche est bloquée comme en v1 (le programme n'est pas offert là).
- **R2 pluriels.** Les mots de plus de 4 lettres perdent un « s » final, pour les noms de nœuds comme pour les
  questions.
- **R3 alias officiel.** `ISB/lic/ing-eco-fin` reçoit l'alias « transport et logistique » : le listing officiel
  `isb.tn/licences-program/` porte ce libellé pour une URL de cette famille, et le texte de la page dit « former des
  cadres spécialisés en gestion de transport … planification de la mobilité ». Le statut du nœud reste « probable ».
- Le nœud officiel sans page « Co-constructed Professional Master's Degree in Business Law » est enregistré (inactif).

## Ce qui ne change pas
Mapping (`mapping-final.csv`), statuts, bras, questions, générateur, contrôles de réponse, critères, seuils.
Le bras A n'est pas rejoué : le correctif ne traite pas son planificateur.

## Bras rejoués (140 questions chacun)
`HSA` strict, `HSB` strict, `HSA` avec `confirme,probable`.
