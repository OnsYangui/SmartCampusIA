# Phase 4D : préparation du pilote LoRA 16 bits de Qwen3.5-4B (2026-12-08)

Rien n'est entraîné. Application, `.env` et modèles inchangés. Fait suite à
`docs/strategie-fine-tuning-qwen-tunisien.md`. Tout est dans `apps/backend/scripts/finetune/`.

## 0. Verdict

| Étape | Verdict |
|---|---|
| Étape 0 : convertir le Qwen non modifié et l'importer dans Ollama | **GO** |
| Essai de faisabilité sur Kaggle (20 pas) | **GO** après l'étape 0 |
| Pilote complet | **NO-GO pour l'instant** : 0 exemple tunisien fondé n'est encore validé |

Seuil proposé pour lancer le pilote : au moins 150 lignes derja **et** 150 lignes arabizi
approuvées (lots 1 à 3), pour une cible de 350 et 300.

**Jamais exécuté** : les deux notebooks (syntaxe vérifiée seulement) et le jeu de dépendances
(résolution vérifiée seulement).

## 1. Jeu de données

```
bench/results/finetune/            (ignoré par Git : à sauvegarder à part)
  raw/            lignes publiques téléchargées (syrine.json, aya.json)
  contributions/  derja.csv, arabizi.csv      <- travail des Tunisiens
  dataset/        train / validation / test (.jsonl)
  upload/         le SEUL dossier à envoyer sur Kaggle
  eval/           mesures avant / après
```

Commandes (depuis `apps/backend`) : `python -m scripts.finetune.dataset fetch | sheets | build`.
`sheets` ne remplace jamais une feuille existante.

| Partie | Prêt (train+val+test) | Cible | Origine |
|---|---|---|---|
| Conversation tunisienne (style) | 285 | 300 | Syrinesmati, CC BY 4.0, synthétique |
| Anti-oubli, données publiques | 100 | 100 | Aya, Apache-2.0, humain |
| Anti-oubli fondé FR/EN/arabe | 145 | 150 | synthétique (gabarits) |
| Derja fondée, dont mélange français | 0 | 350 | brouillons à corriger |
| Arabizi fondé | 0 | 300 | à écrire par des Tunisiens |

Soit 434 entraînement, 66 validation, 30 test. Chaque ligne porte `source`, `licence`,
`authorship`, `messages` (format exact de la production pour les exemples fondés).

Garde-fous (testés) :

- écoles **inventées** (IQM, ESO, FDN, IPY), aucun fait IIT/ISB ; la consigne système de
  l'application, qui nomme IIT et ISB, est incluse telle quelle ;
- e-mails, téléphones, pseudos, liens écartés ; questions de développement écartées (5) ; les
  questions indépendantes le seront dès que `questions.csv` existera ;
- découpage par scénario : deux formulations d'un cas ne sont jamais des deux côtés ;
- une ligne tunisienne n'entre qu'avec un verdict `ok` d'un relecteur différent de l'auteur, mêmes
  chiffres et citations que la référence, bonne écriture.

Les catégories « conseil » et « soutien » de Syrinesmati sont écartées : l'échantillon contenait des
conseils médicaux (traitement pour un enfant).

Limite : les gabarits sont répétitifs (7 types de questions). Les rédacteurs doivent **reformuler
librement**, sinon le modèle apprendra des phrases toutes faites.

## 2. Consignes aux rédacteurs et relecteurs tunisiens

Feuilles : `contributions/derja.csv` (brouillons de Claude, **pas du tunisien authentique**) et
`contributions/arabizi.csv` (vide). Excel, séparateur `;`. Commencer par la colonne `lot` = 1.

- `informations_a_utiliser` : les seules informations permises (écoles inventées).
- `reference_fr` : ce que la réponse doit dire.
- `question`, `reponse` (et `historique_…` pour un suivi) : écrire comme un étudiant et un
  conseiller parlent vraiment. Varier les tournures. `style` indique derja, mélange ou arabizi.
- Garder **à l'identique** les chiffres, dates, noms de formations et d'écoles, et les `[1]`.
- Ne rien ajouter. Pour un refus ou une précision : pas de `[1]`.
- `auteur` : initiales. En derja, laisser `brouillon Claude` si vous corrigez.
- `relecteur` : **une autre personne** ; `verdict` : `ok`, `corriger` ou `rejeter`.

Aucune donnée personnelle réelle. Puis `dataset build` : le rapport dit pourquoi une ligne est
refusée. Les contrôles automatiques voient les chiffres et les citations, pas le sens.

## 3. Dépendances et notebooks

