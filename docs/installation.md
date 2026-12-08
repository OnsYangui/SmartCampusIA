# Installation et reproduction

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](artefacts-non-versionnes.md).

Poste de référence : Windows 11, Docker Desktop, 16 Go de RAM, NVIDIA RTX 3050 6 Go. Prérequis :
Python 3.12 et [uv](https://docs.astral.sh/uv/), Node.js 22 (20 suffit hors tests navigateur), Chrome.
**La procédure n'a pas été rejouée sur un poste neuf.**

## 1. Configuration

Copier les exemples puis remplacer chaque `change_me_*` (même mot de passe d'un rôle partout) :

```powershell
Copy-Item infra/.env.example infra/.env
Copy-Item apps/backend/.env.example apps/backend/.env
Copy-Item apps/backend/migrations/.env.example apps/backend/migrations/.env
Copy-Item apps/frontend/.env.example apps/frontend/.env.local
```

Dans les URL de base, écrire `127.0.0.1` (pas `localhost`). Pour les comptes de démonstration,
définir `DEMO_PASSWORD` dans `apps/backend/.env`.

## 2. Services (PostgreSQL + pgvector, Mailpit, Ollama)

```bash
docker compose -f infra/docker-compose.yml -f infra/docker-compose.gpu.yml up -d   # sans GPU : retirer le 2e -f
docker compose -f infra/docker-compose.yml exec llm ollama pull qwen3.5:4b        # une seule fois
docker compose -f infra/docker-compose.yml exec llm ollama pull bge-m3
```

Garde-fous mémoire : au moins 4 Go libres avant de charger le modèle, 1,5 Go une fois chargé. Sous
Windows, après le chargement : `wsl -d docker-desktop -u root -- sh -c "sync; echo 1 > /proc/sys/vm/drop_caches"`.

## 3. Application sur la base de développement

```bash
cd apps/backend && uv sync && uv run alembic upgrade head      # jusqu'à 0014
uv run python -m app.seed                                      # catalogue et comptes de démonstration
uv run fastapi dev                                             # http://127.0.0.1:8000
cd apps/frontend && npm install && npm run build && npm start  # http://127.0.0.1:3000
```

Cette base ne contient aucun document tant que rien n'est publié ou déposé.

## 4. Base d'aperçu (celle utilisée pour la recette)

Copie vide de la base de développement, chargée avec les 94 pages sans avertissement et leurs vecteurs
en cache. Elle suppose `apps/backend/bench/results/` (hors Git, présent sur le poste de référence).

```bash
# une fois, base de développement vide et API arrêtée
docker exec smartcampus-db-1 sh -c 'psql -U "$POSTGRES_USER" -d postgres -c "CREATE DATABASE smartcampus_demo TEMPLATE smartcampus OWNER smartcampus_owner"'
cd apps/backend
uv run python -m scripts.demo_app load
uv run python -m scripts.demo_app serve      # à la place de « fastapi dev »
```

Après une nouvelle migration, l'appliquer aussi à cette base (ou la supprimer et la recréer).
Comptes : `admin@example.com`, `resp.academique.iit@example.com`, `resp.entretien.iit@example.com`,
mot de passe `DEMO_PASSWORD`.

## 5. Publier les pages officielles (après relecture)

Voir `docs/recommandations-publication.md`. Depuis `apps/backend`, avec un compte réel
d'administrateur ou de responsable :

```bash
uv run python -m app.import_web_pages apply bench/results/corpus ../../docs/import-pages-revue.csv --user <e-mail>
```

Sans `--vectors`, le processus d'indexation de l'API calcule les vecteurs avec `bge-m3`.

## 6. Vérifications

```bash
cd apps/backend && uv run pytest && uv run ruff check . && uv run ruff format --check .
cd apps/frontend && npm run typecheck && npm run lint && npm test && npm run build
npm run test:e2e        # modèle factice ; ports 3000 et 8000 libres ; base *_test
npm run test:journeys   # application déjà lancée avec le vrai modèle et les comptes de démonstration
```

Évaluations (modèle réel, corpus chargé dans la base `*_test`) : `python -m scripts.rag_eval.attacks`,
`… .followups`, `… .validation_final` (rapport après relecture humaine).
