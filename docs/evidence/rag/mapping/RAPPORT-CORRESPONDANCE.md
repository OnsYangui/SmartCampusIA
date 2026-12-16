# Pourquoi `program_id` est nul, et correspondance proposée (2026-12-13)

Lecture seule. Aucune écriture en base, aucune migration, aucune expérience RAG, aucune opération Git.
Base : `smartcampus_demo` (Alembic 0017). Données : 93 pages actives, 495 fragments courants.
Reproduction : `python docs/evidence/rag/mapping/build_mapping.py` (lit la base dans `BEGIN READ ONLY`,
écrit seulement les fichiers de ce dossier). Sorties : `mapping-pages.csv` (93 lignes),
`mapping-nodes.csv` (36 nœuds), `summary.json`. Mes affirmations sont marquées **[V]** vérifié dans un
fichier ou une requête, **[I]** inférence à confirmer.

## 1. Flux de données tracé

| Étape | Ce qui se passe | Ce qui est conservé | Preuve |
|---|---|---|---|
| 1. Collecte | `scripts/rag_eval/collect_corpus.py` : pages iit.tn / isb.tn, 142 pages HTML. Le Crawl4AI du dépôt (`scripts/crawl`) ne sert qu'aux contenus statiques de l'accueil, pas à ce corpus | HTML brut (`corpus_v2/raw/`), PDF par page, **manifeste `documents.json` : institution, titre, URL, hachage, mots. Aucune formation, aucun niveau** | [V] `documents.json` : 9 clés par page |
| 2. Nettoyage | `build_corpus.py` : retire en-têtes, modèles, bruit | PDF de la page | progress 2026-12-08 |
| 3. Import | `services/web_pages.py` → `Document(institution_id, title, source_type, source_uri, content_hash, uploaded_by)` | **`program_id` n'est jamais renseigné** | [V] `web_pages.py:130-137` |
| 4. Indexation | `services/indexing.py:189` copie `document.program_id` dans chaque fragment | donc `NULL` partout | [V] 0/495 |
| 5. Recherche | `retrieval.py:55,77` : `program_id = :program OR program_id IS NULL` | `NULL` = « valable pour tout l'établissement » | [V] |
| 6. Chat | `chat.py`, `answering.py` : aucun appel avec `program_id` | le filtre existe mais **personne ne l'utilise** | [V] `grep` : 0 occurrence |
| 7. Interface | `documents/page.tsx` : champ de rattachement manuel (dépôt de document) | utilisé pour les PDF, pas pour l'import de pages | [V] |
| 8. Catalogue | `app/seed.py` : **4 formations de démonstration**, chacune avec une `admission_source_url` officielle | 8 spécialités, 18 matières, 4 frais, 2 campagnes | [V] requêtes |

## 2. Cause racine

Elle est triple, et **ce n'est pas une donnée absente** :

1. **Ingestion (cause directe).** L'import des pages web ne cherche aucun rattachement : le manifeste du
   collecteur n'a pas de champ formation, et `web_pages.py` ne le demande pas. Le rattachement n'existe que
   pour un dépôt manuel de PDF.
