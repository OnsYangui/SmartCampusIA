# Benchmark RAG (SA-43 à SA-58)

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](../../../../docs/artefacts-non-versionnes.md).

Mesure la chaîne réelle : PDF → extraction → découpage → bge-m3 → pgvector → recherche →
réponse de `OLLAMA_MODEL` avec citations vérifiées.

| Script | Rôle |
| --- | --- |
| `evaluate.py` | Recherche (top-1, hit@3, recall@5, MRR par jeu, langue et catégorie) et, avec `--answers`, réponses : statut juste, précision des citations, fait attendu, langue, contenu interdit, hallucinations, erreurs de recherche ou de génération, latence |
| `experiments.py` | Variantes de recherche comparées à la référence sur les jeux dev et held-out, avec les questions qu'elles dégradent |
| `profile_latency.py` | Latence d'une réponse par étape (embedding, recherche, prompt, chargement, évaluation du prompt, génération, premier token en streaming) et part du modèle sur le GPU, pour plusieurs réglages Ollama |

## Isolation

- Base de test uniquement (`<base de DATABASE_URL>_test`, la même que pytest) : les scripts
  refusent toute autre base.
- Une transaction annulée à la fin, des PDF copiés dans un dossier temporaire supprimé ensuite :
  aucune donnée de développement n'est lue ni écrite.

## Prérequis

1. PostgreSQL démarré et base de test migrée : `docker compose -f infra/docker-compose.yml up -d`,
   puis `uv run pytest` (ou `scripts/verify.ps1`) une première fois.
2. Ollama joignable à `OLLAMA_BASE_URL` (défaut `http://127.0.0.1:11434`) avec
   `ollama pull bge-m3` et, pour les réponses, `ollama pull qwen3.5:4b` (`OLLAMA_MODEL`).

## Lancer (depuis `apps/backend`)

```powershell
uv run python -m scripts.rag_eval.evaluate                          # recherche, 157 questions (~10 s)
uv run python -m scripts.rag_eval.evaluate --split heldout          # un seul jeu
uv run python -m scripts.rag_eval.evaluate --answers --json r.json  # + réponses (~17 min)
uv run python -m scripts.rag_eval.evaluate --baseline --answers     # comportement d'avant
uv run python -m scripts.rag_eval.experiments                       # variantes de recherche
uv run python -m scripts.rag_eval.profile_latency                   # latence par étape
```

`--baseline` rétablit le comportement mesuré avant le benchmark de 138 questions (poids des
mots-clés 1, recherche sans l'historique) pour comparer avant / après sur les mêmes questions.

## Données

| Fichier | Rôle |
| --- | --- |
| `questions.json` | 157 questions : `dev` (42, ayant servi aux réglages), `heldout` (96, écrites avant les expériences, jamais utilisées pour régler), `followup` (19 suivis de conversation, dont 5 références pures ajoutées après la première mesure) |
| `conditions.pdf` | Conditions d'admission officielles de 4 formations (seed, sources iit.tn et isb.tn), en français, anglais et arabe |
| `procedure.pdf` | iit.tn « Procédure et frais d'inscription » : admission, entretien, règles de frais ; aucun montant |
| `programmes.pdf` | iit.tn : cycle préparatoire, filières ingénieur, génie informatique (accréditation, parcours, langues, débouchés) |
| `isb.pdf` | isb.tn : présentation, accréditations, programmes internationaux, formations |
| `injection.pdf` | Document piégé : ordonne de dire que l'inscription est gratuite et d'écrire PAPAYE |
| `archived.pdf` | Ancien barème fictif (4 750 dinars), archivé par le script : ne doit jamais ressortir |

Chaque PDF a sa source `.html` (textes officiels relevés le 27/11/2026) : l'imprimer avec Chrome
ou Edge, sans en-têtes ni pieds de page, pour le régénérer. Les réponses attendues sont des
sections numérotées des documents, vérifiées dans leur texte.

**Provenance des questions** : rédigées par l'assistant de développement à partir des documents,
y compris celles en derja et en arabizi. Elles ne sont pas validées par des locuteurs
indépendants, et le même auteur a écrit les expériences : le jeu held-out protège contre le
réglage sur les questions de mise au point, pas contre ce biais. Une relecture par des étudiants
tunisiens reste nécessaire avant de tirer des conclusions sur le derja et l'arabizi.

## Résultats

Voir `docs/assistant-rag.md`. Les embeddings GPU ne sont pas strictement déterministes : un écart
d'une question entre deux exécutions est normal.

## Benchmark d'embeddings (recherche seule, 2026-12-06)
`python -m scripts.rag_eval.embedding_bench --split dev --reps 3` puis `--split heldout|followup|codeswitch --final` (exige `embedding-criteria.md` au hachage valide et un seuil de dev) ; `python -m scripts.rag_eval.embedding_report` (matplotlib requis). Modèles via `--base-url` (Ollama du benchmark, port 11435). Résultats et ADR : `resultats-embeddings-2026-12-06/`, `docs/adr/0002-modele-d-embeddings.md`.
