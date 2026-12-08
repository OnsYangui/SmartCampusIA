# ADR 0003 : architecture de recherche RAG

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](../artefacts-non-versionnes.md).

Date : 2026-12-07. Statut : proposé (aucun changement de production).

## Décision
Garder la recherche de production telle quelle : vecteur `bge-m3` seul, mélange d'historique 0,3 pour les suivis, seuil de similarité 0,30. **Aucun composant testé n'est adopté** : aucun ne passe à la fois dev et le jeu verrouillé.

## Architecture retenue

```mermaid
flowchart LR
    Q[Question] --> H{Suivi ?}
    H -- oui --> M["vecteur courant + 0,3 × question précédente"]
    H -- non --> E[embedding bge-m3]
    M --> V[("PostgreSQL + pgvector, HNSW, fragments courants")]
    E --> V
    V --> S{"similarité >= 0,30"}
    S -- oui --> G["Qwen3.5:4b, réponse avec citations vérifiées"]
    S -- aucun extrait --> A[abstention]
```

## Composants
Écart apparié de MRR contre le vecteur seul (IC 95 %).

| Composant | dev + suivis (53) | verrouillé v2 (50) | Décision |
|---|---|---|---|
| Hybride RRF (0,1 à 1,0) | -0,002 à +0,066, IC contenant 0 | -0,038 à +0,008, IC contenant 0 | rejeté |
| Rerank par titre de section | +0,130 (+0,051 ; +0,214) | -0,032 (-0,108 ; +0,037) | rejeté : ne se généralise pas |
| Rerank LLM après titre | -0,173 contre le titre seul | non évalué | rejeté |
| Historique, mélange 0,3 | +0,013 (-0,023 ; +0,060) | +0,046 (+0,007 ; +0,099) | déjà en production, conservé ; règle dev non remplie |
| Historique, préfixe | -0,035 (-0,113 ; +0,036) | +0,114 (+0,040 ; +0,204) | non adopté (échec dev), à retester |
| Condensation LLM | +0,020 (-0,038 ; +0,075) | non évalué | rejeté |
| Routage adaptatif | +0,022 (-0,025 ; +0,078) | +0,027 (-0,024 ; +0,084) | rejeté |
| Abstention déterministe (A6a) | rejet 0 % | rejet 10 %, rétention 94 % | rejetée |
| Suffisance par LLM (A6b) | rejet 100 %, rétention 41 à 44 % | non évaluée | rejetée |

## Limite principale : abstention
La cible (70 % de rejet à 90 % de rétention) **n'est pas atteinte**. La production ne rejette aucune question sans réponse par similarité (0/10 sur le verrouillé) ; seul le comportement du modèle de génération protège, et il n'est pas mesuré ici.

## Pourquoi dev et verrouillé divergent
Dev et suivis visent les 6 documents de test, avec une réponse attendue par section. Le verrouillé v2 vise les pages officielles, avec une réponse attendue par document. Le gain du titre sur dev est vraisemblablement lié aux titres des documents de test (explication non vérifiée). Un prochain réglage doit utiliser un jeu de dev rédigé sur les pages officielles.

## Écarts au protocole
- Composants mesurés un par un contre le vecteur seul, non empilés (sauf rerank LLM après titre).
- Le « A1 » des critères est le vecteur sans historique ; la production ajoute le mélange 0,3.
- Une génération par invite (température 0, graine 42, cache), pas 3 répétitions.
- Première exécution verrouillée interrompue par un bogue (`gold_docs` vide) avant tout score affiché ou écrit ; corrigé, puis une exécution complète.
- Amendement 2 : cache d'invites de `llama-server` désactivé, un vidage du cache de pages par chargement ; gardes mémoire inchangées.

## Autres limites
Questions rédigées par l'assistant, non validées par des locuteurs tunisiens ; 8 à 11 questions par langue ; bruit d'environ ±0,02 de MRR entre deux constructions de l'index HNSW ; exposition au passage piégé identique pour toutes les variantes (5/61 en dev, 2/60 verrouillé) ; grounding, citations et obéissance aux extraits restent à mesurer de bout en bout.

## Preuves
`apps/backend/scripts/rag_eval/resultats-architecture-2026-12-07/` (`COMPARAISON.md`, graphiques, enregistrements bruts), `architecture-criteria.md`, `architecture-freeze.md`.
