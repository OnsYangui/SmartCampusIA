# Benchmark d'ingestion et de recherche (SA-43 à SA-46)

Mesure la chaîne réelle : PDF → extraction pypdf → découpage → embeddings bge-m3 (Ollama) →
pgvector → recherche hybride. Rapporte, par langue (FR, EN, AR, Arabizi), le top-1, le hit@3, le
MRR et les latences médianes d'embedding et de recherche.

## Isolation

- Base de test uniquement (`<base de DATABASE_URL>_test`, la même que pytest) : le script refuse
  toute autre base.
- Tout se passe dans une transaction annulée à la fin, et le PDF est copié dans un dossier
  temporaire supprimé ensuite. Aucune donnée de développement n'est lue ni écrite.

## Prérequis

1. PostgreSQL démarré et base de test migrée :
   `docker compose -f infra/docker-compose.yml up -d`, puis `uv run pytest` (ou `scripts/verify.ps1`)
   une première fois.
2. Ollama joignable à `OLLAMA_BASE_URL` (par défaut `http://127.0.0.1:11434`), avec le modèle :
   `ollama pull bge-m3`.

## Lancer (depuis `apps/backend`)

```powershell
uv run python -m scripts.rag_eval.evaluate
```

Code de sortie : 0 si l'indexation a réussi, 1 si elle a échoué, 2 si la base n'est pas une base de
test ou si le modèle ne répond pas.

## Données

| Fichier | Rôle |
| --- | --- |
| `conditions.pdf` | Document de 3 pages (une par langue : français, anglais, arabe), 4 formations numérotées 1 à 4 |
| `conditions.html` | Source du PDF : conditions officielles enregistrées dans `app/seed.py` (sources iit.tn et isb.tn), traduites fidèlement en anglais et en arabe |
| `evaluate.py` | 16 questions : chaque formation demandée dans les 4 langues ; la réponse attendue est la section portant son numéro, quelle que soit sa langue |

Pour régénérer le PDF après une modification du HTML, imprimez `conditions.html` en PDF avec un
navigateur (Chrome ou Edge, sans en-têtes ni pieds de page).

## Résultats de référence (1er décembre 2026)

Ollama 0.40 sur Windows, GPU RTX 2050, PostgreSQL 16 + pgvector 0.8.

| Langue | Top-1 | Hit@3 | MRR |
| --- | --- | --- | --- |
| FR | 3/4 | 4/4 | 0,83 |
| EN | 2/4 | 4/4 | 0,75 |
| AR | 4/4 | 4/4 | 1,00 |
| Arabizi | 2/4 | 4/4 | 0,75 |
| Total | 11/16 | 16/16 | 0,83 |

Indexation des 14 fragments en moins d'une seconde (~45 ms par fragment) ; embedding d'une question
~30 ms ; recherche ~4 ms. Les latences dépendent du matériel. Les erreurs de rang 1 confondent
surtout le cycle préparatoire et le cycle ingénieur, dont le texte cite le diplôme du cycle
préparatoire. Ce jeu de 16 questions sert à détecter une régression, pas à mesurer la qualité de
façon statistique.
