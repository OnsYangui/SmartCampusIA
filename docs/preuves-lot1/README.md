# Lot 1 : preuves de validation d'intégration (2026-12-07)

Chrome sans interface → frontend de production (`next start`) → backend → PostgreSQL de test (105 documents, 484 fragments de l'index existant, sans nouvel embedding) → `qwen3.5:4b` + `bge-m3` sur RTX 3050 6 Go. Données de démonstration supprimées ensuite.

| Capture | Montre |
|---|---|
| `01-citations-fr.png` | Sources numérotées sous la réponse |
| `02-refus-ar.png` | Refus en arabe (refus probablement à tort : question sur les formations de l'IIT) |
| `03-reference-en-ligne.png` | « [1] » cliquable dans la réponse, relié à la source 1 |
| `04-pdf-cite-ouvert.png` | PDF cité ouvert à travers le proxy ; contient « 3 ans (180 crédits) » |
| `05-citations-ar.png` | Réponse et sources en arabe (droite à gauche) |
| `06-limite-de-debit.png` | Message affiché après dépassement (429) |
| `07-interface-arabe.png` | Chat traduit en arabe, sans barre horizontale |
| `08-refus-sans-source.png` | Instruction refusée, réponse marquée « Aucune source officielle » (lot 2) |

| Contrôle | Résultat |
|---|---|
| Clic sur « [1] » et sur la liste des sources | PDF ouvert dans le lecteur ; 0 erreur JavaScript |
| Quota de session via le proxy | 429 + `Retry-After` après 10 messages |
| Quota d'adresse via le proxy | 429 après 10 sessions ; contournable en falsifiant `X-Forwarded-For` ; **corrigé ensuite** par `server.mjs` (14 adresses falsifiées comptées comme une seule) |
| Contextes extrêmes (modèle réel) | Invite 1 871 à 2 907 jetons sur 3 584 ; règles système toujours présentes ; 2 à 5 extraits |
| Stabilité GPU | 60 questions + rafale de 5 : toutes en 200, aucun rechargement ; médiane 3,6 s, p95 4,6 s, rafale 18,8 s au pire ; RAM libre >= 1,9 Go ; VRAM <= 5 804 Mio |

Les 58 réponses « answered » de l'essai de stabilité n'ont pas été jugées : ce n'est pas une mesure de qualité.
