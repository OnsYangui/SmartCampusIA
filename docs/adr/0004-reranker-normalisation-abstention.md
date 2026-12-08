# ADR 0004 : reranker, normalisation derja/arabizi, historique et abstention

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](../artefacts-non-versionnes.md).

Date : 2026-12-07. Statut : proposé (aucun changement de production). Complète l'ADR 0003.

## Décision
Aucun des quatre candidats n'est adopté. La recherche de production reste inchangée.

```mermaid
flowchart LR
    Q[Question] --> H{Suivi ?}
    H -- oui --> M["vecteur + 0,3 × question précédente"]
    H -- non --> E[bge-m3]
    M --> V[("pgvector")]
    E --> V
    V --> S{"similarité >= 0,30"}
    S --> G["génération avec citations vérifiées"]
    G -.-> X["à décider : bout en bout Qwen / Jais"]
    V -.-> R["rejeté : reranker CPU (p95 4,8 s > 1,5 s)"]
```

## Résultats
Jeux sur les pages officielles : dev 80 questions, verrouillé v3 102, familles de documents disjointes. Écart apparié de MRR (IC 95 %) sur le sous-ensemble visé.

| Candidat | dev | verrouillé v3 | Décision |
|---|---|---|---|
| C1 préfixe d'historique (suivis) | +0,153 (-0,083 ; +0,403) | +0,176 (+0,038 ; +0,336) | rejeté : échec dev |
| C2 normalisation (DERJA, ARABIZI, MIX) | +0,142 (+0,056 ; +0,239) | +0,013 (-0,060 ; +0,082) | rejeté : ne se généralise pas |
| C3 `bge-reranker-v2-m3` Q4_K_M | -0,018 (-0,094 ; +0,061) | +0,040 (-0,021 ; +0,105) | rejeté : qualité non démontrée et latence |
| C4 abstention par score du reranker | rejet 90 %, rétention 90 % | rejet 96 %, rétention 83 % | rejeté : rétention < 90 % et latence |

- C2 : le lexique, construit sur dev, couvre le vocabulaire de dev et peu celui d'autres questions (DERJA en baisse sur le verrouillé : -0,067). Une liste de mots ne suffit pas.
- C4 est le seul signal d'abstention utile trouvé (la similarité de production rejette 0 % sur les deux jeux). Il mérite un nouvel essai sur un matériel où le reranker tient la latence, avec un seuil recalibré sur plus de données. La latence sur GPU n'a pas été mesurée : la VRAM est occupée par le modèle de génération (5,75 / 6 Go).
- C1 : positif trois fois sur quatre mesures, mais négatif sur le premier dev (ADR 0003). Indice, pas preuve ; à confirmer par un essai annoncé à l'avance sur au moins 60 suivis.

## Reranker : provenance
`gpustack/bge-reranker-v2-m3-GGUF` (conversion tierce, révision `3093af03`), 438 376 864 octets, SHA-256 `e186a244…b3673` conforme au dépôt ; métadonnées du fichier : BAAI, 568M, Apache-2.0. Servi par `llama-server --reranking` de l'image `ollama/ollama:0.40.17`, CPU Ryzen 5 4500 (6 cœurs). La fidélité de la quantification au modèle BAAI n'a pas été comparée.

## Limites
Questions rédigées par l'assistant (qui connaissait les résultats du verrouillé v2), derja et arabizi non validés par des Tunisiens ; sous-ensembles petits ; cosinus exact au lieu de HNSW ; le lexique et les questions verrouillées ont le même auteur.

## Preuves
`apps/backend/scripts/rag_eval/resultats-phase3-2026-12-07/`, `phase3-criteria.md` (amendements 1 et 2), `phase3-freeze.json`.

## Étape suivante
Bout en bout Qwen3.5:4b contre Jais : `scripts/rag_eval/e2e.py`, critères `e2e-criteria.md`, contextes déjà calculés (162 appels par modèle). Non exécuté.
