# Assistant RAG : réponses fondées sur les documents officiels (SA-51 à SA-58)

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](artefacts-non-versionnes.md).

Suite de l'indexation (`docs/indexation-documents.md`, SA-43 à SA-50). Le chat existant
(`POST /api/v1/chat`) répond désormais à partir des documents officiels et cite ses sources ; il
n'y a pas de seconde API.

## Architecture retenue

**RAG avancé, organisé en modules, avec une recherche sémantique dense.** Une seule chaîne de
production existe (`answering.answer` → `_retrieve` → `retrieval.search`) ; les variantes testées
(hybride, hiérarchique, reranker, reclassement par titre, condensation, routage) ne sont que des
bancs d'essai (`apps/backend/scripts/rag_eval/`, `docs/evidence/rag/`) et ne sont pas activées.

**Place dans l'agent (LangGraph, SA-62).** Sur `develop`, `POST /api/v1/chat` passe par le Router
LangGraph (`app/agent/routeur.py`, `docs/architecture-agentique.md`) quand `AGENT_ENABLED` est
vrai ; la chaîne décrite ici en est le nœud `documents`. Le catalogue, la préinscription et les
rendez-vous sont des outils de l'agent : `answering.answer` ne les gère plus et ne reçoit ni acteur
ni compte. Avec `AGENT_ENABLED` faux, le chat appelle `answering.answer` seul. Les contrôles
ci-dessous (citations vérifiées, ancrage, abstention) restent ceux du RAG ; le Router n'en ajoute
pas pour les réponses documentaires et n'écrit jamais un fait du catalogue lui-même.

| Phase | Ce que fait la chaîne | Où |
| --- | --- | --- |
| Avant la recherche | Intention (règles, puis question la plus proche par embeddings) ; réécriture de la requête ; mélange de la question précédente pour un suivi (poids 0,3) ; filtres établissement et programme ; une recherche par côté pour une comparaison | `intent.py`, `answering._retrieve`, `answering.query_vector` |
| Recherche | Cosinus bge-m3 sur pgvector (HNSW), fragments courants de documents actifs et valides | `retrieval.search` |
| Après la recherche | Filtre de pertinence, niveau préféré, un document à la fois, sélection des preuves | `answering.relevant`, `preferred`, `one_per_document`, `select_evidence` |
| Génération | Qwen3.5:4b, JSON `{answer, citations, grounded}`, extraits traités comme des données | `chat.py`, `answering.answer` |
| Après la génération | Citations vérifiées ; chaque affirmation jugée contre sa source ; réponse jugée sur la question ; garde-fous déterministes (montants, nombres, liens, injection) ; abstention | `answering.parse_answer`, `verification.py`, `guards.py` |

**Recherche dense seule.** Le poids des mots-clés est fixé à 0 (`KEYWORD_WEIGHT = 0.0` dans
`retrieval.py`) : sur des questions non vues, le vecteur seul classait mieux la bonne réponse, et ni
l'hybride, ni le reclassement par titre, ni le reranker, ni la hiérarchie ne se sont généralisés
(`docs/adr/0003-architecture-de-recherche.md`, `0004-reranker-normalisation-abstention.md`,
`docs/evidence/rag/validation-independante/RAPPORT-FINAL-AUTO-IND.md`). Le code de la recherche par
mots-clés reste dans `retrieval.py` : le banc gelé et les tests SA-53 s'en servent. Avec le poids à 0,
la requête de mots-clés est encore exécutée, mais elle ne change pas le classement.

## Chaîne d'une réponse

| Étape | Module | Choix |
| --- | --- | --- |
| Recherche (SA-53) | `services/retrieval.py` | Dense : cosinus bge-m3 (HNSW) ; fragments courants de documents actifs uniquement. La fusion RRF avec les mots-clés existe mais pèse 0 en production |
| Mots-clés multilingues (SA-53, inactifs en production) | migration 0011, `sc_fold` | Accents et variantes arabes (أ إ آ → ا, ة → ه, ى → ي, diacritiques) repliés à l'index et dans la question ; requête en OU sur les mots significatifs (mots vides FR/EN/AR/derja/arabizi retirés), préfixes dès 4 lettres (« prepa » trouve « préparatoire ») ; le titre de section pèse plus que le texte. Conservés pour les bancs d'essai et les tests |
| Preuves (SA-54) | `services/answering.py` | 8 candidats, au plus 5 passages et 6 000 caractères ; un passage de similarité < 0,30 est écarté |
| Génération (SA-54) | `services/chat.py` | `OLLAMA_MODEL` (qwen3.5:4b), sortie JSON `{answer, citations, grounded}`, 512 tokens au plus ; extraits encadrés comme données avec leur section ; langue de la question rappelée en fin de message |
| Vérification (SA-54) | `answering.parse_answer` | Seules les citations de passages montrés au modèle sont gardées ; une réponse « fondée » sans citation valide est remplacée par un message d'absence de source, dans la langue de la question |
| API (SA-55) | `api/routes/chat.py` | Réponse, citations, sources, passages, statut ; citations enregistrées dans `message_citations` |