2. **Catalogue incomplet par construction.** 4 formations de démonstration pour **22 formations de niveau
   diplôme et 10 spécialités** sur les menus officiels. Une clé étrangère ne peut pointer vers une ligne qui
   n'existe pas : pour 19 formations sur 22, aucune valeur de `program_id` n'est possible sans créer des
   lignes de catalogue (durée, conditions d'admission : données qu'on n'a pas à inventer).
3. **Sémantique volontaire de `NULL`.** Pour les pages institutionnelles (41 pages, 192 fragments),
   `NULL` est correct et prévu par le filtre. Forcer une valeur serait faux.

Conséquence : même un rattachement parfait ne couvrirait que **14 pages (72 fragments, 14,5 %)** avec le
catalogue actuel. `program_id` ne peut donc pas porter la hiérarchie : il faut une couche de métadonnées
distincte.

## 3. Comparaison avec le catalogue et le site officiel

| Catalogue | Pages officielles rattachables | Preuve |
|---|---|---|
| `IIT-PREPA` Cycle préparatoire intégré | `filieres-ingenieur/cycle-preparatoire/` (1 page, 7 fragments) | [V] `admission_source_url` |
| `IIT-ING-GL` Ingénieur en génie informatique | `filieres-ingenieur/genie-informatique-2/` (menu) ; doublon probable `genie-informatique/` | [V] nom et domaine ; menu IIT |
| `IIT-LIC-INFO` Licence en informatique | 4 pages de **spécialités** (Réseaux et cybersécurité, Systèmes embarqués et IoT, Big Data, Génie logiciel et systèmes intelligents) | [V] menu IIT : ce sont des enfants du groupe « Licence en informatique » |
| `ISB-LIC-GEST` Licence nationale en gestion | `lng/` et 6 pages de spécialités : Management, Comptabilité, Finance, Logistique et production, Marketing, Ressources humaines | [V] listing `licences-program/` ; 5 spécialités du catalogue (COMPTA, FIN, MKT, MGT, GRH) portent ces noms ; [I] le regroupement sous LNG n'est pas balisé dans le HTML du listing |

Écarts à connaître :

- **Niveau de granularité.** `IIT-LIC-INFO` est un diplôme (groupe du menu), mais son `admission_source_url`
  pointe vers la page d'une **spécialité** (génie logiciel). Les conditions d'admission du catalogue valent-elles
  pour le diplôme ou pour cette spécialité ? **Ambigu : ne pas étendre à ses 3 autres spécialités.**
- **Spécialités du catalogue sans page propre.** `IIT-ING-GL` : GLID, ARSI, SDIA ; le menu IIT n'a qu'une page
  « Génie informatique ». [I] Elles seraient décrites dans la page ; non vérifié.
- **Absent du catalogue** : Logistique et production (ISB), tous les masters, 4 filières ingénieur sur 5,
  Architecture, les deux licences technologiques IIT, 5 licences ISB sur 6 et leurs 6 masters.
- **Absent du corpus** : mastère « Business Law » en anglais (menu ISB, `master-in-business-law-english/`) ;
  le listing ISB annonce « Transport et Logistique (FR) » mais son URL parle d'ingénierie économique et
  financière (`licence-nationale-en-ingenierie-economique-et-financiere/`) : **libellé et URL se contredisent**.
- **Cycle préparatoire.** Le menu IIT pointe vers `/prepa/` (absent du corpus actif), le catalogue vers
  `cycle-preparatoire/` (présent, plus ancien d'après `PROGRESS.md`). Deux pages concurrentes, dont une plus
  récente non publiée : à arbitrer par le responsable avant tout rattachement.

## 4. Résultat de la correspondance (93 pages, 495 fragments)

| Statut | IIT | ISB | Pages | Fragments | Définition |
|---|---|---|---|---|---|
| **Apparié** | 14 | 18 | **32** | 201 | L'URL est exactement celle d'un nœud du menu ou du listing officiel |
| **Doublon probable** | 5 | 5 | **10** | 62 | Autre URL, même titre ou titre proche d'un nœud apparié ; non fusionné, à confirmer |
| **Ambigu** | 4 | 6 | **10** | 40 | Page de formation absente du menu et du listing, équivalent non certain |
| **Institution** | 14 | 27 | **41** | 192 | Contact, présentation, admission générale, international, vie étudiante, actualités, recherche |
| Total | 37 | 56 | 93 | 495 | |

Les 41 pages « institution » ne sont pas des pages manquantes : elles n'ont pas de formation à porter.
Le motif de chaque ligne est dans `mapping-pages.csv` (colonnes `preuve` et `motif`, avec l'URL).

### Doublons probables (10) : confiance
- Haute (2) : `programme-lba/` contre `program-lba/` ; `droit-des-affaires/` contre `droit-des-affaires-2/` (même titre).
- Moyenne (7) : cinq filières ingénieur IIT (`filieres-ingenieur/genie-*` contre `genie-*-2` du menu, même nom),
  `finance-dentreprise-et-ingenierie-financiere/`, `digital-marketing/`.
- Faible (1) : `comptabilite-3/` (« Mastère Comptabilité ») contre `program-mpc/` (« Mastère professionnel en
  Comptabilité »).
Aucun n'a été comparé par le contenu : un doublon peut être une ancienne version avec des chiffres différents.

### Ambigus (10), sans cible présumée
IIT : `licences/genie-logiciel-et-systeme-dinformation/` et `licence-genie-logiciel-et-systheme-dinformation/`
(« Système d'Information » contre « Systèmes Intelligents » du menu : noms différents, **pas fusionnés**),
`licences/management-des-systemes-industriels/` et `licences/licence-en-management-des-systemes-industriels/`.
ISB : `audit-interne/`, `finance-islamique/`, `ingenierie-economique-et-financiere/`,
`licence-nationale-en-droit/`, `management-et-marketing-des-produits-agroalimentaires/`,
`marketing-distribution-et-relation-client/`. Ce sont des pages de formation que le menu actuel ne montre pas :
héritage, formations arrêtées ou menu incomplet. **Seul l'établissement peut trancher.**

### Ce que j'ai corrigé pendant l'analyse
Mes expressions régulières de l'étape 0 classaient 52 pages « avec niveau ». La structure officielle donne
32 pages certaines, 10 doublons probables et 10 ambiguës (52 en tout, mais sans supposer l'équivalence).
Deux pages de formation ISB que ma première règle rangeait « institution » sont maintenant « ambigu ».

## 5. Enrichissement proposé

Principe : **ne pas écrire `program_id` sauf là où le catalogue a la ligne**, et porter la hiérarchie dans une
métadonnée séparée, alimentée par une table versionnée issue des menus officiels.

| Champ | Valeurs | Source | Utilisé pour |
|---|---|---|---|
| `scope_kind` | `institution`, `programme`, `specialite` | table de nœuds | séparer pages générales et pages de formation |
| `level` | `prepa`, `licence`, `ingenieur`, `mastere`, `inconnu` | menu (parent) | filtrer par niveau |
| `scope_key` | ex. `ISB/lic/lng/finance` | nœud canonique | branche exacte, spécialité comprise |
| `canonical_of` | `scope_key` du nœud, pour un doublon | mapping | éviter de compter deux fois une même page |
| `confidence` | `apparie`, `doublon_probable`, `ambigu` | mapping | n'utiliser que `apparie` au début |
| `program_id` | uniquement les 4 formations du catalogue | `code_catalogue` | existant, inchangé |

Règles : une page `ambigu` garde `scope_key` vide (elle reste cherchée comme aujourd'hui) ; une page
`institution` ne reçoit ni niveau ni formation ; aucun nœud n'est créé à partir d'un titre seul ; chaque
ligne garde son URL source ; la table est relue par un humain avant usage.

## 6. Plus petite correction avant le banc H et H+S

**Aucune modification de la base de production n'est nécessaire pour mesurer.** Le banc charge
`mapping-pages.csv` (après relecture) et applique `scope_key` et `level` en mémoire, par `document_id` ou
URL, sur le même corpus pour tous les bras. Cela garde la comparaison équitable, ne touche pas `retrieval.py`
et reste réversible.

Ordre :

1. **Relecture humaine** de `mapping-pages.csv` : 10 doublons, 10 ambigus, regroupement ISB sous LNG,
   arbitrage prépa. Sans cela, H+S serait réglé sur mes hypothèses.
2. **Vérification par le contenu** des 10 doublons (read-only, comparer les textes) pour monter ou baisser la
   confiance.
3. Banc : arme H+S limitée aux pages `apparie` (32) et aux pages `institution` (41), les `doublon_probable`
   rattachés au nœud canonique seulement si la relecture le confirme, les `ambigu` laissés sans branche.
4. **Seulement si H+S gagne** : migration (champs ci-dessus, remplissage depuis la table relue, `program_id`
   pour les 14 pages du catalogue), puis `web_pages.py` lit la table à l'import et le chat transmet la
   formation reconnue au filtre qui existe déjà. Accord requis.

## 7. Limites

- La table de nœuds est écrite à la main à partir de deux menus enregistrés le 2026-12-06 : un site qui a
  changé depuis n'est pas reflété.
- Le regroupement de six pages sous « Licence nationale en gestion » s'appuie sur le catalogue et l'ordre du
  listing, pas sur un balisage.
- Les doublons ne sont pas comparés par contenu ; les ambigus ne sont pas tranchés.
- Les spécialités GLID, ARSI et SDIA du catalogue ne sont pas reliées à une page.
- Un seul instantané (93 pages) : rien n'établit que la même structure s'applique à un site plus grand.
