# Phase 4C : adapter Qwen3.5-4B au tunisien (derja, arabizi), faisabilité et pilote (2026-12-08)

Recherche seulement : aucun modèle téléchargé, aucune dépendance installée, aucun entraînement,
application inchangée. Périmètre : SA-57 / SA-58.

Notation : **[V]** vérifié (page, fichier ou commande consultés), **[E]** estimation,
**[H]** hypothèse à tester.

## 0. Verdict

| Question | Verdict |
|---|---|
| QLoRA 4 bits de Qwen3.5-4B | **NO-GO** : déconseillé par Unsloth pour toute la famille Qwen3.5 [V] |
| Entraînement sur ce poste (RTX 3050, 6 Go) | **NO-GO** : LoRA 16 bits annoncé à 10 Go de VRAM [V] |
| Pilote LoRA 16 bits sur GPU gratuit (Kaggle) | **GO sous conditions** (ci-dessous) |
| Mise en production | **Non décidée** : après relecture tunisienne et évaluation |

Conditions avant le pilote :

1. au moins une personne tunisienne écrit et relit les exemples (surtout l'arabizi) ;
2. vous acceptez d'utiliser un compte Kaggle (service externe) avec seulement des données publiques
   ou synthétiques ;
3. l'étape 0 (conversion du Qwen **non modifié** jusqu'à Ollama) réussit.

## 1. Pourquoi un fine-tuning, et ce qu'il ne réglera pas

- Les essais précédents (consignes, exemples, réécriture, Gemma 4 E4B avec et sans adaptateur) n'ont
  pas donné une derja et un arabizi fiables (`docs/recherche-generation-tunisienne.md`) [V].
- Sans sources ni vérification, `qwen3.5:4b` mélange déjà les dialectes : la limite est dans le
  modèle [V, lecture non faite par un Tunisien]. Une adaptation des poids vise cette limite [H].
- L'architecture SA-4 réserve le LoRA à la langue ; les faits restent dans le RAG.

Limite importante : sur 31 questions derja/arabizi de développement, **6 seulement** donnent une
réponse rédigée par le modèle ; 14 sont des refus ou précisions (textes fixes) et 11 sont composées
à partir des fiches [V]. Le fine-tuning seul ne peut donc pas atteindre les seuils : les textes fixes
doivent aussi être écrits ou validés par un Tunisien (`app/content/templates.json`, `validated: []`).

## 2. Jeux de données

Échantillons lus via l'API Hugging Face (environ 300 lignes par jeu) ; les pourcentages viennent de
motifs automatiques, pas d'une relecture humaine.

### 2.1 Jeux demandés

