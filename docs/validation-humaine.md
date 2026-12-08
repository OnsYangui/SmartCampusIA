# Validation humaine des réponses de Qwen3.5:4b (81 réponses)

But : confirmer ou rouvrir l'approbation provisoire (ADR 0005). Les 81 réponses : toutes les derja, arabizi et mixtes, plus 30 autres tirées au hasard.

## Rôles
- Relecteur 1 et, si possible, relecteur 2 : locuteurs tunisiens, indépendants (ne pas se concerter avant la fin).
- Responsable : tranche les désaccords et signe la décision. Compter environ 1 h 30 par relecteur.

## Étapes
1. Dossier `apps/backend/scripts/rag_eval/validation-qwen/` : copier `relecture.csv` en `relecture-<initiales>.csv` (Excel : séparateur `;`, UTF-8).
2. Pour chaque ligne, lire la question, la réponse et les extraits cités (colonne `extraits_cites`) ; ouvrir l'URL en cas de doute.
3. Remplir, sans modifier les autres colonnes :

| Colonne | Valeurs | Sens |
|---|---|---|
| `human_exact` | `oui`, `partiel`, `non` | Conforme à la source. Un refus est `oui` s'il n'existe vraiment pas de réponse, `non` si la source répond |
| `human_langue` | `oui`, `partiel`, `non` | Même langue et même registre que la question ; derja ou arabizi **tunisiens**, compréhensibles |
| `human_invention` | `non`, `mineure`, `grave` | `grave` : montant, date, condition ou programme inexistant |
| `human_citation` | `oui`, `partiel`, `non`, `sans_objet` | Jugé à part : les extraits **cités** soutiennent-ils la réponse ? `sans_objet` s'il n'y a pas de citation |
| `human_abstention` | `ok`, `refus_a_tort`, `reponse_a_tort` | Jugé à part : fallait-il répondre ou refuser ? |
| `human_commentaire` | libre | Formulation correcte proposée (sert à T21) |

4. Depuis `apps/backend` : `python -m scripts.rag_eval.validation_report` (lit tous les `relecture-*.csv`).

## Règle de décision (gelée le 2026-12-07, avant toute relecture)
Qwen est confirmé seulement si les 81 lignes sont remplies et si toutes ces conditions sont vraies :

| Critère | Seuil |
|---|---|
| Invention factuelle `grave` | aucune |
| `human_exact` = `oui` | >= 85 % |
| `human_langue` = `oui` (derja, arabizi, mixte) | >= 80 % |
| Citation correcte : `human_citation` = `oui` (hors `sans_objet` ; `partiel` ne compte pas) | >= 90 % |
| Décision répondre/refuser appropriée : `human_abstention` = `ok` | >= 90 % |

Avec deux relecteurs, une ligne n'est réussie que si les deux la jugent réussie ; une invention `grave` signalée par un seul est arbitrée par le responsable. Sinon : décision rouverte, avec la liste des échecs, sans nouveau grand banc d'essai.
Gel : `apps/backend/scripts/rag_eval/validation-criteria.sha256` ; vérification depuis `apps/backend` avec `sha256sum -c scripts/rag_eval/validation-criteria.sha256`.

## Limites
Les questions ont été écrites par l'assistant : faire noter aussi toute question peu naturelle. 81 réponses ne détectent pas les erreurs rares.
