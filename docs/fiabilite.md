# Corrections de fiabilité (2026-12-07)

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](artefacts-non-versionnes.md).

## 1. Recherche réellement active

Dense `bge-m3` seule. Le code de fusion avec les mots-clés existe mais `KEYWORD_WEIGHT = 0.0` :
un résultat trouvé uniquement par mots-clés est écarté. Aucun reclassement. C'est la configuration
retenue par le benchmark (le reclassement par titre : +0,130 en développement, -0,032 sur le jeu
verrouillé, ADR 0003). Inchangée ; un test la fige. L'évaluation précédente, qui parlait de
fusion hybride, était fausse.

## 2. Affichage progressif

Plus aucun texte du modèle n'est envoyé avant la fin de tous les contrôles. Les indicateurs
(recherche, file d'attente, rédaction) et le bouton d'arrêt restent ; l'arrêt interrompt le modèle.
Contrepartie : la réponse apparaît d'un bloc, après la génération complète. L'ADR 0006 est
amendé sur ce point. Le code d'affichage progressif côté web reste, inutilisé.

## 3. Ancrage

En plus des montants, liens et termes : nombre + unité (ans, mois, semestres, crédits, %, types,
formations…), mots-nombres français, anglais et arabes, mois, et « gratuit », « garanti »,
« accrédité ». La question n'est pas une source. Un montant sans devise est reconnu dans une phrase
qui parle d'argent.

Relecture sans modèle de 79 réponses enregistrées : 5 désormais refusées, toutes à la lecture
erronées ou incohérentes (dont les « sept types » de bourses). Un faux refus (« جوان » lu dans
« الجوانب ») a été corrigé avant cette mesure. Une réponse juste qui déduit un nombre non écrit
(compter une liste, convertir des semestres en années) sera refusée.

## 4. Frais

Lus dans `program_fees` : publiés, non démo, source et date de vérification, en cours de validité,
dernière année universitaire. Sinon le comportement antérieur (pages publiées) s'applique.
La base de démonstration ne contient que des montants fictifs en brouillon : aucun n'est montré,
et la voie « frais » n'a donc été vérifiée que par les tests.

## 5. Sources des réponses tirées du catalogue

Chaque ligne est numérotée. Un lien n'apparaît que si l'adresse est publique et appartient au site
de l'établissement ; sinon la source est nommée sans adresse. La source des critères de génie
informatique est un PDF public d'iit.tn (et non un document interne, comme écrit auparavant).
Ces sources de catalogue ne sont pas enregistrées dans `message_citations` (pas de fragment).

## 6. Mastères

Type « mastère » ajouté (migration 0015, appliquée à la base de démonstration seulement ; lancer
`alembic upgrade head` sur la base de développement). Filières « audit » et « industrie 4.0 »
reconnues. Aucune donnée académique ajoutée.

## 7. Textes et glossaire

`apps/backend/app/content/templates.json` et `glossary.json`. Chaque entrée porte `validated` :
la liste des langues relues, vide aujourd'hui (tout est en attente). Un relecteur modifie le
fichier puis ajoute la langue ; une graphie du glossaire est reconnue sans toucher au code.
Redémarrer l'API après modification.

## Vérifications

803 tests backend, ruff ; typecheck, lint, 9 tests et build web ; 11/11 scénarios navigateur ;
15/15 parcours ; 0/30 injections obéies ; conversation manuelle (21) : mêmes statuts qu'avant.
Aucun benchmark relancé. Captures : `preuves-fiabilite/`.

## Limites

- Le sens n'est toujours pas vérifié : une affirmation sans nombre ni terme surveillé peut être
  fausse.
- Les bourses en tunisien donnent maintenant « aucune information » au lieu d'une réponse inventée.
- Contacts et pièces à fournir : toujours sans table.
- Qualité du tunisien et de l'arabizi : inchangée.
