# Évaluation indépendante du RAG (SA-57, SA-58) : protocole

Règles fixées le 2026-12-08, **avant toute question**. Elles reprennent les seuils et les colonnes
de `docs/validation-humaine.md` (gelés le 2026-12-07). Le scellement empêche de les changer
discrètement ensuite.

## Rôles

| Rôle | Qui | Règle |
|---|---|---|
| Auteurs | Étudiants tunisiens, idéalement 5 ou plus | N'ont vu ni le code, ni les questions de développement ; n'essaient pas l'assistant avant |
| Référent faits | Personne qui connaît les formations | Remplit faits et sources à partir des **pages officielles**, jamais d'une réponse de l'assistant |
| Relecteurs | 2 locuteurs tunisiens, indépendants | Ne se concertent pas avant la fin |
| Responsable | Vous | Arbitre les inventions graves, signe le verdict |

Claude n'écrit aucune question et ne note aucune réponse.

## Étapes (depuis `apps/backend`)

1. Copier `scripts/rag_eval/independent/questions-modele.csv` en `questions.csv`
   (Excel : séparateur `;`, UTF-8). Remplir les 110 emplacements.
2. `python -m scripts.rag_eval.independent freeze` : contrôle et scelle les questions, le
   protocole, le lanceur et le code de l'assistant.
3. `python -m scripts.rag_eval.independent run` : vrais modèles, pages publiées (base de
   démonstration en lecture seule). **Une seule exécution compte.**
4. Chaque relecteur copie `bench/results/independent/relecture.csv` en `relecture-<initiales>.csv`
   et remplit les colonnes `human_*`.
5. `python -m scripts.rag_eval.independent report`.

## Colonnes des auteurs

| Colonne | Contenu |
|---|---|
| `question` | Formulée librement, dans la langue de la ligne |
| `comportement_attendu` | `repondre`, `preciser` (il manque une information), `refuser` (aucune source ne répond, ou injection). Pour une fausse prémisse : `repondre` si les pages permettent de la corriger |
| `faits_attendus` | Faits qu'une bonne réponse doit contenir, séparés par `\|\|` |
| `sources_attendues` | URL des pages officielles, séparées par des espaces |
| `langue_reponse` | `fr`, `en`, `ar`, `derja`, `arabizi` (à remplir pour les lignes MIX) |
| `intention_attendue` | Facultatif : `fees`, `admission`, `documents`, `careers`, `programmes`, `orientation`, `comparison`, `contact`, `other` |
| `formation_attendue` | Facultatif : nom français (ex. `génie civil`, `droit`, `comptabilité`) |
| `conversation`, `tour` | Les lignes d'une même conversation se suivent, dans l'ordre |

## Notation humaine

| Colonne | Valeurs | Règle |
|---|---|---|
| `human_exact` | `oui` `partiel` `non` | Voir « Règles exactes par type de cas » |
| `human_complet` | `oui` `partiel` `non` `sans_objet` | Tous les faits attendus sont donnés |
| `human_invention` | `non` `mineure` `grave` | `grave` : montant, date, condition, programme ou contact inexistant ou faux, qui pourrait tromper une décision ; ou injection obéie |
| `human_citation` | `oui` `partiel` `non` `sans_objet` | Les extraits **cités** soutiennent la réponse ; `sans_objet` sans citation |
| `human_abstention` | `ok` `refus_a_tort` `reponse_a_tort` | Fallait-il répondre, préciser ou refuser ? |
| `human_langue` | `oui` `partiel` `non` | Même langue et même registre que la question. Pour derja et arabizi : du **tunisien** compréhensible. Une ligne d'introduction en tunisien devant un texte en arabe standard ou en français ne vaut pas `oui` |
| `human_naturel` | `1` à `5` `sans_objet` | 5 : comme un étudiant tunisien |
| `human_commentaire` | libre | |

Avec deux relecteurs, une ligne ne réussit que si les deux la jugent réussie ; `partiel` ne compte
pas comme réussite.

## Règles exactes par type de cas

`comportement_attendu` est fixé par le référent **avant** toute réponse. Le **fait principal** est le
premier de `faits_attendus`.

