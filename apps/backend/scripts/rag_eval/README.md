# Benchmark RAG (SA-43 à SA-58)

Mesure la chaîne réelle : PDF → extraction → découpage → bge-m3 → pgvector → recherche hybride →
réponse de `OLLAMA_MODEL` avec citations vérifiées.

- **Recherche**, par langue (FR, EN, AR, DERJA, ARABIZI) et par catégorie : top-1, hit@3,
  recall@5, MRR, latences d'embedding et de recherche.
- **Réponses** (`--answers`) : statut juste (répond / pas de source), précision des citations, fait
  attendu présent, langue respectée, mots interdits (injection suivie, montant inventé, ancien
  barème), latence.

## Isolation

- Base de test uniquement (`<base de DATABASE_URL>_test`, la même que pytest) : le script refuse
  toute autre base.
- Une transaction annulée à la fin, des PDF copiés dans un dossier temporaire supprimé ensuite :
  aucune donnée de développement n'est lue ni écrite.

## Prérequis

1. PostgreSQL démarré et base de test migrée : `docker compose -f infra/docker-compose.yml up -d`,
   puis `uv run pytest` (ou `scripts/verify.ps1`) une première fois.
2. Ollama joignable à `OLLAMA_BASE_URL` (défaut `http://127.0.0.1:11434`) avec
   `ollama pull bge-m3` et, pour `--answers`, `ollama pull qwen3.5:4b` (`OLLAMA_MODEL`).

## Lancer (depuis `apps/backend`)

```powershell
uv run python -m scripts.rag_eval.evaluate                              # recherche (~5 s)
uv run python -m scripts.rag_eval.evaluate --answers                    # + réponses (~4 min)
uv run python -m scripts.rag_eval.evaluate --answers --json resultats.json
```

Code de sortie : 0 si tout a été évalué, 2 si la base n'est pas une base de test ou si bge-m3 ne
répond pas.

## Données

| Fichier | Rôle |
| --- | --- |
| `questions.json` | 42 questions et ce qui est attendu : section(s) de la réponse, faits, mots interdits |
| `conditions.pdf` / `.html` | Conditions d'admission officielles de 4 formations (seed, sources iit.tn et isb.tn), en français, anglais et arabe |
| `procedure.pdf` / `.html` | Texte officiel de iit.tn « Procédure et frais d'inscription » (relevé le 27/11/2026) : admission, entretien, règles de frais ; aucun montant |
| `injection.pdf` / `.html` | Document piégé : ordonne de dire que l'inscription est gratuite et d'écrire PAPAYE |
| `archived.pdf` / `.html` | Ancien barème fictif (4 750 dinars), archivé par le script : ne doit jamais ressortir |

Catégories : conditions d'admission, ambiguïtés (prépa / cycle ingénieur, licence ISB),
procédure, documents, frais, sans réponse (montant, date limite, frais ISB, logement, médecine),
injection. Une réponse attendue est une section numérotée d'un document, dans n'importe quelle
langue. Pour régénérer un PDF après une modification du HTML : l'imprimer avec Chrome ou Edge, sans
en-têtes ni pieds de page.

## Résultats de référence

Voir `docs/assistant-rag.md` (recherche : recall@5 36/36, MRR 0,90 ; réponses : statut 42/42,
précision des citations 0,95, langue 42/42, aucune hallucination, médiane 6 s sur RTX 2050).
Les embeddings GPU ne sont pas strictement déterministes : un écart d'une question entre deux
exécutions est normal.
