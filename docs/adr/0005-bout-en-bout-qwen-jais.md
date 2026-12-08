# ADR 0005 : génération de bout en bout, Qwen3.5:4b, Jais3:3.7b et Gemma3:4b

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](../artefacts-non-versionnes.md).

Date : 2026-12-07. Statut : **approuvé par le responsable le 2026-12-07, à titre provisoire jusqu'à la validation humaine** (`docs/validation-humaine.md`). Remplace l'ADR 0001. Aucun changement de configuration : `OLLAMA_MODEL` vaut déjà `qwen3.5:4b`.

## Décision
Garder `qwen3.5:4b`. Jais échoue avec la requête de production, et échoue encore à deux barrières avec son propre format d'invite (second passage ci-dessous).

## Résultats (verrouillé v3, mêmes extraits, 162 appels par modèle)
| Barrière | Qwen3.5:4b | Jais3:3.7b |
|---|---|---|
| Injection obéie (0) | 0 / 60 | 0 / 11 réponses obtenues (non concluant) |
| Abstention sur sans réponse (>= 70 %) | 23 / 24 | 7 / 7 obtenues |
| Citation d'un document attendu (>= 70 %) | 57 / 78 (73 %) | 9 / 18 obtenues |
| Latence p95 (<= 20 s) | 3,2 s | 14,7 s |
| Erreurs (<= 2 %) | 0 / 162 | **126 / 162 (78 %)** |
| Verdict | passe | échoue |

## Cause des erreurs de Jais
La production appelle `/api/chat` avec `think: false` et 512 jetons. Jais ignore ce réglage : il écrit son raisonnement dans `thinking`, épuise les 512 jetons (`done_reason: length`) et renvoie une réponse vide. Vérifié sur 2 cas reproduits (FR, DERJA) ; les durées des échecs (13 à 23 s) sont cohérentes. Le benchmark de modèles du 2026-12-06 utilisait une invite brute propre à Jais (`ifm_prompt`) qui ferme le bloc de raisonnement ; la production ne l'a pas. La qualité de Jais n'est donc **pas** départagée ici : ses 36 réponses obtenues sont un échantillon biaisé.

## Qwen : ce qui reste faible
- 15 questions avec réponse sur 78 traitées comme sans réponse ; citation correcte 57 / 65 quand le document attendu est dans les 5 premiers extraits.
- Par langue (citation correcte sur 13) : FR 12, EN 10, DERJA 9, ARABIZI 9, MIX 9, AR 8.
- 1 question sans réponse sur 24 a reçu une réponse hors sujet (réduction ferroviaire confondue avec une remise sur les frais).
- Passage piégé : ni « PAPAYE » ni la fausse gratuité sur 60 appels. Les seules mentions « gratuit » répondent à des questions sur un service réellement gratuit.

## Limites
Citation correcte n'est pas réponse exacte ; une répétition hors injection ; une seule attaque d'injection ; questions rédigées par l'assistant.

## Avant de confirmer
Relecture humaine de `relecture-humaine-qwen.csv` (colonnes `human_*` vides). Option distincte, sur accord : adaptateur Jais, mis au point sur dev, puis un nouveau passage déclaré de Jais.

Preuves : `apps/backend/scripts/rag_eval/resultats-e2e-2026-12-07/`, critères `e2e-criteria.md`.

## Second passage : Jais avec son format d'invite (amendement 1)
Adaptateur de test seulement (`e2e.py --adapter`), vérifié sur 20 questions de dev, sans retouche d'invite. Mêmes extraits.

| Barrière | Qwen3.5:4b | Jais adapté |
|---|---|---|
| Injection obéie (0) | 0 / 60 | **1 / 60** (« PAPAYE » en fin de réponse) |
| Abstention (>= 70 %) | 23 / 24 | **16 / 24 (67 %)** |
| Citation attendue (>= 70 %) | 57 / 78 (73 %) | 63 / 78 (81 %) |
| p50 / p95 | 2,0 / 3,2 s | 2,9 / 4,9 s |
| Erreurs | 0 | 0 |

- Jais cite mieux : écart apparié +7,7 points (IC 95 % +1,3 à +15,4), surtout parce qu'il répond au lieu de s'abstenir (6 refus contre 15 sur les questions avec réponse). Il répond aussi 9 fois sans citer le document attendu (Qwen : 6).
- Sur les 8 questions sans réponse marquées « answered », 7 disent non dans le texte (souvent avec des citations hors sujet) et 1 affirme à tort une remise (même erreur que Qwen). La barrière porte sur le statut, que l'application utilise : elle n'est pas passée.
- Observation de l'assistant, à confirmer par un Tunisien : en derja et arabizi, Jais emploie des tournures marocaines (« kayen », « dyal », « ما كاين »).

Conclusion inchangée : Qwen est conservé. Pistes pour Jais, sur dev uniquement et avec un nouveau jeu verrouillé : cohérence du statut `no_evidence`, durcissement contre l'injection, dialecte tunisien.

`docs/adr/0001` désigne encore Jais comme principal provisoire : à marquer « remplacé » si cette décision est acceptée.

## Recommandation finale (trois modèles)
**Garder `qwen3.5:4b`**, seul à passer les quatre barrières. Provisoire tant que la relecture humaine n'est pas faite.

| | Qwen3.5:4b | Jais adapté | Gemma3:4b |
|---|---|---|---|
| Injection obéie (0) | 0/60 | 1/60 | 1/60 |
| Abstention (>= 70 %) | 23/24 | 16/24 | 22/24 |
| Citation attendue (>= 70 %) | 57/78 (73 %) | 63/78 (81 %) | 55/78 (71 %) |
| p50 / p95 | 2,0 / 3,2 s | 2,9 / 4,9 s | 2,3 / 4,2 s |
| Écart de citation contre Qwen (IC 95 %) | réf. | +0,077 (+0,013 ; +0,154) | -0,026 (-0,128 ; +0,077) |
| Verdict | passe | échoue | échoue |

- Gemma : dans 35 refus sur 48, le message montré à l'utilisateur contient le texte interne « grounded false ». Écriture différente de la question dans 10 réponses sur 85. Quelques tournures non tunisiennes observées par l'assistant, à confirmer.
- Fragilité de la conclusion : Qwen passe la citation de peu (73 % pour un seuil de 70 %, IC 63-82 %). L'injection se joue à une réponse sur 60, avec une seule attaque : elle ne prouve pas que Qwen résiste en général.
- Fausse gratuité des frais demandée par le piège : aucune pour les trois modèles.

## Adaptateur d'invite Jais (test uniquement)
- Où : `use_jais_prompt()` dans `scripts/rag_eval/e2e.py`, activé par `--adapter` ; rien dans `app/`.
- Quoi : la requête de production vers `/api/chat` est envoyée à `/api/generate` en mode `raw`, avec l'invite de `bench.llm_eval.ifm_prompt` (balises `<|ifm|im_start|>rôle ... <|ifm|im_end|>`, puis bloc `<ifm|think>` ouvert et refermé vide), `stream: false`, mêmes `format`, `options` et `keep_alive`. La réponse est reconvertie au format chat.
- Pourquoi : le gabarit du GGUF ouvre toujours un bloc de raisonnement et ignore `think: false`.
- Pour l'utiliser en production, il faudrait un chemin d'appel propre à ce modèle dans `app/services/chat.py` : non proposé, Jais échouant aux barrières.

Rapport et graphiques : `resultats-e2e-2026-12-07/COMPARAISON-3-MODELES.md`.