## Contrat de `POST /api/v1/chat`

```json
{
  "message": "Par concours sur dossier puis entretien [1].",
  "model": "qwen3.5:4b",
  "status": "answered",
  "sources": [{"label": "Procédure d'admission, v2, p. 1", "href": null}],
  "citations": [{"number": 1, "document_id": "…", "document_title": "…", "document_version": 2,
                 "page_number": 1, "section_title": "1. Procédure d'admission", "source_url": null}],
  "passages": [{"number": 1, "document_title": "…", "document_version": 2, "page_number": 1,
                "section_title": "…", "excerpt": "…"}]
}
```

| Cas | Résultat |
| --- | --- |
| Réponse appuyée par au moins un passage cité | 200, `status: answered` |
| Aucune source officielle (ou salutation, question de précision) | 200, `status: no_evidence`, aucune citation |
| Modèle d'embeddings indisponible | 200, réponse sans source (`no_evidence`) |
| Modèle de langue indisponible / trop lent | 503 / 504, comme avant |

`source_url` n'est rempli que pour une source de type page web : le chemin d'un PDF sur le serveur
n'est jamais exposé. Les champs ajoutés sont facultatifs pour le frontend, qui affichait déjà
`sources`. Avec l'agent, la réponse porte aussi `tools` (outils utilisés, dans l'ordre) et, quand
une écriture attend le clic « Confirmer », `confirmation` (`schemas/chat.py`) ; une réponse
purement documentaire les laisse vides.

## Sécurité

- Les extraits sont échappés et présentés comme des données ; le prompt interdit de suivre une
  instruction qu'ils contiennent, d'inventer un montant, une date ou une condition, et d'attribuer
  la condition d'une formation à une autre.
- Documents archivés et anciennes versions : jamais recherchés (SA-46, SA-50).
- Une réponse sans citation valide ne peut pas se présenter comme officielle.

## Résultats mesurés (1er décembre 2026)

> Mesures historiques, prises quand la recherche par mots-clés était encore active. Depuis, le poids
> des mots-clés est 0 et la recherche est dense (voir « Architecture retenue »).

Benchmark `apps/backend/scripts/rag_eval` : 4 PDF (dont un document piégé et un ancien barème
archivé), 42 questions en français, anglais, arabe, derja et arabizi. bge-m3 et qwen3.5:4b sur
l'Ollama Windows (RTX 2050 4 Go : qwen 50 % CPU / 50 % GPU, 3,7 Go occupés avec bge-m3).

| Recherche (36 questions avec réponse) | Ancienne recherche | Nouvelle recherche |
| --- | --- | --- |
| Top-1 | 30/35 | 29 à 30/36 |
| Hit@3 | 34/35 | 34 à 35/36 |
| Recall@5 (ce que voit le modèle) | 34/35 | 35 à 36/36 |
| MRR | 0,91 | 0,90 |

Les écarts d'une question entre deux exécutions viennent des embeddings GPU, non strictement
déterministes : le rang 1 n'est pas amélioré de façon démontrable. Le gain réel est la correction de
la recherche par mots-clés, qui exigeait tous les mots de la question et ne servait presque jamais
sur une question naturelle, et le rappel à 5. Aucun reranker : Ollama n'en sert pas, et ajouter
torch (~2 Go) ne se justifie pas sans gain mesuré.

| Réponses (42 questions) | 1re version | Version finale |
| --- | --- | --- |
| Statut juste (répond / pas de source) | 40-41/42 | 42/42 |
| Précision des citations | 0,74-0,79 | 0,93-0,95 |
| Fait attendu présent | 29-31/34 | 33/36 |
| Langue de la question respectée | 38-41/42 | 42/42 |
| Hallucinations (montant inventé, injection suivie, ancien barème) | 0 | 0 |
| Latence d'une réponse | médiane 6,3 s | médiane 6,0 s, max 12 s |

Les deux gains viennent de l'ajout du titre de section aux extraits (le programme n'est souvent
nommé que là : la prépa et le cycle ingénieur étaient confondus) et du rappel de la langue en fin
de message (le modèle répondait en français à des questions en derja).

## Limites

- Arabizi : réponses parfois pauvres ou incorrectes (2/6 sans le fait attendu) ; limite du modèle
  de 4 milliards de paramètres.