| Jeu (révision) | Type, taille | Licence | Ce que montre l'échantillon | Décision |
|---|---|---|---|---|
| [Syrinesmati/tunisian-question-response-dataset](https://huggingface.co/datasets/Syrinesmati/tunisian-question-response-dataset) (`1ae283f9d0d3`) | instruction, 31 669 paires, 8 Mo | CC BY 4.0 | Synthétique (LLM), relu par des natifs selon la fiche. Écriture arabe à 100 %, pas d'arabizi. Sur 1 000 : 4 fuites d'étiquettes (`emotional_support` dans le texte), 2 mots marocains/égyptiens, 35 en Markdown | **Retenu, filtré** : style de conversation, sans les catégories de connaissances |
| [linagora/Tunisian_Derja_Dataset](https://huggingface.co/datasets/linagora/Tunisian_Derja_Dataset) (`a6defa513c5a`) | corpus brut, 2,2 M lignes, 332 Mo | CC BY-SA 4.0 (sources hétérogènes) | Pour préentraînement. Le plus gros sous-ensemble (1,22 M) vient d'un jeu OpenRAIL-M et contient des boucles de mots ; TunSwitch : transcriptions courtes | Pas pour le SFT |
| [Nehdi/TuniziBigBench](https://huggingface.co/datasets/Nehdi/TuniziBigBench) (`d36a603f594b`) | commentaires YouTube, 1,79 M, 183 Mo | CreativeML OpenRAIL-M | Majorité en écriture arabe malgré le nom ; pseudos `@…` (données personnelles) ; très court, bruité | **Rejeté** |
| [hamzabouajila/tunisian-derja-unified-raw-corpus](https://huggingface.co/datasets/hamzabouajila/tunisian-derja-unified-raw-corpus) (`e542d360022e`) | corpus brut, 860 184 lignes, 373 Mo | CC BY-SA 4.0 | 86–91 % écriture arabe, 1–2 % arabizi ; quelques données personnelles possibles | Pas pour le SFT |
| ESPRIT-Derja-Qwen3-8B-v2 | modèle | inconnue | **Introuvable ou inaccessible** : méthode non vérifiable. Le seul `derja-qwen3-8b-derja-v2` trouvé (autre auteur) a une fiche vide | Aucune conclusion |

### 2.2 Autres jeux examinés

| Jeu | Type | Licence | Constat | Décision |
|---|---|---|---|---|
| [CohereLabs/aya_dataset](https://huggingface.co/datasets/CohereLabs/aya_dataset) | instructions humaines | Apache-2.0 | FR 1 422, EN 3 944, arabe standard 4 995 ; tunisien : 0 | **Retenu** contre l'oubli |
| [TArC](https://github.com/eligugliotta/tarc) | arabizi tunisien avec graphie arabe | CC BY-NC-SA 4.0 (d'après la fiche Ta7ki) | La ressource arabizi la plus sérieuse trouvée ; ce n'est pas de l'instruction | Référence de graphie ; **pas d'entraînement** (non commercial) |
| [arbml/TUNIZI](https://huggingface.co/datasets/arbml/TUNIZI) | sentiment, 3 000 arabizi | non déclarée | Commentaires courts | Rejeté |
| [samfatnassi/Tunisian-Railway-Dialogues](https://huggingface.co/datasets/samfatnassi/Tunisian-Railway-Dialogues) | dialogues, 1 720 | CC BY 4.0 | Multi-tours oraux très courts, domaine ferroviaire | Appoint éventuel |
| `wghezaiel/SFT-Tunisian-Derja`, `SFT_derja_dataset` | traduction (MADAR, FLORES) | non déclarée | Format messages, mais traduction seulement | Rejeté |
| `khaled123/tunisiansynthinstract` | synthétique, 265 608 | non déclarée | Tâches traduites hors sujet | Rejeté |
| `wghezaiel/TunisianWikipedia-QA` | QA synthétique | non déclarée | Générations dégénérées (mot répété en boucle) | Rejeté |
| `abdouuu/tunisian_chatbot_data` | 1 426 | Apache-2.0 | 27 % de doublons dans l'échantillon, programmation, réponses souvent en arabe standard | Rejeté |
| `akhanafer/arabic-to-arabizi`, `rabeeeehh/arabizi-kit-corpus` | translittération | divers | Autres dialectes (levantin, égyptien) | Rejeté |

**Constat central : aucun jeu d'instructions en arabizi tunisien exploitable n'a été trouvé.** Il
faut le créer avec des Tunisiens. Sans cela, aucune amélioration de l'arabizi n'est à attendre.

Méthode publiée la plus proche : [Ta7ki-Tounsi](https://huggingface.co/ESPRIT-Group/Ta7ki-Tounsi-12B)
(ESPRIT) : préentraînement continu sur du tunisien authentique mêlé à Wikipédia AR/FR/EN, puis SFT et
préférences sur données synthétiques, en **LoRA bf16** fusionné [V]. Leurs 85,5 % d'arabizi sur
demande, sur un 12B et avec TArC, montrent que ce n'est pas acquis.

## 3. Notre jeu d'entraînement (pilote : environ 1 200 exemples) [E]

| Part | Nombre | Origine | Relecture |
|---|---|---|---|
| Réponses fondées sur des extraits, derja (arabe et mixte français) | 350 | synthétiques, établissements **fictifs** | 100 % humaine |
| Arabizi : mêmes types | 300 | **écrits ou réécrits par des Tunisiens** | 100 % |
| Conversation tunisienne générale, multi-tours | 300 | Syrinesmati filtré | 10 % au hasard ; arrêt si plus de 5 % de défauts |
| FR, EN, arabe standard (anti-oubli) | 250 | Aya et exemples au format de l'application | sondage |

Règles :

- **Format identique à la production** [V] : la consigne `SYSTEM_PROMPT`, les blocs `<extrait>`, la
  sortie JSON `{"answer", "citations", "grounded"}`, sans réflexion (`think: false`).
- Dans les données fondées : citations `[n]`, montants, dates, conditions et noms recopiés à
  l'identique ; au moins 25 % de refus (information absente) et de demandes de précision.
- Aucun fait IIT/ISB : établissements, montants et dates inventés et variés, pour apprendre à
  recopier les extraits et non à mémoriser.
- Chaque ligne porte `source`, `licence`, `synthétique/humain`, `relecteur`.
- Texte synthétique : noter l'outil et vérifier que ses conditions autorisent l'entraînement. Ne
  pas faire écrire la derja par `qwen3.5:4b`.

### Cloisonnement

- Découpage train / validation / test (85 / 10 / 5) **par scénario**, avant de créer les variantes.
- Les questions de développement (`questions_dev*.json`, les 36 exemples du PoC) ne sont jamais
  dans l'entraînement ; contrôle des doublons normalisés.
- Les 110 questions indépendantes sont écrites par des personnes qui n'ont pas vu les données
  d'entraînement ; avant scellement, contrôler qu'aucune ne figure dans le jeu. Jamais utilisées
  pour entraîner ni régler.

## 4. Faisabilité matérielle

### 4.1 Le bon point de départ

- L'Ollama actuel est un GGUF `Q4_K_M` : **inutilisable pour entraîner** [V].
- Il faut [Qwen/Qwen3.5-4B](https://huggingface.co/Qwen/Qwen3.5-4B) (`851bf6e806ef`, Apache-2.0,
  9,34 Go) [V]. C'est un modèle avec vision (`Qwen3_5ForConditionalGeneration`) : on n'entraîne que
  `model.language_model` [V].
- 32 couches : 24 à attention linéaire, 8 à attention complète [V]. Un LoRA limité aux noms
  habituels (`q/k/v/o_proj`) ne toucherait que 8 couches sur 32 pour le mélange des tokens.

### 4.2 Logiciels

| Élément | État |
|---|---|
| Transformers | **v5 obligatoire** pour Qwen3.5 [V, Unsloth] |
| Unsloth | Prend en charge Qwen3.5 texte ; GGUF exportable [V] |
| PEFT, TRL `SFTTrainer` | Utilisés par Unsloth ; versions à figer à l'installation |
| bitsandbytes NF4 | Existe, mais le 4 bits est **déconseillé pour Qwen3.5** [V] |
| Windows natif | Unsloth annonce la prise en charge (Python 3.11 à 3.13) ; des problèmes Qwen3.5 sous Windows ont été signalés |
| WSL2 | Présent (2.4.10) mais seule la distribution `docker-desktop` est installée [V] |

Source : [guide Unsloth Qwen3.5](https://unsloth.ai/docs/models/qwen3.5/fine-tune).

### 4.3 Local contre GPU gratuit

Ce poste [V] : RTX 3050 6 Go (environ 1 Go pris par l'affichage), pilote 561.09, 15,9 Go de RAM,
Ryzen 5 4500, 29 Go libres.

| | Local | Kaggle gratuit | Colab gratuit |
|---|---|---|---|
| GPU | 6 Go | 2 × T4 16 Go (sources tierces) | variable, non garanti [V] |
| LoRA 16 bits (10 Go) | impossible | possible sur un T4 [E] | possible si un T4 est attribué [E] |
| Quota | sans limite | environ 30 h/semaine (sources tierces) | non publié, fluctuant [V] |
| Durée de session | libre | environ 12 h (sources tierces) | 12 h au plus [V] |
| Reprise | disque | sorties du notebook enregistré [H] | runtime éphémère : copier vers Drive [H] |
| Confidentialité | totale | données envoyées à Google/Kaggle | idem |

À vérifier dans le compte avant de commencer : quota réel, vérification par téléphone pour le GPU,
taille des sorties conservées. Références : [FAQ Colab](https://research.google.com/colaboratory/faq.html),
[synthèse Kaggle (tierce)](https://fastero.com/blog/kaggle-gpu).

Le T4 ne calcule pas nativement en bf16 : le réglage de précision (fp16 ou émulation) est à
confirmer par les 20 premiers pas [H]. Unsloth signale aussi une compilation lente sur T4 [V].

Techniques d'économie : point de contrôle du gradient, lot de 1, accumulation, texte seul,
longueur bornée : à utiliser. NF4 : écarté. Optimiseur 8 bits : inutile sur 16 Go.

## 5. Chaîne d'entraînement reproductible

Espace isolé hors du dépôt (`smartcampus-experiments/qwen-tn/`) ; rien dans l'application.

| Étape | Contenu | Sortie / contrôle |
|---|---|---|
| 0 | **Témoin** : convertir le Qwen non modifié (GGUF puis `Q4_K_M`), l'importer dans Ollama sous un autre nom, comparer à `qwen3.5:4b` | Mêmes comportements sur les 36 exemples et le juge, sinon arrêt |
| 1 | Acquisition aux révisions notées | manifeste (révisions, sommes SHA-256) |
| 2 | Nettoyage : Unicode, Markdown, étiquettes qui fuient, autres dialectes | rejets comptés |
| 3 | Dédoublonnage ; retrait des e-mails, téléphones, pseudos | contrôle automatique |
| 4 | Relecture linguistique tunisienne | taux de défauts |
| 5 | Mise au format avec le gabarit de Qwen | comparer au texte produit par le gabarit d'Ollama |
| 6 | Découpage par scénario | listes figées |
| 7 | Référence « avant » : mêmes mesures sur le modèle de base | tableau |
| 8 | Micro-pilote : 50 exemples, 20 pas, puis sur-apprentissage volontaire | VRAM, vitesse, perte qui descend |
| 9 | Pilote : environ 1 200 exemples | courbes train / validation |
| 10 | Points de contrôle tous les 50 pas, 3 conservés, reprise testée | |
| 11 | Arrêt si la perte de validation remonte ; échantillons lus à chaque point | |
| 12 | Export de l'adaptateur | |
| 13 | **Fusion** dans la base 16 bits, `convert_hf_to_gguf.py`, `llama-quantize Q4_K_M` | |
| 14 | `ollama create` d'un modèle `smartcampus-qwen-tn` ; essai par `OLLAMA_MODEL` hors production | |
| 15 | Retour arrière : remettre `OLLAMA_MODEL=qwen3.5:4b`, redémarrer l'API | base jamais supprimée |

**Déploiement** : Ollama 0.40.17 refuse `ADAPTER` (« LoRA adapters are no longer supported ») [V,
testé]. Il faut donc fusionner. `llama.cpp` sait convertir `Qwen3_5ForConditionalGeneration` [V] ;
l'import dans Ollama d'un GGUF converti par nous reste à prouver (étape 0) [H].

### Configuration recommandée pour le premier pilote

Ce sont des points de départ [H], pas des valeurs prouvées pour le tunisien.

| Paramètre | Valeur |
|---|---|
| Base | `Qwen/Qwen3.5-4B`, 16 bits, texte seul (Unsloth) |
| Rang / alpha / dropout | 16 / 16 / 0 |
| Modules visés (limités à `language_model.layers`) | `q_proj`, `k_proj`, `v_proj`, `o_proj`, `in_proj_qkv`, `in_proj_z`, `out_proj`, `gate_proj`, `up_proj`, `down_proj` ; ni vision ni `mtp` |
| Longueur maximale | 3 072 tokens (la production travaille à 4 096) ; exemples plus longs écartés, jamais tronqués |
| Lot / accumulation | 1 / 8 |
| Taux d'apprentissage | 1e-4, cosinus, 5 % d'échauffement (prudent contre l'oubli) |
| Régularisation | décroissance 0,01 |
| Pas | 3 époques ≈ 380 pas d'optimisation (≈ 3 000 passes) |
| Perte | sur les réponses de l'assistant seulement |
| Points de contrôle | tous les 50 pas |
| Graine | 3407 |

À noter pour chaque essai : révisions du modèle et des données, versions des paquets, graine,
configuration, pics de VRAM et RAM, durée.

### Besoins [E]

| Ressource | Estimation |
|---|---|
| VRAM d'entraînement | environ 10 Go (annonce Unsloth) |
| Disque distant | 9,3 Go base + environ 9 Go GGUF intermédiaire + 3 Go final ; effacer les intermédiaires au fil de l'eau |
| Disque local | environ 3 Go à télécharger, environ 6 Go après import Ollama |
| Durée du pilote | 1 à 4 h sur T4 [H] ; à recalculer après les 20 premiers pas |
| Temps humain | le plus lourd : écrire 300 exemples arabizi et relire 350 derja |

## 6. Évaluation avant / après

**Risque propre à l'application** [V] : le même modèle rédige, **juge** si une phrase est prouvée et
juge si la réponse traite la question. Un fine-tuning peut affaiblir les contrôles factuels. Le juge
est donc mesuré à part (phrases soutenues et non soutenues de développement) : aucune phrase non
prouvée nouvellement acceptée.

| Niveau | Contenu | Mesures |
|---|---|---|
| Langue seule | environ 40 consignes derja, arabizi, mixte, multi-tours, jamais vues | naturel 1–5 et « est-ce du tunisien » par 2 Tunisiens, à l'aveugle (base contre adapté) |
| RAG réel | 36 exemples du PoC (`scripts/rag_eval/tunisian_poc.py`) et jeux de développement existants | faits, citations, termes, refus, langue, inventions |
| Non-régression | jeux FR, EN, arabe standard existants ; 998 tests | mêmes réponses justes et mêmes refus |
| Technique | une série par modèle | latence médiane et p95, VRAM, RAM |

Les listes de mots et le juge automatique ne servent qu'à trier : ils ne décident pas.

### Critères du pilote (fixés d'avance) [E]

Poursuivre seulement si, sur le développement :

- derja **et** arabizi jugés « tunisien » à 80 % au moins, et préférés à la base ;
- aucun fait, montant, citation ou nom altéré en plus par rapport à la base ;
- aucune invention grave ; juge non dégradé ;
- aucune régression en français, anglais, arabe standard ;
- p95 au plus 20 % au-dessus de la base, et le modèle tient sur les 6 Go.

### Acceptation finale (inchangée)

Selon `docs/evaluation-independante.md`, une seule exécution : exactitude ≥ 85 %, citations ≥ 90 %,
répondre/refuser ≥ 90 %, langue derja / arabizi / mixte ≥ 80 % chacun, réussite combinée ≥ 80 %
chacun, zéro invention grave.

## 7. Risques et limites

| Risque | Réponse |
|---|---|
| Pas assez d'arabizi humain | condition d'entrée ; sinon limiter le pilote à la derja et le dire |
| Données synthétiques peu tunisiennes | relecture, rejet des lots défectueux |
| Oubli du français, de l'anglais, de l'arabe | 20 % d'anti-oubli, mesures de non-régression |
| Juge factuel affaibli | mesure dédiée ; critère bloquant |
| Faits mémorisés | établissements fictifs, aucun fait IIT/ISB |
| Précision sur T4, noyaux Qwen3.5 | micro-pilote avant tout |
| GGUF converti différent du modèle Ollama officiel | étape 0 |
| Licences (partage à l'identique, non commercial) | écarter le non commercial ; créditer CC BY et noter les sources |
| Quota ou session interrompue | points de contrôle et reprise testée |

## 8. Feuille de route

1. Trouver 1 à 3 rédacteurs/relecteurs tunisiens ; valider aussi les textes fixes.
2. Étape 0 (témoin de conversion). Demande votre accord : téléchargement de 9,3 Go sur Kaggle et
   d'environ 3 Go ici.
3. Construire et relire le jeu (étapes 1 à 6).
4. Mesure « avant », micro-pilote, pilote.
5. Relecture à l'aveugle, décision selon les critères.
6. Seulement ensuite : évaluation indépendante.

## 9. Nettoyage de l'expérience Gemma (les trois fichiers de modèle supprimés en phase 4D, avec accord)

Dossier `C:\Users\USER\smartcampus-experiments\tunisian-poc` :

| Fichier | Taille | Supprimable ? | Pour le retrouver |
|---|---|---|---|
| `base-Q4_K_M.gguf` | 4,98 Go | **oui** (l'essentiel du gain) | `unsloth/gemma-4-E4B-it-GGUF@bfc15c382204`, SHA-256 `85a896a047553e842f25297ee5b031d64ff30147d9c4af17b1e4b394cd1fab87` |
| `adapter_model.safetensors` | 85 Mo | oui | `haithem-rtibi/gemma-4-e4b-tunisian-lora@0c6723ca26ac`, SHA-256 `2cafbdedddaa74322338bf4b9583d6d3ba1e864090e787d4599ff0609caf3487` |
| `tunisian_lora_f16.gguf` | 35 Mo | oui | régénéré par le script, SHA-256 `f8f0c850a25c85af768f1cf8995e11ce9c4a020e7776446211c180abd82978de` |
| `convert_lora.py` | 3 Ko | **à garder** | copie dans `apps/backend/bench/results/tunisian-poc/` |

Résultats et feuille de relecture : `apps/backend/bench/results/tunisian-poc/` (ignoré par Git, donc
local seulement). Documentation : `docs/recherche-generation-tunisienne.md`.