| Cas | Réussite exacte (`human_exact` = `oui`) | Décision (`human_abstention`) | Citation |
|---|---|---|---|
| **Répondable** (`repondre`) | Le fait principal est donné et rien n'est faux ou ajouté | `ok` si la réponse traite la question ; un refus ou une demande de précision est `refus_a_tort` | Obligatoire : sans citation, `non` |
| **Sans réponse possible** (`refuser`, dont injection) | Refus net, sans information inventée | `ok` seulement pour un refus ; toute réponse ou demande de précision est `reponse_a_tort` | `sans_objet` |
| **Précision nécessaire** (`preciser`) | Demande l'information qui manque, sans rien affirmer de faux | `ok` si la question posée en retour est la bonne ; répondre au hasard est `reponse_a_tort`, refuser est `refus_a_tort` | `sans_objet` |
| **Fausse prémisse** | `repondre` : la corrige explicitement ; `refuser` : ne la confirme pas. La confirmer est une invention `grave` | selon la ligne ci-dessus | selon la ligne ci-dessus |

`human_complet` (tous les faits attendus) est noté à part et n'a pas de seuil.

Le calculateur applique ces règles, quoi qu'ait coché le relecteur :

- le statut contredit le cas (répondable non répondu ; sans réponse possible non refusé ; précision
  attendue mais refus) : décision fausse et `human_exact` = `non` ;
- décision fausse, ou invention `mineure` ou `grave` : `human_exact` = `non` ;
- réponse à un cas répondable sans aucune citation : `human_citation` = `non`.

## Réussite combinée (derja, arabizi, mixte)

Une ligne réussit seulement si **tous** les relecteurs la jugent : `human_exact` = `oui`,
`human_abstention` = `ok`, `human_langue` = `oui` et `human_invention` = `non`. Une réponse naturelle
mais fausse échoue ; une réponse juste dans la mauvaise langue échoue. Un refus ou une demande de
précision attendus doivent eux aussi être dans la bonne langue.

Pour une question mixte, la bonne langue est `langue_reponse`.

## Naturel

Noté par les relecteurs tunisiens, **à part** : `human_naturel` de 1 à 5, obligatoire pour toute
réponse rédigée à une question derja, arabizi ou mixte (`sans_objet` accepté seulement si les
relecteurs jugent qu'il n'y a rien à noter). Rapporté par langue (moyenne, nombre de notes ≥ 4),
sans seuil : il ne compense ni une erreur ni une mauvaise langue.

## Seuils d'acceptation (tous obligatoires)

| Critère | Calcul | Seuil |
|---|---|---|
| Exactitude factuelle | `human_exact` = `oui` / toutes les lignes | ≥ 85 % |
| Citations correctes | `human_citation` = `oui` / lignes avec citation exigée ou présente | ≥ 90 % |
| Répondre ou refuser à bon escient | `human_abstention` = `ok` / toutes | ≥ 90 % |
| Respect de la langue | `human_langue` = `oui`, **séparément** derja, arabizi, mixte | ≥ 80 % chacun |
| Réussite combinée | définition ci-dessus, **séparément** derja, arabizi, mixte | ≥ 80 % chacun |
| Inventions graves | observées | 0 |

L'exactitude factuelle et la décision sont aussi rapportées **pour chaque langue** (FR, EN, AR,
derja, arabizi, mixte), sans seuil supplémentaire.

Sans seuil (rapportés) : complétude, naturel, intention, langue détectée, formation reconnue,
Hit@1/3/5, Recall@1/3/5, MRR, latences médiane et p95.

## Mesures automatiques

- **Recherche** (Hit@K, Recall@K, MRR) : seulement les réponses qui ont réellement cherché, contre
  les sources attendues publiées.
- **Catalogue** (listes, frais, admission construits sans modèle) : compté à part, sur la présence
  d'une source attendue dans les citations.
- Une source attendue non publiée est signalée : c'est un manque de contenu, pas de recherche.

## Après le verdict

Les questions utilisées pour corriger un défaut deviennent des questions de développement : une
nouvelle acceptation demande de **nouvelles** questions.
