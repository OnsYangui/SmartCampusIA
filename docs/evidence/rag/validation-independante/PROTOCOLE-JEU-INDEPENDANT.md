# Protocole du jeu indépendant (≈ 160 questions avec réponse + cas négatifs)

`modele-questions-etudiants.csv` est un **gabarit vide** : 220 lignes pré-allouées (identifiant, catégorie, langue). Aucune question n'a été écrite ni suggérée par Claude ; toute question ajoutée par Claude ne pourrait pas être présentée comme indépendante.

| Catégorie | FR | EN | AR | Derja | Arabizi | Total |
|---|---|---|---|---|---|---|
| `answerable` (une page du site répond) | 40 | 30 | 30 | 30 | 30 | **160** |
| `unanswerable` (le site ne contient pas la réponse) | 8 | 8 | 8 | 8 | 8 | 40 |
| `wrong_institution` (programme réel, mais nommé chez l'autre établissement) | 4 | 4 | 4 | 4 | 4 | 20 |

160 réponses attendues : ordre de grandeur nécessaire pour détecter +0,03 de MRR à 80 % de puissance (écart-type apparié observé 0,134 ; `analysis-v2.txt`). Si l'écart-type réel est plus grand, il en faut plus.

## Règles d'indépendance (toutes obligatoires)
1. **Auteurs** : étudiants (ou futurs étudiants) IIT/ISB qui n'ont vu ni `mapping-final.csv`, ni le résolveur, ni `questions_dev_official.json`, ni `questions_hierarchy_dev.json`. Ils écrivent librement, dans leur langue réelle (Derja et Arabizi tels qu'ils les écrivent, sans traduction depuis le français). Chaque ligne porte l'attestation signée par l'auteur (colonne dédiée). Pas d'IA pour écrire ni reformuler.
2. **Répartition conseillée** (non obligatoire par question) : couvrir les deux établissements, les trois niveaux (licence, ingénieur, mastère), admission, frais, débouchés, contenu, contact ; ≈ 20 % de questions de suivi (remplir `question_precedente_si_suivi`).
3. **Page attendue** : fixée par **deux relecteurs** qui cherchent la réponse **sur le site officiel en ligne**, sans ouvrir le mapping ni la base. Ils notent l'URL et l'extrait exact qui répond. Le relecteur 2 travaille en aveugle (il ne voit pas la réponse du relecteur 1). Désaccord → arbitre ; pas d'accord → question écartée. Aucune page attendue n'est déduite d'un nœud du mapping ni d'un résultat du système.
4. **`unanswerable`** : les relecteurs vérifient sur le site que l'information est absente (page cherchée, date de vérification dans `remarques`). **`wrong_institution`** : ils vérifient que le programme n'existe que dans l'autre établissement.
5. **Ordre** : questions écrites → pages attendues fixées par les relecteurs → fichier verrouillé (SHA-256 consigné) → **seulement ensuite** correspondance URL → identifiant interne du corpus, puis exécution. Aucune question n'est modifiée après le verrouillage.
6. **Exécution** : une seule fois, B0 contre H+S v2 (+ probables), sur le code gelé (`freeze_v2.py --check` doit répondre « GEL INTACT »). Critères : ceux de `CRITERES-COMPARAISON.md`, sans retouche.
7. **Rapport** : tout résultat est publié, y compris défavorable ; les questions écartées sont listées avec leur motif.
