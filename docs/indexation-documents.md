# Indexation des documents officiels (SA-43 à SA-46)

Suite de SA-41/SA-42 : un PDF déposé (`POST /documents`) ou remplacé (`POST /documents/{id}/versions`)
crée une synchronisation `pending`. Le planificateur la traite hors de la requête HTTP, selon le
cycle de SA-14 §3.

## Chaîne

| Étape | Module | Ce qu'elle garantit |
| --- | --- | --- |
| Réservation | `services/indexing.py` `claim_next` | `FOR UPDATE SKIP LOCKED` : un seul worker par synchronisation, plusieurs workers possibles |
| SA-44 Extraction | `services/text_extraction.py` | Texte page par page (pypdf), numéro de page conservé, NFKC (formes arabes, ligatures), caractères de contrôle et marques bidi retirés. PDF vide, endommagé, protégé, trop long (`DOCUMENT_MAX_PAGES`) ou sans texte : échec avec un message clair. Pas d'OCR (non demandé par les spécifications) |
| SA-45 Découpage | `services/chunking.py` | Paragraphes gardés entiers, titres (« 2.1 », « Article 4 », « IV. », majuscules) = sections, jamais deux pages dans un fragment, découpe par phrases puis par mots, chevauchement (`CHUNK_MAX_CHARS`, `CHUNK_OVERLAP_CHARS`), ordre déterministe |
| SA-45 Embeddings | `services/embeddings.py` | bge-m3 via Ollama `/api/embed`, lots de `EMBEDDING_BATCH_SIZE`, 3 tentatives, dimension 1024 et valeurs finies vérifiées. Le texte envoyé au modèle est « titre de section + contenu ». Les fragments inchangés d'une nouvelle version réutilisent leur vecteur si le modèle est le même |
| SA-46 Publication | `services/indexing.py` `_publish` | Une transaction qui verrouille le document : anciens fragments `is_current = false`, nouveaux `true`, `documents.version`, synchronisation `succeeded`. La recherche ne voit jamais une version à moitié indexée |
| SA-46 Recherche | `services/retrieval.py` | Hybride : cosinus (HNSW partiel `is_current`, `hnsw.iterative_scan`) + mots-clés `simple` (GIN), fusion RRF ; fragments courants de documents actifs uniquement ; filtre établissement, et formation + documents de tout l'établissement |

## États et reprise

| Situation | Résultat |
| --- | --- |
| Fichier inutilisable, réponse du modèle invalide | `failed` + message ; la version précédente reste celle de la recherche |
| Ollama injoignable ou modèle absent | retour à `pending` avec la raison ; repris au passage suivant |
| Worker arrêté au milieu | `running` depuis plus de `INDEXING_STALE_MINUTES` → `pending` |
| Run lent repris par un autre worker (SA-50) | le premier ne possède plus la réservation (`started_at`) : il n'écrit rien, ni fragments ni statut |
| Document archivé | synchronisation en attente annulée ; une indexation en cours n'est pas publiée |
| Nouvelle version pendant une réservation (SA-50) | 409, nouveau fichier supprimé, rien ne change |
| `EMBEDDING_MODEL` changé (SA-48) | détecté au passage suivant : `model_change` pour chaque document actif, une seule fois |
| Document actif jamais mis en file (SA-48) | synchronisation `upload` créée au passage suivant |
| Fragments courants périmés (SA-50) | retirés de la recherche à chaque passage ; l'index unique `(document_id, position) WHERE is_current` interdit deux versions visibles |

## Exploitation

```powershell
docker compose -f infra/docker-compose.yml exec llm ollama pull bge-m3
cd apps/backend
uv run python -m app.indexing_worker                 # un passage sur la file
uv run python -m app.indexing_worker --retry-failed  # relance les documents en échec
uv run python -m app.indexing_worker --reindex       # tout réindexer (changement de modèle)
```

Dans l'API, un passage a lieu toutes les `INDEXING_INTERVAL_SECONDS` (60 par défaut, 0 pour le
désactiver) sur un thread en arrière-plan. Un dépôt ou une nouvelle version avance le passage
suivant à tout de suite (SA-49) : le document est indexé en quelques secondes, sans que la requête
attende. Les tests `tests/test_bge_m3_live.py` vérifient le vrai bge-m3 quand Ollama l'a.

## Sécurité

- Les fichiers restent dans `DOCUMENTS_DIR`, jamais servis directement ; la gestion reste limitée
  par établissement (SA-5).
- Le texte récupéré est une donnée non fiable : `render_context` l'encadre dans des balises
  `<extrait>` échappées, numérotées avec document, version et page, et rappelle au modèle de ne
  suivre aucune instruction qu'il contient. Sans extrait, il le dit au lieu d'inventer.

## Validation réelle (1er décembre 2026)

bge-m3 sur l'Ollama Windows (RTX 2050), PDF de 3 pages FR/EN/AR imprimé par Edge depuis les
conditions officielles du seed, base de test PostgreSQL 16 + pgvector 0.8.

| Mesure | Résultat |
| --- | --- |
| Embeddings | dimension 1024, vecteurs normalisés |
| Indexation (14 fragments) | 0,76 s, dont 43 ms d'embedding par fragment |
| Embedding d'une question | médiane 27 ms (connexion conservée) |
| Recherche hybride | médiane 4 ms ; 27 ms sur 10 000 fragments |
| Pertinence, 16 questions (4 formations × FR, EN, AR, Arabizi) | top-1 11/16, top-3 16/16, MRR 0,83 (AR 1,00 ; FR 0,83 ; EN et Arabizi 0,75) |

Les erreurs de rang 1 confondent surtout le cycle préparatoire et le cycle ingénieur, dont le texte
cite le diplôme du cycle préparatoire ; la recherche vectorielle seule donne le même résultat.

Pour reproduire : `uv run python -m scripts.rag_eval.evaluate` depuis `apps/backend`
(prérequis et lecture des résultats : `apps/backend/scripts/rag_eval/README.md`).

## Limites

- PDF uniquement (seul format accepté au dépôt) ; un PDF numérisé est refusé (pas d'OCR).
- La qualité de l'extraction arabe dépend du PDF (police avec table ToUnicode). pypdf rend les
  lignes de droite à gauche dans l'ordre visuel : les lettres sont justes, mais chiffres et
  parenthèses peuvent être déplacés ; les titres numérotés arabes sont remis dans l'ordre.
- L'utilisation par l'agent de conversation (citations dans `message_citations`) relève des tâches
  RAG suivantes.
