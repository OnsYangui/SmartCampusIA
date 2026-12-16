# Distribution : qui reçoit quoi (1 fichier par personne, jamais le dossier)

| Destinataire | Envoyer **uniquement** | Il/elle renvoie |
|---|---|---|
| Étudiants (écriture des questions) | `distribution/formulaire-etudiants.html` (ou `.csv` à ouvrir dans un tableur) | `formulaire-etudiants-REPONSES.csv` |
| Responsables pédagogiques IIT / ISB (pages) | `distribution/revue-pages.html` | `revue-pages-REPONSES.csv` |
| 2 relecteurs de réponses (aveugle) | `distribution/revue-reponses-appariees.html` **et** `distribution/revue-echantillon.html` | `revue-reponses-appariees-REPONSES.csv`, `revue-echantillon-REPONSES.csv` |
| 2 relecteurs de pages attendues (après les étudiants) | `distribution/fiche-relecteur.html` | `fiche-relecteur-REPONSES.csv` |

**Ne jamais envoyer** : `appariee/`, `journal/`, `originaux/`, les fichiers maîtres `.csv` à la racine, les scripts, ni le dossier entier (la clé A/B et les pages attendues y sont). Envoyer le fichier en pièce jointe, pas un dossier partagé en lecture.

## Message aux étudiants (à copier)
> Bonjour, merci de nous aider à tester l'assistant d'orientation IIT/ISB. Ouvre le fichier joint dans ton navigateur (double-clic). Écris **tes** questions, comme tu les poserais vraiment, dans la langue indiquée (dialecte et arabizi comme tu les écris sur ton téléphone). Pas d'IA, ne cherche pas la réponse avant d'écrire, et ne montre pas le fichier à d'autres. Tu peux laisser des cases vides. Coche la case « je l'ai écrite moi-même » pour chaque question. Clique sur « Exporter », puis renvoie le fichier téléchargé. Ton code anonyme : ______.

## Message aux relecteurs de réponses (à copier)
> Bonjour, ouvre le fichier joint dans ton navigateur. Chaque fiche montre une question et une réponse (ou deux, A et B). Ouvre les pages citées sur le site officiel et vérifie chaque fait : ne suppose jamais qu'une réponse est correcte. Travaille seul·e, sans consulter l'autre relecteur. Indique ton nom en haut, clique sur « Exporter » puis renvoie le fichier téléchargé.

## Message aux responsables pédagogiques (à copier)
> Bonjour, pour chacune des 16 pages du fichier joint, merci de confirmer, rejeter ou corriger le programme et la relation proposés, en t'appuyant sur les liens officiels indiqués. En cas de doute, écris-le en commentaire. Indique ton nom et ton rôle en haut, exporte et renvoie le fichier téléchargé.

## Conseils pratiques
- Ouvrir avec Chrome ou Edge ; la saisie est conservée dans le navigateur (même fichier, même ordinateur) : exporter régulièrement, il est possible d'exporter plusieurs fois (l'import refuse les lignes déjà importées, sans risque).
- Un même relecteur utilise toujours le même nom ; deux relecteurs = deux personnes. Un auteur ne relit jamais sa propre question.
- Après réception : `python import_reviews.py <type> <fichier>` (voir `WORKFLOW-VALIDATION.md`), puis `python check_annotations.py`.
