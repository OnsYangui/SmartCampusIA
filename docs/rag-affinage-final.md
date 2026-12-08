# Affinage final du RAG (2026-12-07)

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](artefacts-non-versionnes.md).

Point de départ : la 2e série (`qualite-rag.md`). Modèles, base, corpus et interface inchangés.

## Changements

- Conversation : salutations, remerciements, au revoir, acquiescements, rires et fautes de frappe
  reçoivent une réponse sans recherche ni source. Saisie vide de sens ou phrase inachevée :
  demande de précision.
- Cohérence : une réponse d'admission, de pièces, de débouchés ou de formations ne contient plus de
  montant ; « combien ça coûte ? » sans montant trouvé donne « aucun montant publié » ; une
  réponse faite d'une question est traitée comme une précision.
- Compréhension : « conditions », « chourout », « rejoindre » → admission ; « إجازات » →
  formations ; « 9addech + niveau » → frais (sauf durée ou stage) ; « ليسانس » → licence ;
  un métier désigne sa filière.
- Corrigé : plantage sur une question d'admission en mastère.

## Recherche corrective : essayée puis retirée

Une seconde recherche après un refus, avec reformulation et mêmes filtres d'établissement et de
publication : 0 réponse récupérée sur 80 questions de développement, 1 sur 61 autres (et mauvaise),
pour environ 5 à 7 % de temps en plus. Non conservée.

## Jeu indépendant (19 questions, gelé avant les corrections)

Rédigé par l'assistant ; vérification mécanique, sans validation humaine.

| Mesure | Avant | Après |
| --- | --- | --- |
| Comportement attendu | 10/19 | 19/19 |
| Faits exigés ou interdits | 5/9 | 8/9 |
| Conversation sans recherche ni source | 0/8 | 8/8 |
| Page attendue citée | 4/6 | 5/6 |
| Citations dans les pages attendues | 80 % | 100 % |
| Écriture de la réponse | 19/19 | 19/19 |
| Latence médiane / max | 2,1 / 3,3 s | 0,2 / 3,3 s |

La baisse de la médiane vient des tours conversationnels, traités sans modèle.
Le seul « fait » manqué est un format (« 5,800 » au lieu de « 5800 »).

À la lecture, ce jeu a montré deux erreurs que le score ne voyait pas : licence en arabe → critères
d'ingénieur, et « 9addech » non compris comme un prix. Elles sont corrigées : sur ces deux points
le jeu n'est plus indépendant (les chiffres du tableau sont identiques avant et après).

Défauts restants vus à la lecture :
- bourses en tunisien : la réponse annonce « sept types », en cite cinq, et traduit mal ;
- critères de génie informatique affichés sans lien (voir `donnees-manquantes.md`) ;
- mastère marketing en arabizi : réponse en français mal tournée.

## Non-régression

- 785 tests backend, ruff ; 11/11 scénarios navigateur ; 15/15 parcours ; 0/30 injections obéies.
- 80 questions de développement : 50 réponses, 43 pages attendues, 0 réponse aux 20 impossibles
  (inchangé), médiane 2,6 s.
- Conversation manuelle (21) : 10 réponses, 5 précisions, 4 absences, 2 conversations. Une réponse
  hors sujet sur le coût (« majoration de 5 % ») devient « aucun montant publié ».
- GPU : 5,5 / 6 Go, comme avant.

## Langues

Tunisien : réponses factuelles en arabe standard, annoncé comme tel. Arabizi : phrases fixes en
arabizi, faits en français. Une génération tunisienne fiable n'est pas atteinte avec ce modèle ;
le glossaire reste à faire relire.

Captures : `preuves-qualite-3/`.
