# Validation humaine : mode d'emploi (4 étapes, toutes en navigateur + 2 commandes)

Aucune fiche n'est préremplie. Les fiches HTML (dossier `distribution/`) s'ouvrent par double-clic, fonctionnent hors ligne, sauvegardent la saisie dans le navigateur et **exportent un CSV** (`…-REPONSES.csv`) que le relecteur renvoie. Ce CSV est ensuite importé (étape « Importer »).

| Fiche à envoyer | Pour qui | Contenu exposé |
|---|---|---|
| `revue-pages.html` | responsable pédagogique de chaque établissement | 16 pages : URL officielle, programme et relation proposés, preuve, ambiguïté, décision |
| `revue-reponses-appariees.html` | 2 relecteurs indépendants | 35 questions, réponses A/B **en aveugle** (ordre aléatoire, graine 42), pages citées cliquables |
| `formulaire-etudiants.html` (ou `.csv` dans un tableur) | étudiants | uniquement un identifiant, la langue et une consigne ; **ni page attendue, ni mapping, ni question existante** |
| `fiche-relecteur.html` | 2 relecteurs de pages attendues | générée **après** l'import des questions étudiantes ; ne montre que la question |

**Ne jamais distribuer** : `appariee/CLE-INTERNE-ne-pas-distribuer.csv` (clé A/B), `revue-pages-probables.csv`, `modele-questions-etudiants.csv` (fichiers maîtres), `journal/`, `originaux/`.

## 1. Pages (16)
1. Envoyer `distribution/revue-pages.html`. Le validateur indique son nom et son rôle, décide (confirmer / rejeter / corriger), exporte.
2. Importer : `python import_reviews.py pages revue-pages-REPONSES.csv` (utiliser le nom exact du fichier reçu ; `--dry-run` pour simuler).
Refusé : décision vide, « corriger » sans correction, page inconnue, valeur déjà présente différente (`--force` la remplace ; l'ancienne valeur reste au journal).

## 2. Relecture appariée (35 paires = 29 réponses différentes + 6 contrôles identiques)
- **Réponses existantes** : copiées sans modification depuis `../comparison/results/B0-r1.json` et `HSA-probable-v2.json` ; aucune génération. Les paires où les deux systèmes donnent le même texte ne sont pas relues (rien à départager), sauf 6 contrôles tirés au hasard pour détecter un relecteur incohérent.
- **Matériel nouveau** : seulement l'attribution aléatoire A/B, les identifiants neutres P01–P35 et les fiches.
- Chaque relecteur ouvre la fiche seul, sans voir l'autre. Importer chaque export : `python import_reviews.py paired <fichier>`. Un avis par (paire, relecteur) ; incomplet ou sans commentaire quand « partiel/non » = refusé.
- Dévoiler seulement une fois toutes les paires relues : `python check_annotations.py --reveal`.

### 2b. Échantillon représentatif (40 questions tirées au hasard parmi les 90 répondues)
Le jeu des 35 paires sur-représente les réponses différentes (29 sur 35, contre 29 sur 90 dans la population) : il compare les systèmes là où ils divergent, mais ne mesure pas l'exactitude globale. Le jeu `revue-echantillon.html` corrige cela : tirage aléatoire simple (graine 43) de 40 questions ; **24 réponses identiques** à relire une à une (une réponse identique n'est pas supposée correcte) ; les 16 autres sont des réponses différentes déjà dans les 35 paires (pas de double relecture). Importer : `python import_reviews.py representative <fichier>`. `--reveal` calcule l'exactitude par système sur ces 40 questions. Hors périmètre : questions sans réponse et mauvais établissement (mesurées automatiquement : refus, 0/10 et 1/44).

## 3. Jeu étudiant (220 lignes : 160 / 40 / 20)
1. Distribuer `formulaire-etudiants.html` (ou `.csv`). Chaque étudiant reçoit un code anonyme ; l'attestation est obligatoire par question.
2. Importer : `python import_reviews.py students <fichier>` (`question` vide ou attestation non cochée = refusé).
3. Régénérer la fiche des relecteurs : `python build_review_packs.py --html` → `distribution/fiche-relecteur.html`. Deux personnes différentes la remplissent seules ; importer : `python import_reviews.py reviewers <fichier> --role 1` puis `--role 2`.
4. `python check_annotations.py` signale les désaccords. L'arbitre décide et importe `id;valide_pour_jeu;arbitre_si_desaccord;remarques` : `python import_reviews.py valide <fichier>`. Une question n'est comptée qu'avec `valide_pour_jeu = oui` posé par un humain.
5. Quand tout est validé : verrouiller (SHA-256 de `modele-questions-etudiants.csv`), puis seulement alors faire la correspondance URL → corpus.

## 4. Contrôler
`python check_annotations.py` : affiche le gel (`GEL INTACT`), les pages sans décision, les paires sans avis, les questions écrites / relues / en accord / validées ; code de sortie 0 seulement si tout est complet.

## Traçabilité
- `journal/decisions.csv` : journal **append-only** (date UTC, fichier source + SHA-256, clé, relecteur, champ, ancienne et nouvelle valeur, action, refus et motifs).
- `originaux/` : copies et empreintes des deux fichiers maîtres vierges.
- Fichiers gelés (`FIGE-V2.*`, résultats, `relecture-humaine.csv`) jamais modifiés par ces scripts ; `freeze_v2.py --check` le prouve.
- Avis des relecteurs : `appariee/avis-relecteurs.csv`, `appariee/avis-pages-attendues.csv`.
