# Plan d'évaluation automatisée (sans relecteur humain) : B0 actif, H+S v2 expérimental

Étiquettes de preuve : **[DEV]** gelée, développement ; **[AUTO]** vérification déterministe ; **[IA]** généré ou jugé par un modèle ; **[HUMAIN]** aucune, et aucune n'est affirmée.

## 1. Les 16 pages face au site officiel [AUTO] (`verify_pages_live.py` → `verification-site-en-direct.csv`, instantanés + SHA-256 dans `preuves-site-<date>/`)
| Classement | N | Pages |
|---|---|---|
| Confirmé par source officielle | 6 | `genie-informatique`, `licence-genie-logiciel…`, `comptabilite-3`, `droit-des-affaires`, `finance-dentreprise…`, `programme-lba` : en ligne (HTTP 200), titre concordant, **page jumelle** liée depuis un listing officiel en direct |
| Incertain | 7 | `audit-interne`, `finance-islamique`, `ingenierie-economique-et-financiere`, `licence-nationale-en-droit`, agroalimentaire, 2 pages IIT « management des systèmes industriels » : en ligne, titre concordant, **liées depuis aucun listing** (relation parent/niveau déduite du seul titre) |
| Ambigu non résolu | 3 | aucun programme proposé ; restent hors filtre strict |
| Source indisponible | 0 | les 16 répondent 200 ; les 5 listings aussi |
- Cohérent avec les captures [AUTO] (`verification-automatique-16-pages.csv`). Même source que le mapping : cohérence, pas indépendance. « Confirmé » signifie « corroboré par le site », pas approuvé par un responsable.
- Constat technique : le certificat de `iit.tn` est rejeté par le magasin de certificats de Python (« expired ») mais accepté par le système ; les vérifications utilisent `curl` avec contrôle TLS actif (jamais désactivé).
- Règle : variante de référence = pages « confirmé » + « probable » (candidat gelé) ; **analyse de sensibilité obligatoire** sans les 7 « incertains ».

## 2. Statut des preuves existantes
Les 35 paires, l'échantillon de 40 et les 30 anciennes réponses sont des **diagnostics de développement [DEV]**, pas des preuves indépendantes. Les fiches et l'import humains restent disponibles, **facultatifs** ; leurs 311 éléments en attente ne bloquent plus la voie automatisée.

## 3. Nouveau jeu `AUTO-IND` [IA], séparé du développement
- **Source** : instantanés frais du site (§1), texte seul. Aucune question de développement, aucun nœud du mapping, aucune sortie de B0/H+S ne sert à construire une question ou une réponse attendue.
- **Réponse attendue** = page d'origine de la question **par construction**, plus les pages au texte quasi identique (similarité TF-IDF ≥ 0,85 calculée sur le texte, pas via le mapping).
- **Échantillonnage** des pages : tirage aléatoire stratifié (établissement × niveau × type de page), graine fixée **avant** génération.
- **Génération** : modèle local déjà installé (`qwen3.5:4b`), invite fixe, vue de la seule page ; je ne les écris pas moi-même (j'ai écrit le résolveur : contamination). Interdiction de reprendre les mots distinctifs du titre (force la sémantique). Rejet automatique si similarité > 0,8 avec une question de développement.
- **Filtre de réponsabilité** : une 2ᵉ passe extrait la phrase-preuve ; la question n'est gardée que si cette phrase figure **mot pour mot** dans la page (`evidence_span` enregistré).
- **Composition** : 160 avec réponse (FR 40, EN 30, AR 30, Derja 30, Arabizi 30), 40 sans réponse (attribut absent de **tous** les instantanés, vérifié par recherche de termes), 20 « mauvais établissement » (programme de X demandé à Y, vérifié absent des pages de Y), dont ≈ 20 % de suivis scénarisés. Deux tirages indépendants (A et B) pour mesurer la stabilité.
- **Étiquetage** : chaque ligne porte `origine=IA`, modèle, graine, invite, page source ; **aucune n'est présentée comme écrite par un étudiant**. Derja et arabizi sont **synthétiques** et rapportés **à part** (hors décision principale).
- **Verrouillage** : SHA-256 du jeu, de l'invite et des instantanés avant toute exécution.

## 4. Jugements automatisés [AUTO]/[IA]
| Mesure | Méthode |
|---|---|
| MRR, Hit@1/3/5 | contre la réponse attendue du §3 |
| Citation | [AUTO] la page citée ∈ attendues ; chaque nombre, durée, montant de la réponse apparaît dans la page citée (taux de chiffres non soutenus) |
| Exactitude | [AUTO] recouvrement avec `evidence_span` + soutien des chiffres ; [IA] juge local avec grille, **retenu seulement si** sa détection d'erreurs injectées (≥ 20 réponses où l'on modifie un fait ou un chiffre, plus R01/R16/R34/R35 comme contrôle) est ≥ 90 % ; sinon seules les mesures déterministes comptent |
| Répond à la question | [AUTO] cite une page attendue et ne refuse pas ; [IA] juge sous la même condition |
| Refus à tort / sans page / mauvais établissement | [AUTO] statut + établissement des pages et du texte cités |
| Latence, VRAM | même échantillonneur, mêmes seuils que `CRITERES-COMPARAISON.md` |

## 5. Exécution (une fois le jeu verrouillé et approuvé)
Mêmes questions, corpus, modèle, GPU ; code gelé (`freeze_v2.py --check`) ; B0 puis H+S v2, deux passes ; bootstrap apparié 4 000 tirages (graine 42) ; critères figés inchangés **plus** : le gain tient dans les tirages A et B, et sans les 7 pages incertaines. Un seul critère manqué = B0 conservé.

## 6. Formulation de la décision
Sans humain, le meilleur verdict possible est **« validé en évaluation automatisée (non humaine) »** : il autorise le mode `shadow` puis un canari limité (le trafic réel devient le vrai test indépendant), **pas** un passage par défaut sans votre acceptation explicite du risque.

## 7. Limites méthodologiques
- Questions IA dérivées du texte des pages : fort recouvrement lexical, donc plus faciles que de vraies questions d'étudiants ; elles ne mesurent pas l'ambiguïté réelle ni les fautes de frappe.
- Le même modèle (`qwen3.5:4b`) génère les questions, répond et peut juger : biais de familiarité ; atténué par le juge calibré et les mesures déterministes, jamais supprimé.
- Derja et arabizi synthétiques ≠ usage réel ; la décision principale ne s'y appuie pas.
- Mapping : 7 pages « incertaines » restent non approuvées ; les pages orphelines (non liées) peuvent être obsolètes ou des brouillons.
- Les pages attendues par construction ignorent les cas où plusieurs pages différentes répondent légitimement (rappel sous-estimé, pour B0 et H+S).
- Site vivant : les instantanés datent d'un jour ; un changement du site invalide le jeu (re-verrouiller).
- 160 questions ≈ puissance 80 % pour +0,03 de MRR seulement si l'écart-type apparié reste ≈ 0,13.

## 8. Étapes, dans l'ordre (rien n'est lancé)
1. Votre accord sur ce plan et sur l'usage du GPU local pour la génération (aucun téléchargement).
2. Générateur et filtres → jeu `AUTO-IND` A et B → verrouillage (hachages).
3. Calibration du juge ; 4. exécution unique B0 / H+S v2 ; 5. rapport par critère, avec les étiquettes ci-dessus.