`requirements-kaggle.txt` : torch 2.8.0, transformers 5.2.0, trl 0.22.2, peft 0.22.0,
unsloth 2026.12.5, datasets 4.8.5. Les versions de torch, transformers et trl viennent du notebook
officiel Unsloth Qwen3.5 ; l'ensemble a été résolu pour Linux, Python 3.12.

`kaggle_train.ipynb` :

| Point | Choix |
|---|---|
| Modèle | `Qwen/Qwen3.5-4B@851bf6e806ef` |
| GPU | un seul (`CUDA_VISIBLE_DEVICES=0`) : deux T4 ne font pas une seule mémoire |
| Précision | bf16 si le GPU le gère, sinon **fp16** (cas du T4), LoRA en fp32 |
| Gabarit | comparé à la chaîne que **notre Ollama** produit ; perte sur la dernière réponse seule |
| LoRA | 200 modules (32 attention complète, 72 attention linéaire, 96 MLP), arrêt sinon |
| Réglages **de départ** | rang 16, 1e-4, lot 1, accumulation 8, 3 072 tokens, 3 époques |
| Suivi | VRAM, RAM, secondes par pas, durée restante ; arrêt si perte non finie |
| Reprise | points de contrôle (3 gardés), `RESUME_FROM` |
| Entraîneur | `Trainer` de Transformers sur données déjà tokenisées (plus simple à contrôler que `SFTTrainer`) |

`MODE="smoke"` : 160 exemples, 20 pas. Il échoue si la perte de validation ne baisse pas ou si un
type de couche n'apprend rien.

## 4. Ce que vous devez faire sur Kaggle

1. Créer un compte, vérifier le téléphone si Kaggle le demande pour le GPU et Internet, et noter
   le quota affiché.
