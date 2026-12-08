# Benchmark LLM (PR #9 puis protocole multilingue du 2026-12-06)

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](../../../docs/artefacts-non-versionnes.md).

| Fichier | Rôle |
| --- | --- |
| `llm_benchmark.py`, `questions.json`, `contexte_gi_2026.md`, `resultats-2026-12-05/`, `conclusion-benchmark-llm.md` | PR #9 : 9 modèles, 11 questions, extrait fixe, PC sans GPU, 1 passage. Conservés tels quels (preuve historique). |
| `llm_eval.py` | Harnais reproductible : phase `standalone` (question seule), phase `context` (même contexte pour tous, via le prompt et le format réels de l'application) |
| `standalone.json` | 36 questions (FR, EN, AR, derja, arabizi, code-switching × compréhension, consigne de format, piège d'abstention), `dev` 18 / `heldout` 18 |
| `models.json` | Candidats, source de téléchargement, licence |
| `report.py` | Tableaux Markdown (intervalles de Wilson 95 %) et graphiques depuis `raw.jsonl` |
| `results/<run>/` | Preuves (ignorées par Git) : `raw.jsonl` (un appel par ligne), `hardware.jsonl`, `config-*.json` (réglages, empreintes des jeux de données, commit), `report.md`, `*.png` |

## Protocole

1. **Serveur de mesure** : conteneur `smartcampus-bench-llm` (Ollama 0.40.17, GPU, port 11435), à part du `llm` de la pile (11434, sans GPU).
   `docker run -d --name smartcampus-bench-llm --gpus all -p 127.0.0.1:11435:11434 -v smartcampus_bench_ollama:/root/.ollama ollama/ollama:0.40.17`
2. **Réglages figés** : température 0, seed 42, `num_ctx` 4096, `think=false`, 400 (seul) ou 512 (contexte) tokens au plus. Modèles exécutés l'un après l'autre, déchargés entre eux, un appel de chauffe avant les mesures (TTFT à chaud ; le chargement à froid est dans `hardware.jsonl`).
3. **Phase `context`** : questions de `scripts/rag_eval/questions.json` (jeux `dev` 42 et `heldout` 96 ; les suivis sont exclus). Le contexte est identique pour tous les modèles : sections attendues (mêmes PDF et même découpage que l'application) plus 2 extraits distracteurs tirés avec une graine fixe ; 3 distracteurs pour les questions sans réponse (le modèle doit refuser).
4. **Fuite d'évaluation** : toute décision de méthode (prompt, contrôles, présélection des modèles) se prend sur `dev`. `heldout` n'est lancé qu'avec `--final`, une seule fois, sur les modèles retenus, avec `--reps 3`.
5. **Métriques** : correct (contrôles automatiques), cohérence de langue (écriture), hallucination (réponse sans abstention ou chiffre inventé ; contexte : réponse fondée sans réponse attendue, mot interdit), refus à tort, format JSON valide, TTFT, latence totale, tokens/s (compteurs d'Ollama), VRAM et RAM du conteneur (pics échantillonnés), part du modèle sur le GPU, chargement à froid.
6. **Limites connues** : questions écrites par l'assistant, non validées par des locuteurs (`human_review`) ; les contrôles par mots-clés sous-estiment ou surestiment (leçon du PR #9) : lire les réponses de `raw.jsonl` avant toute conclusion ; une seule machine (RTX 3050 6 Go, 16 Go de RAM).

## Lancer (depuis `apps/backend`)

```powershell
uv run python -m bench.llm_eval --phase standalone --split dev --reps 1 --run-dir bench/results/dev-1
uv run python -m bench.llm_eval --phase context --split dev --reps 1 --run-dir bench/results/dev-1
python -m bench.report bench/results/dev-1
```

## Périmètre (amendement du 2026-12-06)

Trois candidats seulement (`models.json`) : `qwen3.5:4b` (modèle actuel), `gemma3:4b`, `jais-3-3.7b` (`hf.co/IFM/Jais-3-3.7B-GGUF:Q4_K_M`, Apache-2.0, GGUF officiel). `qwen3:8b` n'est plus candidat : c'est le **juge sémantique**. Les critères de sélection sont figés dans `selection-criteria.md` (amendement 1 : seul le périmètre change ; empreintes dans `selection-criteria.sha256`). Les neuf modèles prévus au départ n'ont pas tous été mesurés : seuls `qwen3.5:4b` et `gemma3:4b` avaient fini `dev` au moment de la réduction ; `llama3.1:8b` n'a produit aucune ligne.

## Évaluation sémantique et humaine (`judge.py`)

- **Juge A** `qwen3:8b` (principal), **juge B** `gemma3:4b` (sensibilité). Fiabilité mesurée sur l'échantillon de test (`results/smoke-1/judge-reliability.md`, 104 réponses) : accord A/B 49/52 (candidat gemma) et 42/52 (candidat qwen, kappa 0,33). Désaccords surtout en arabizi (5/8 d'accord) : B accepte des réponses fausses, A les rejette. B n'est donc pas fiable pour l'arabizi.
- **Biais d'auto-évaluation** : chaque juge note sa propre famille 4 à 5 points plus haut que l'autre juge (n = 52, non significatif). Jais n'a aucun juge de sa famille. `qwen3.5:4b` et `qwen3:8b` sont de la même famille Qwen : le score de `qwen3.5:4b` donné par le juge A est potentiellement favorable, d'où la publication des mots-clés, du juge B et de la relecture humaine à côté.
- **Relecture humaine** : `python -m bench.judge export <run>` écrit `human_review.csv` (colonnes `human_*` vides). Aucune étiquette n'est produite par l'assistant ; `agree` calcule l'accord juge/mots-clés contre les étiquettes humaines quand elles existent.
- Le juge ne tourne jamais en même temps qu'un candidat : un seul modèle est chargé à la fois.

## Mémoire et reprise

- Avant et après chaque modèle, `ensure_memory` vérifie la RAM libre de l'hôte, vide le cache de page de la VM Docker si besoin, et s'arrête proprement sinon. Constat du 2026-12-06 : la VM WSL (`vmmemWSL`) retenait 6,3 Go, dont 5,8 Go de cache de lecture des modèles ; Claude Code avait arrêté un traitement faute de mémoire.
- Tous les traitements reprennent là où ils se sont arrêtés (`raw.jsonl`, `judge.jsonl`) sans refaire de lignes terminées.
- Non-déterminisme : `gemma3:4b` donne des textes différents entre deux passages sur 5 questions sur 26 en phase `context` (cache de préfixe) ; `qwen3.5:4b` est identique. D'où 3 répétitions et la mesure de stabilité du rapport.

## Résultats du 2026-12-06 (held-out, défi code-switching, routage)
Synthèse et recommandation : `conclusion-multilingue-2026-12-06.md` ; tableaux, graphiques, données brutes et feuilles de relecture vierges : `resultats-2026-12-06/` (copie de `results/`, qui reste ignoré par git).
- **Jais en mode brut** : le gabarit GGUF embarqué active le raisonnement par défaut ; le harnais appelle `/api/generate` avec un bloc de réflexion vide (`ifm_prompt`, `ifm_raw_body`), 37 tokens identiques au rendu Jinja. Le chemin `/api/chat` + JSON de l'application n'est pas testé pour Jais.
- **Défi code-switching** : `codeswitch.json` (24 questions : compréhension, consigne, piège d'abstention), split `challenge`, écrit avant toute mesure, jamais mêlé au held-out. Lancer : `--phase codeswitch --reps 3 --run-dir bench/results/codeswitch-1`.
- **Jugement allégé (amendement 2)** : une répétition par (modèle, question), `selected_rep` (SHA-256), pour les deux juges ; métriques automatiques sur toutes les répétitions.
- **Relecture humaine** : `human_review.csv` (168 et 72 lignes) exportés, colonnes `human_*` vides. Aucun résultat n'est définitif sans elle.
- **Routage** : aucun gain mesuré (-6 points contre Jais seul, IC -11 à -1).

## Audit et décisions (2026-12-06)
Audit lecture seule : `audit-scientifique-2026-12-06.md`. Relecture humaine prioritaire (vierge) : `resultats-2026-12-06/validation-humaine-prioritaire.csv`. Décision provisoire : `docs/adr/0001-llm-principal-provisoire-jais.md`. Plan RAG : `docs/rag-evaluation-plan.md`.
Reproduire : lancer `python -m bench.llm_eval --phase standalone|context|codeswitch --reps 3 --run-dir bench/results/<run>`, puis `python -m bench.judge judge <run> --judge qwen3:8b --out judge.jsonl --rep-policy hash` (idem `gemma3:4b` → `judge-b.jsonl`), `python -m bench.report <run>` et `python -m bench.final_report` (matplotlib requis : le venv du projet ne l'a pas, utiliser un Python qui l'a). Données brutes et configurations : `resultats-2026-12-06/donnees/`.
