# Diagnostic C4 : pourquoi le fragment qui porte la preuve n'arrive pas dans le contexte de B0

Lecture seule (code de production, base, gels, résultats précédents inchangés). Scripts : `diag_c4.py`, `diag_c4b.py`. Aucune génération, aucun réindexage.

## Paramètres réels (code et configuration)
| Paramètre | Valeur | Source |
|---|---|---|
| Taille maximale d'un fragment | **1 200 caractères** (pas de tokens) | `chunk_max_chars` |
| Chevauchement | **150 caractères** | `chunk_overlap_chars` |
| Découpage | par page, section et paragraphe, coupe entre phrases puis entre mots ; un fragment ne traverse jamais deux pages | `chunking.py` |
| Texte embarqué | titre de section + contenu (bge-m3) | `Chunk.embedding_text` |
| Recherche | candidats vectoriels HNSW (40) + candidats mot-clé (40) fusionnés par RRF (k = 60), mais **`KEYWORD_WEIGHT = 0.0`** : la recherche est de fait **purement vectorielle** | `retrieval.py` |
| Fragments rendus | **16** (`SEARCH_LIMIT * 2`) | `answering.py` |
| Après récupération | `relevant()` puis `preferred()` puis `select_evidence()` : seuil 0,30, **2 fragments par document** (`CHUNKS_PER_DOCUMENT`, dans l'ordre d'arrivée), 5 documents, 6 000 caractères | `answering.py` |

Les fragments mesurent de 15 à 1 200 caractères (titres isolés très courts).

## Diagnostic des 10 cas
Dans les 10 cas, la phrase-preuve existe dans l'index, dans un fragment courant, publié et actif (éligible), et **tient entièrement dans un seul fragment** : aucun cas « absent de l'index » (0/10), aucun cas « coupé entre deux fragments » (0/10).

| Cas | Langue | Cause confirmée | Faits |
|---|---|---|---|
| A024 | FR | Récupérée, écartée au regroupement | fragment 4 de la page, rang de récupération 8 (sim 0,640) ; la page a 4 fragments récupérés, il est le 4e : hors des 2 gardés |
| A093 | Derja | Récupérée, écartée au regroupement | rang 5, 5 fragments de la page récupérés, tous de faible similarité (0,32 à 0,35) ; il n'entre pas non plus dans le contexte avec 3 ou 4 fragments par document (cause non isolée) |
| A110 | EN | Récupérée (rang 1, sim 0,721), **retirée par `relevant()`** | intention « programmes » : la clause `_CAREER_TEXT` écarte le fragment (section « 5. Master Marketing Digital Fr ») parce que son texte contient des mots de débouchés, alors que la question porte sur la mobilité |
| B177 | AR | Récupérée, écartée au regroupement | rang 12, 4e des 4 fragments de sa page |
| B216 | Derja | Récupérée, écartée au regroupement | rang 9, 3e des 3 fragments de sa page |
| A037 | Derja | Présente, **non récupérée** | rang global 34, sim 0,506 contre 0,519 au 16e |
| B067 | Arabizi | Présente, non récupérée | rang 71, sim 0,446 contre 0,469 |
| B154 | Derja | Présente, non récupérée | rang 18, sim 0,527 contre 0,530 : manqué de 2 rangs |
| B183 | AR | Présente, non récupérée | rang 26, sim 0,562 contre 0,580 |
| B198 | Derja | Présente, non récupérée | rang 51, sim 0,468 contre 0,517 ; fragment 11 sur 14 |

Répartition : récupérée puis écartée **5** (4 au regroupement, 1 par `relevant()`), présente mais non récupérée **5** (dont 4 en Derja ou arabizi ou arabe), absente de l'index **0**, fragmentée **0**. Dans les 5 cas non récupérés, d'autres fragments de la **même page** ont bien été récupérés : la recherche trouve le document mais classe mal le fragment, surtout pour les questions en dialecte (similarité plus faible avec des textes français).

## Hypothèses testées (sans génération)
| Hypothèse | Mesure | Verdict |
|---|---|---|
| Limite de récupération 16 → 32 (même SQL de production) | phrase-preuve récupérée : C4 5 → 7 ; 185 → 207 sur 259 questions avec recherche ; 0 perte | **Confirmé au niveau de la recherche** ; ne change pas le contexte à lui seul : la sélection garde 5 documents et 2 fragments |
| Mot-clé actif (poids 0,5 ou 1,0) | C4 5 → 5 ou 4 ; 185 → 161 ou 153 (31 à 39 pertes, 7 gains) | **Rejeté** |
| `CHUNKS_PER_DOCUMENT` = 3 (fenêtre 4 096 tokens appliquée) | C4 0 → 2 (A024, B216) ; 320 : 142 → 149 (11 gains, 4 pertes) ; documents par contexte 3,72 → 3,20 ; 55/120 contextes négatifs modifiés | Gain réel mais 4 régressions et contextes négatifs modifiés |
| `CHUNKS_PER_DOCUMENT` = 4 | C4 2 (B177, B216) ; 320 : 148 (15 gains, 9 pertes) | Plus de pertes : rejeté |
| Fragments adjacents (position ±1) de tous les fragments récupérés | phrase-preuve présente : 185 → 203 ; C4 non récupérés couverts : 4/5 (A037, B067, B154, B183 ; pas B198) | Couverture confirmée, mais **+10 554 caractères en moyenne** contre un budget de 6 000 : inutilisable tel quel ; version bornée **non testée** |

## Recommandation (au plus deux, aucune intégrée, aucune validée de bout en bout)
Les preuves ne soutiennent pas encore un changement : les gains mesurés restent soit hors contexte (limite 32), soit accompagnés de régressions (3 fragments par document). Deux pistes méritent un test de bout en bout, chacune **hypothèse** :
1. **Fragments adjacents bornés** : ajouter la position ±1 uniquement pour les fragments des 1 à 2 meilleurs documents, dans le budget de 6 000 caractères. Plafond mesuré : 4 des 5 cas non récupérés ; coût en contexte non mesuré.
2. **`CHUNKS_PER_DOCUMENT` = 3 pour les documents les mieux classés seulement** : il récupère 2 cas de C4 (+7 net sur 320) ; les 4 régressions et les 55 contextes négatifs modifiés restent à expliquer avant tout essai.

Constat à part, hors C4 : la clause `_CAREER_TEXT` de `relevant()` écarte à tort un fragment de mobilité (A110) ; un cas seulement, à surveiller sur les questions « programmes » avant d'en tirer une règle.

## Limites
10 cas, dont 8 en dialecte ou en arabe ; questions d'origine IA ; la similarité est celle du vecteur réellement utilisé par la production pour chaque question ; aucune réponse du générateur n'a été observée.
