# Étape 0 : couverture réelle de la hiérarchie (2026-12-13)

Lecture seule. Base `smartcampus_demo` (PostgreSQL 16.16, Alembic 0017), celle sur laquelle toutes
les évaluations RAG ont été faites. Chaque requête s'exécute dans `BEGIN READ ONLY … ROLLBACK`.
Aucune donnée modifiée, aucune migration, aucun index recréé, aucun modèle chargé ni téléchargé.
Preuves brutes : `01-…` et `02-…` (SQL et sortie), `03-gpu.txt`, graphique `couverture-hierarchie.svg`.

## 1. Corpus mesuré

| | IIT | ISB | Total |
|---|---|---|---|
| Documents actifs et publiés (pages web) | 37 | 56 | 93 |
| Documents archivés | 15 | 2 | 17 |
| Fragments courants (`is_current`) | 207 | 288 | **495** |
| Fragments d'anciennes versions (hors recherche) | | | 515 |

La base de développement `smartcampus` est vide : toute la mesure porte sur la base de démo.

## 2. Couverture par niveau de la hiérarchie

| Niveau | Source | Couverture (495 fragments) | Verdict |
|---|---|---|---|
| Établissement | `institution_id` | **100 %** ; 0 page dont le domaine contredit l'établissement (iit.tn → IIT 37/37, isb.tn → ISB 56/56) | solide |
| Formation (colonne) | `program_id` | **0 %** : nul sur 93/93 documents et 495/495 fragments. Le catalogue a 4 formations, **0 document rattaché** | **inutilisable** |
| Niveau (prépa, licence, ingénieur, mastère) | déduit de l'URL et du titre | **61,2 %** des fragments (303), 52/93 pages ; les 41 pages restantes sont institutionnelles, événements ou contact | partiel, déduit par règle |
| Formation (nom) | titre de section nommant une formation | **39,2 %** (194). Pour les 52 pages de formation, le nom se déduit du titre ou du slug d'URL | à construire et à relire |
| Section | `section_title` renseigné | 100 % présent, mais **51 fragments (10,3 %) ont un en-tête parasite** (« BUSINESS », « OF BUSINESS »…) et 112 (22,6 %) sont tout en majuscules | bruité |
| Section sémantique (admission, frais, débouchés, programme, contact) | mots-clés du titre de section | **23,0 %** (114) ; 381 fragments sans type de section | faible |

Détail des niveaux déduits (documents) : IIT 10 ingénieur, 11 licence, 1 mastère, 1 prépa, 14 sans niveau ;
ISB 18 licence, 11 mastère, 27 sans niveau.

Seuil du plan (§3) : « moins de 70 % des fragments avec une branche exploitable ⇒ la hiérarchie est
limitée par les données ». **Atteint : 61,2 % pour le niveau, 39,2 % pour la formation.** Le plan
prévoit de poursuivre en le déclarant.

## 3. Ambiguïtés repérées (à mettre dans les questions)

| Cas | Constat |
|---|---|
| Même nom, deux niveaux | « Comptabilité » (licence et mastère) ; « Finance » (licence et mastère) |
| Deux pages pour une formation | ISB : `program-lba` et `programme-lba` ; `droit-des-affaires` et `droit-des-affaires-2`. IIT : deux pages pour génie civil, industriel, informatique, mécanique et procédés (`/filieres-ingenieur/…` et une variante `-2` ou à la racine), avec des titres différents : la requête de doublons (par titre) ne les détecte pas, je les ai relevés dans la liste des URL |
| Pages de liste | `licences-program`, `isb` (présentation) : niveau « licence » ou institutionnel selon la règle |
| Pages hors formation | 41 pages (14 IIT, 27 ISB) : contact, campus, événements, visites, `loi-de-finance`, trois pages `/test/` |
| Noms de formation partagés entre établissements | **aucun** dans le catalogue (4 formations). Une question « génie civil à l'ISB » tombe donc sur un établissement qui n'a pas cette formation : cas d'attribution erronée à tester |

