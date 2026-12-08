# Architecture livrée (2026-12-07)

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](artefacts-non-versionnes.md).

Monolithe modulaire conforme à SA-4, avec les écarts notés plus bas.

```
Navigateur ── Next.js 16 (server.mjs : interface, proxy /api/v1, en-têtes)
                 └── FastAPI (routes → services)
                       ├── PostgreSQL 16 + pgvector  (métier, vecteurs HNSW, plein texte, traces)
                       └── Ollama  (qwen3.5:4b génération, bge-m3 embeddings)
```

## Parcours d'une question

1. Session visiteur (cookie), limitation de débit par IP, session et globale.
2. Mémoire : 12 derniers messages sous budget de contexte, plus les anciennes questions recopiées.
3. Refus immédiat d'une consigne adressée à l'assistant. Routage par intention (`intent.py`) :
   salutations, contact et frais sans filière sont traités sans modèle.
Formations, comparaison et admission cataloguée sont répondues à partir des fiches publiées,
sans modèle (`knowledge.py`) ; schéma complet dans `docs/qualite-rag.md`.

4. Recherche hybride (vecteur + mots) sur les versions courantes de documents actifs et non expirés ;
   un suivi est cherché avec la question qui a donné le sujet.
5. File d'attente : une génération à la fois.
6. Réponse JSON ; en flux, seules les phrases citées et vérifiées sont envoyées (ADR 0006).
7. Contrôles : recopie des règles, chiffres et liens, **noms de pièces et de formations**, citations
   limitées aux extraits montrés. Un échec remplace la réponse par un refus avec l'adresse officielle.
8. Enregistrement des citations et d'une trace sans texte ni identité (avec établissement).

## Connaissances

PDF déposés par le personnel et pages web officielles (import après validation), versionnés ;
indexation en tâche de fond ; avertissements de qualité et d'expiration, jamais de suppression
automatique. La connaissance vient de la recherche documentaire, jamais d'un réglage du modèle.

## Rôles

| Rôle | Accès |
|---|---|
| Visiteur anonyme | Site public, assistant, sources citées |
| Responsable académique | Catalogue, documents et compteurs **de son établissement** |
| Responsable d'entretiens | Son espace (« bientôt disponible ») |
| Administrateur | Tous les établissements |

## Écarts avec SA-4

- Modèle : `qwen3.5:4b` sous Ollama (ADR 0005, provisoire) au lieu de Qwen3-8B sous vLLM.
- Limitation de débit et file en mémoire : un seul processus backend.
- Non construits (hors lots) : agents LangGraph, Policy Guard, préinscription, QCM, rendez-vous,
  espaces candidat et entretiens, envoi d'e-mails, voix (faster-whisper), LoRA, Caddy, conteneurs.
