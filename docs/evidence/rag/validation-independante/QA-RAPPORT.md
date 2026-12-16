# QA avant distribution (données synthétiques, copies jetables ; aucun champ réel rempli)

| # | Contrôle | Résultat | Correction |
|---|---|---|---|
| 1 | Fiches HTML : sauvegarde, rechargement, export, import (Edge headless, texte arabe, guillemets, `;`, retours à la ligne) | OK pour pages, paires, étudiants ; export UTF-8 avec BOM, importé sans perte | aucune |
| 2 | Identité A/B | Aucune mention de système dans les fichiers distribués ; ordre A/B tiré au hasard (16 paires A=B0 sur 35). **Fuite résiduelle** : le nombre de pages citées diffère dans 7 paires, et H+S en cite moins dans 6 de ces 7 | Non corrigeable sans modifier les réponses (gelées). À savoir : ne pas dire aux relecteurs comment les systèmes citent ; interpréter avec prudence |
| 3 | Biais du jeu de 35 paires | **Oui** : 29 paires sur 35 sont des réponses différentes (population : 29 sur 90) | Échantillon représentatif séparé : 40 questions tirées au hasard (graine 43) ; benchmark gelé non modifié |
| 4 | Réponses identiques | Seules 6 relues dans le jeu initial | Les 24 réponses identiques de l'échantillon sont relues une à une, avec consigne de ne pas les présumer correctes |
| 5a | Écriture silencieuse | Défaut : un import à valeurs partiellement conflictuelles écrivait les champs non conflictuels | Import « tout ou rien » par ligne ; refus journalisé |
| 5b | Indépendance | Défauts : noms comparés sans normaliser (« RA » ≠ « ra »), auteur pouvant relire sa question, arbitre non contrôlé | Normalisation, auteur ≠ relecteur ≠ arbitre, relecteurs 1 et 2 distincts |
| 5c | `--force` | Ancienne valeur non journalisée pour les avis appariés | Ancienne valeur au journal |
| 5d | Fichier ré-enregistré par Excel (séparateur `,`) | Illisible | Séparateur détecté automatiquement |
| 5e | Originaux | `originaux/` + empreintes conservés ; les fichiers gelés ne sont jamais écrits | aucune |
| 6 | Instructions simples | Absentes | `DISTRIBUTION.md` (qui reçoit quoi, trois messages types) |

Limites restantes : le journal est « append-only » par construction du script, pas verrouillé par le système de fichiers ; deux noms différents pour une même personne ne sont pas détectables ; le formulaire de l'échantillon représentatif partage le code des autres formulaires, mais n'a pas été rejoué dans le navigateur.