2. Créer un **Dataset privé** `smartcampus-tn-data` avec le contenu de
   `apps/backend/bench/results/finetune/upload/` (4 fichiers, rien d'autre).
3. **Étape 0** : importer `kaggle_convert.ipynb`, privé, sans GPU, Internet activé, ajouter le
   dataset, corriger `DATA` avec le chemin affiché, exécuter. Télécharger
   `base-control-Q4_K_M.gguf` et noter sa somme SHA-256.
4. Importer et comparer (§ 5).
5. **Essai** : `kaggle_train.ipynb`, GPU T4, `MODE="smoke"`. Me rapporter le résumé JSON, la
   précision, la VRAM de pointe, les secondes par pas (ou l'erreur complète).
6. Pilote : seulement après 4, 5 et les lignes tunisiennes approuvées (nouvelle version du dataset,
   `MODE="pilot"`).

Ne jamais envoyer : documents des établissements, base, `.env`, identifiants, données d'étudiants,
conversations.

## 5. Déploiement expérimental et retour arrière

Avant tout import : environ 8 Go libres au pic (fichier, copie dans le conteneur, modèle Ollama) ;
25 Go libres au 2026-12-08. La fusion et la conversion se font sur Kaggle, qui vérifie lui-même
disque (> 28 Go) et RAM (> 20 Go) et s'arrête sinon : pas de fusion sur ce poste.

PowerShell, depuis la racine du dépôt (`<fichier>` : le GGUF téléchargé) :

```powershell
Get-FileHash <fichier> -Algorithm SHA256
docker cp <fichier> smartcampus-llm-1:/tmp/model.gguf
docker cp apps/backend/scripts/finetune/Modelfile smartcampus-llm-1:/tmp/Modelfile
docker exec smartcampus-llm-1 ollama create smartcampus-qwen-control -f /tmp/Modelfile
docker exec smartcampus-llm-1 rm /tmp/model.gguf /tmp/Modelfile
cd apps/backend
$env:OLLAMA_MODEL = "smartcampus-qwen-control"
uv run python -m scripts.finetune.evaluate run control
Remove-Item Env:OLLAMA_MODEL
uv run python -m scripts.finetune.evaluate compare base control
```

Le modèle adapté suit le même chemin (`ADAPTER` dans le notebook, nom `smartcampus-qwen-tn`).

**Étape 0 réussie** si la comparaison ne signale rien de bloquant (ou des écarts expliqués). Sinon,
la chaîne de conversion change déjà le comportement : ne pas entraîner.

**Retour arrière** : l'application n'est jamais modifiée pendant ces essais (le modèle est choisi
pour un seul processus). `ollama rm smartcampus-qwen-control` ou `smartcampus-qwen-tn` suffit. Ne
jamais supprimer `qwen3.5:4b`. En cas d'adoption future : `OLLAMA_MODEL` dans `.env`, et remettre
`qwen3.5:4b` pour revenir.

## 6. Couverture : seulement 6 réponses sur 31 sont rédigées par le modèle

Les autres : 14 refus ou précisions (textes fixes) et 11 réponses construites à partir des fiches.
Un modèle adapté ne les change pas, et c'est une qualité : elles sont exactes par construction.

Architecture proposée (**non implémentée**) : séparer le **fait** de sa **mise en mots**.

| Niveau | Contenu | Risque factuel |
|---|---|---|
| 1 (recommandé) | Fiche structurée (école, formation, montant, période, citation) + **gabarits tunisiens validés** par type de fait ; le modèle adapté ne sert qu'à proposer des tournures, hors ligne, validées par un humain | nul à l'exécution |
| 2 (plus tard, si utile) | Reformulation par le modèle de la phrase du niveau 1, valeurs masquées ; acceptée seulement si chaque marque revient une fois, sans chiffre, citation ni nom nouveau, dans la bonne langue ; sinon niveau 1 | faible mais réel (le sens peut changer) |
| 3 (existant) | Réponses libres rédigées par le modèle, avec les contrôles actuels | à mesurer |

La logique déterministe (choix des fiches, refus, précisions) reste telle quelle.

### Le juge factuel

Le même modèle rédige, juge si une phrase est prouvée et si la réponse traite la question. Mesure
**actuelle** du juge seul (280 cas inventés) :

| Piège | Erreurs |
|---|---|
| phrase juste refusée | 0/80 |
| valeur changée acceptée | 0/80 |
| frais et inscription inversés, acceptés | 1/40 |
| **fait attribué à une autre école, accepté** | **21/80** |

Fausses acceptations par langue : français 1/50, anglais 0/50, **arabe 10/50, derja 11/50**.
C'est une faiblesse **présente aujourd'hui** du juge (d'autres contrôles de la chaîne peuvent
rattraper ces cas ; non mesuré ici). À traiter à part, hors de ce pilote.

Règle bloquante : un modèle qui accepte une seule phrase non prouvée que la base refusait n'est pas
adopté. Si l'adaptation abîme le juge : garder la base pour juger. Deux modèles 4B ne tiennent pas
sur 6 Go (échange d'environ 12 s) ; en production, vLLM peut servir base et adaptateur ensemble, à
vérifier pour Qwen3.5.

## 7. Évaluation avant / après

`scripts.finetune.evaluate` : 36 exemples tunisiens, 40 questions de développement FR/EN/arabe,
280 cas de juge, latence, VRAM, RAM ; `compare` signale les régressions bloquantes et produit une
feuille de relecture à l'aveugle.

Mesure « avant » (`qwen3.5:4b`) :

| Mesure | Valeur |
|---|---|
| Tunisien : réponses / faits intacts / reconnu tunisien (listes de mots) | 29/36, 28/36, 15/36 |
| FR/EN/arabe : répondu / précision / refus | 25 / 3 / 12 sur 40 |
| Latence médiane / p95 | 3,2 / 6,7 s |
| VRAM totale max / RAM libre min | 5 643 Mio / 5,9 Go |

Naturel, langue, respect des consignes et fidélité du sens : **deux Tunisiens indépendants**, à
l'aveugle. Les listes de mots ne décident rien. Critères du pilote : ceux de la phase 4C. Seuils
d'acceptation inchangés (`docs/evaluation-independante.md`) ; les 110 questions ne servent ni à
entraîner ni à régler.

## 8. Liste de contrôle de faisabilité

- [ ] Compte Kaggle, quota GPU visible, notebook et dataset privés
- [ ] Étape 0 : conversion réussie, SHA-256 noté
- [ ] Import Ollama du témoin ; comparaison sans régression bloquante
- [ ] Installation des dépendances sans conflit sur Kaggle
- [ ] Gabarit identique à Ollama (assertion du notebook)
- [ ] 200 modules LoRA trouvés ; les trois types de couches apprennent
- [ ] Perte finie et en baisse ; VRAM de pointe < 15 Go
- [ ] Durée du pilote projetée < 11 h, sinon reprise prévue
- [ ] Sortie du notebook conservée ; reprise d'un point de contrôle testée
- [ ] 150 lignes derja et 150 arabizi approuvées
- [ ] 2 relecteurs tunisiens disponibles pour l'évaluation

Risques non levés : chargement de ce modèle à vision par `FastLanguageModel` en fp16, noms des
modules à la fusion (le notebook s'arrête s'ils diffèrent), conversion GGUF des poids `mtp`,
import Ollama d'un GGUF converti par nous.