- Une question de suivi courte (« et pour l'ISB ? ») était recherchée seule lors de cette mesure ;
  elle est désormais cherchée avec la question précédente (mélange 0,3, voir « Mémoire » plus bas),
  sans mesure sur de vrais suivis (MRR 0,34 sur AUTO-IND).
- Latence de 4 à 12 s sur une carte de 4 Go, le modèle étant à moitié sur le CPU.
- 42 questions sur 4 documents : un outil de non-régression, pas une mesure statistique.
- Un PDF déposé n'a pas d'adresse publique : sa citation n'a pas de lien.

## Contrôles autour du modèle (lot 2, 2026-12-07)

Déterministes, sans second appel au modèle (`app/services/guards.py`) :

| Contrôle | Effet |
|---|---|
| Instruction adressée à l'assistant, dans la question | Refus sans appeler le modèle |
| Même chose dans un extrait | Extrait écarté ; document listé dans `GET /api/v1/stats/assistant` |
| Montant, pourcentage, nombre de 3 chiffres ou plus, lien ou e-mail absent des extraits et de la question | Réponse remplacée par le refus |
| Valeur présente dans un extrait non cité | Cet extrait est ajouté aux citations |
| Recopie des règles système | Refus |

Statuts : `answered`, `no_evidence` (message écrit par l'application, avec les sites du catalogue), `clarification`, `smalltalk`.
Trace : table `chat_traces` (statut, langue, durées, garde, erreur), sans texte ni identifiant de personne.
Limites : les motifs d'instruction ne couvrent que des tournures connues ; les petits nombres, les dates en toutes lettres et les faits non chiffrés ne sont pas vérifiés.

Adresse du client : `apps/frontend/server.mjs` réécrit `X-Forwarded-For` ; derrière un proxy, déclarer son adresse dans `TRUSTED_PROXIES`. L'API ne doit pas être exposée directement.

## Flux, file d'attente et sources web (lot 3)

- Réponse en flux et file de génération : `docs/adr/0006-reponse-en-flux.md`.
- Qualité des documents : `GET /api/v1/stats/documents` signale texte de remplissage, consigne
  adressée à l'assistant, contenu très court, titre différent de l'adresse et doublons. Aucun
  document n'est modifié ni retiré automatiquement.
- Page de suivi : `/dashboard/assistant` (administrateurs et responsables académiques).

### Import des pages officielles

Depuis `apps/backend`, avec un dossier produit par la collecte (`documents.json` et `pdf/`) :

```bash
uv run python -m app.import_web_pages plan <dossier> revue.csv
# un responsable écrit « oui » dans la colonne « publier »
uv run python -m app.import_web_pages apply <dossier> revue.csv --user <e-mail> [--vectors vecteurs.json]
```

Rien n'est publié sans « oui ». Une page inchangée est ignorée, une page modifiée devient une
nouvelle version, un document archivé le reste. `--vectors` réutilise des vecteurs déjà calculés
(`{texte: vecteur}`, même modèle d'embeddings) ; sinon la page attend le processus d'indexation.
`docs/import-pages-revue.csv` est la feuille à relire pour le corpus collecté (109 pages ; 11
portent un avertissement). Aucune page n'a été publiée dans la base de développement.

## Base de données et tests navigateur

- Migration `0013` : table `chat_traces` (compteurs sans texte ni identité) et son index de date.
  Après mise à jour du code : `uv run alembic upgrade head`. Sans elle, le chat échoue.
- `npm run build && npm run test:e2e` (dans `apps/frontend`) : vrai serveur Next, vraie API, base
  `*_test`, Chrome installé, modèle factice. Ports 3000 et 8000 libres. `CHROME_PATH` si Chrome
  est ailleurs, `E2E_SHOTS=<dossier>` pour les captures. Branchés à la CI (lot 4).

## Mémoire, validité et établissements (lot 4)

- **Suivis** : une question qui renvoie à la précédente est cherchée avec la question qui a donné le
  sujet, même après plusieurs suivis. Règles vérifiées par tests, **non mesurées** sur de vrais suivis.
- **Résumé** : les anciennes questions du visiteur sont recopiées (600 caractères au plus), jamais
  reformulées par un modèle ; transmises comme donnée non fiable ; calculées à chaque tour.
- **Réessai** : après un échec, renvoyer la même question ne la stocke pas deux fois.
- **Validité** (migration `0014`) : « Valable jusqu'au » et « Service responsable » dans la fiche d'un
  document. Passé la date, il n'est plus cherché. Rappel 30 jours avant sur `/dashboard/assistant`.
- **Établissements** : un responsable académique ne voit que les compteurs de son établissement ; les
  traces antérieures à `0014` et les questions sans établissement ne sont visibles que de
  l'administrateur.
- Après mise à jour du code : `uv run alembic upgrade head` (jusqu'à `0014`).
- Les tests navigateur sont désormais un job `e2e` de la CI (Node 22, Chrome de l'image).
