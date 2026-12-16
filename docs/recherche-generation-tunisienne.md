# Phase 4 : génération naturelle en derja et en arabizi, étude de faisabilité (2026-12-08)

Recherche seulement : l'assistant n'est pas modifié, rien n'est téléchargé ni entraîné.

## Où est la limite : le modèle

Même `qwen3.5:4b`, **sans** sources françaises, sans citations, sans vérification ni JSON
(6 essais, lecture par Claude, pas par un Tunisien) :

- derja : mélange de marocain (`ديال`), d'égyptien (`عشان`) et d'arabe standard ;
- arabizi : texte incompréhensible, ou passage à l'écriture arabe ;
- à partir de faits structurés : faits repris en partie, et dans un cas des affirmations inventées.

Les instructions, les sources en français et la vérification peuvent aggraver, mais ne sont pas la
cause principale. Aucune nouvelle consigne à Qwen n'est donc à essayer.

## Comment les réponses tunisiennes sont produites aujourd'hui

Jeu de développement « check », 31 questions derja ou arabizi : 14 refus ou précisions (textes
fixes en tunisien, non relus), 11 réponses construites à partir des fiches sans modèle, 6 rédigées
par le modèle.

## Options

| Option | Pour | Contre |
|---|---|---|
| **A. Réalisation composée à partir de faits vérifiés** : tournures tunisiennes par type de fait (frais, durée, conditions, débouchés, listes), assemblées avec les valeurs de la source | Faits inchangés par construction ; aucun téléchargement ; couvre les 11 réponses construites sur 17 répondues | Un Tunisien doit écrire et valider les tournures ; ne couvre pas les réponses libres |
| **B. Modèle tunisien réservé à la mise en langue** de phrases déjà vérifiées, faits masqués | Couvrirait les réponses libres | Fidélité non prouvée ; mémoire ; licences |
| **C. LoRA sur Qwen3.5:4b** (usage prévu par l'architecture SA-4) | Un seul modèle en service | Il faut des paires consigne/réponse validées par des Tunisiens ; entraînement incertain sur 6 Go |

## Candidats pour B (pages consultées le 2026-12-08)

| Candidat | Écritures | Licence déclarée | Sur ce poste (GPU 6 Go) | Évaluation publiée |
|---|---|---|---|---|
| [Gemma 4 E4B + adaptateur tunisien](https://huggingface.co/haithem-rtibi/gemma-4-e4b-tunisian-lora) | arabe, arabizi | « Gemma Terms of Use » | environ 5 Go : ne tient pas à côté de Qwen (échange de modèles) | aucune ; prototype selon son auteur |
| [Ta7ki-Tounsi 12B](https://huggingface.co/ESPRIT-Group/Ta7ki-Tounsi-12B) | arabe ; arabizi sur demande (85,5 %) | CC BY-NC-SA 4.0, **non commercial** | 8 Gio : ne tient pas | la plus complète, par juge automatique ; pas de relecture native de ce 12B |
| [Labess 7B](https://huggingface.co/linagora/Labess-7b-chat) | arabe seulement indiqué | Apache-2.0 ; base amont Llama 2 à vérifier | pas de GGUF indiqué | aucune |
| [NLLB-200](https://huggingface.co/facebook/nllb-200-distilled-600M/blob/main/README.md) (traduction, `aeb_Arab`) | arabe seulement | CC BY-NC 4.0, **non commercial** | petit, mais nouvelle dépendance | non vérifiée pour ce couple |
| ESPRIT-Derja-Qwen3-8B, TunCHAT 3B | arabe, arabizi selon la recherche | inconnue | inconnu | pages inaccessibles (401) |

La licence de Gemma 4 est décrite différemment par les deux fiches (Apache 2.0 pour l'une,
conditions Gemma pour l'autre) : à vérifier avant tout usage réel. Une licence non commerciale
pose question pour des établissements privés.

Données pour C : [LinTO](https://arxiv.org/html/2504.02604v1) publie du texte tunisien sous
CC BY 4.0 ; c'est du texte brut, pas des paires consigne/réponse, et rien n'indique une bonne
couverture de l'arabizi.

## Recommandation

1. **A d'abord** : seul chemin sans risque sur les faits. Prévoir une personne tunisienne.
2. **Puis un comparatif borné de B**, hors de l'assistant, avec le seul candidat qui tient sur ce
   poste et couvre les deux écritures (Gemma 4 E4B + adaptateur).
3. C seulement si A et B ne suffisent pas et si des données validées existent.

### Critères d'arrêt du comparatif (fixés d'avance)

30 phrases vérifiées issues du développement (jamais du jeu indépendant), comparées à l'aveugle
par 2 Tunisiens. Poursuivre seulement si : au moins 80 % à la fois justes et en tunisien en derja
**et** en arabizi, aucun fait modifié, et mémoire et attente acceptables sur ce poste.

Aucune option ne garantit d'atteindre les seuils d'acceptation.

## Phase 4B : preuve de concept (2026-12-08), verdict **NO-GO** pour l'intégration

### Vérifications avant téléchargement

- Adaptateur `haithem-rtibi/gemma-4-e4b-tunisian-lora` (révision `0c6723ca26ac`), conditions
  d'utilisation Gemma ; entraîné sur `unsloth/gemma-4-e4b-it-unsloth-bnb-4bit` (révision non figée).
- Base `unsloth/gemma-4-E4B-it-GGUF` (`bfc15c382204`), `Q4_K_M`, 4,98 Go, Apache-2.0.
- Pas de GGUF publié pour l'adaptateur : converti avec la bibliothèque standard
  (516 tenseurs, 34,92 Mo, comme annoncé par l'auteur). Appliqué avec le `llama-server` déjà
  présent dans l'image Ollama, dans un conteneur séparé. Ollama et la configuration inchangés.

### Protocole

36 exemples de développement (12 sujets en derja, arabizi, mixte), la même réponse française
vérifiée comme matière. A : application actuelle. B : phrases composées à partir des champs
(tournures **brouillon, non validées**). C : Gemma avec adaptateur. D : Gemma sans adaptateur.
Contrôles automatiques : listes de mots et motifs, pas une relecture humaine.

| Mesure | A Qwen | B composition | C Gemma+LoRA | D Gemma |
|---|---|---|---|---|
| Exemples couverts | 36 | 21 | 36 | 36 |
| Nombres, citations et noms intacts (réponses avec faits) | 22/30 | **15/15** | 15/30 | 18/30 |
| Citations conformes | 30/36 | 21/21 | 21/36 | 24/36 |
| Reconnu tunisien, derja | 7/23 | 9/13 | 14/23 | 13/23 |
| Reconnu tunisien, arabizi | 8/13 | 7/8 | 3/13 | 3/13 |
| Latence médiane / p95 | 2,2 / 8,1 s | négligeable | 2,0 / 13,9 s | 1,8 / 10,7 s |

La latence de C et D s'ajoute à la production de la réponse française. Les contrôles comparent à
la réponse française : A peut citer autrement sans être faux. Les listes de mots sont grossières :
« كاين » (maghrébin non tunisien) est passé dans une réponse de D sans être signalé.

Mémoire (C, D) : VRAM totale au plus 4,3 Go (dont environ 1 Go du bureau), conteneur 2,1 Gio,
RAM libre au minimum 1,9 Go. Qwen, bge-m3 et Gemma ne tiennent pas ensemble sur 6 Go :
chargement de Gemma 6 s, rechargement de Qwen environ 12 s.

### Ce qui motive le NO-GO

- L'adaptateur n'apporte rien de mesurable : il change 35 réponses sur 36 sans mieux écrire que
  le modèle sans lui, et perd plus de citations.
- Citations supprimées dans la moitié des réponses avec faits ; conditions de frais omises
  (hausse annuelle de 5 %) ; contresens (« l'ISB part étudier à l'étranger »).
- Arabizi souvent peu tunisien.
- Échange de modèles trop lent pour l'application.

À noter : Gemma 4 E4B sans adaptateur écrit une derja plus reconnaissable que Qwen d'après les
listes de mots. Seule une relecture tunisienne peut le confirmer.

### Suite proposée

Composition à partir des faits (B), après écriture et validation des tournures par un Tunisien.
Feuille de relecture à l'aveugle (129 réponses) :
`apps/backend/bench/results/tunisian-poc/relecture-tunisienne.csv` (clé dans `relecture-cle.txt`).