## 4. Cohérence de l'indexation

| Contrôle | Résultat |
|---|---|
| Fragment dont l'établissement ou la formation diffère de son document | 0 / 0 |
| Fragment courant dont la version ≠ version du document, ou ≠ version publiée | 0 / 0 |
| Document actif publié sans fragment courant | 0 |
| Fragment courant sans embedding ou à contenu vide | 0 / 0 |
| Modèle d'embedding des synchronisations réussies | `bge-m3` seul (202) |
| `fragments_count` déclaré contre réel (110 documents comparés) | 0 écart |
| Index HNSW et full-text | déclarés sur fragments courants, non reconstruits |

L'indexation est cohérente : aucun défaut ne fausserait une comparaison entre bras.

## 5. Matériel réel (vérifié, rien démarré)

RTX 3050 6 144 Mio, capacité de calcul 8.6 (Ampere, bf16 natif), pilote 610.88, 5 246 Mio libres
(aucun modèle chargé), RAM libre environ 6,7 Go. Le pilote a changé depuis la phase 4C (561.09).
LoRA 16 bits annoncé à environ 10 Go de VRAM : **toujours impossible en local**. QLoRA 4 bits
déconseillé par Unsloth pour Qwen3.5. Ni entraînement, ni téléchargement, ni Kaggle.

## 6. Limites de cette mesure

- Niveau et section viennent de **mes expressions régulières**, non relues par un humain. Exemples
  douteux : `architecture-2` classé licence ; `licences-program` classé licence alors que c'est une
  page de liste. Les pourcentages sont des estimations, pas une vérité de terrain.
- 93 pages et 495 fragments : de petits écarts de MRR seront dans le bruit (±0,02 constaté).
- Le catalogue (4 formations) ne reflète pas les 52 pages de formation du corpus.

## 7. GO / NO-GO

| Décision | Verdict |
|---|---|
| Hiérarchie par la colonne `program_id` | **NO-GO** (0 %) |
| Hiérarchie **déduite** (établissement + niveau + formation par règles, table dans le banc, rien écrit en base) | **GO conditionnel** : à relire par un humain avant mesure (52 pages) |
| Comparaison de développement des 4 bras (B0, H, H+S, A) | **GO** |
| Verdict décisif et changement de production | **NO-GO tant que le jeu de questions vérifiées et inédit n'existe pas** |

Raisons du NO-GO décisif : tous les jeux de questions existants ont été vus ou consommés (`dev` 80, `unseen*`,
`manual*`, `locked` 70, `locked_v2` 60, `locked_v3` 102, `acceptance` 28, `questions` 157) ; aucun n'est une preuve indépendante. Sans
jeu inédit, la comparaison est une **mesure de développement**, étiquetée comme telle.

Attentes réalistes, à vérifier et non acquises : H seule sera fragile (38,8 % des fragments sans niveau ;
sections floues) ; H+S dépend de la qualité de la table dérivée ; A reste limité par Qwen3.5:4b et la
latence déjà de 5, 10 et 16 s à trois utilisateurs. B0 reste en production.

## 8. Décisions demandées avant l'étape 1

1. Qui écrit et vérifie le jeu inédit ? Proposition : je rédige 100 questions en couvrant l'exigence (ambiguës,
   source absente, mauvais établissement, FR/EN/AR/derja/arabizi, suivis) **marquées « écrites par
   l'assistant, non indépendantes »**, et vous ou un référent vérifiez faits et pages attendues. Un jeu
   écrit par des étudiants reste préférable pour la décision finale.
2. Relecture de la table dérivée (niveau, formation) pour 52 pages : vous ou un référent, ou je la
   produis et vous validez par échantillon.
3. Accord pour démarrer le conteneur du LLM (GPU) lors de l'étape 4 (bras A) et pour les mesures de
   latence. Rien n'est démarré aujourd'hui sauf Docker Desktop et le conteneur de base.
