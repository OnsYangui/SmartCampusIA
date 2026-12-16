# Architecture agentique (SA-61)

Date : 16/12/2026. Branche de mesure : `feat/comparaison-agents`.
Banc : `apps/backend/bench/agents/` (27 cas, `cas.json`).

## 1. Objectif

Choisir comment l'assistant de SmartCampusIA décide quoi faire d'une question :
répondre avec le catalogue, interroger les documents (RAG), orienter,
préinscrire ou réserver un entretien. Le document fixe aussi ce que l'agent
décide, ce que le Backend contrôle et ce qui demande une validation humaine.

## 2. Solutions possibles

### Solutions mesurées

| | ReAct (LangChain) | Router (LangGraph) |
|---|---|---|
| Principe | Le LLM enchaîne librement « réfléchir, appeler un outil, relire » jusqu'à sa réponse | Un appel LLM choisit l'outil et ses arguments (JSON validé), le Backend exécute, puis une rédaction courte |
| Bibliothèque | `langchain.agents.create_agent` | `langgraph.StateGraph` (déjà dans le projet) |
| Nombre d'appels LLM | Variable (1 à 5) | Borné (1 ou 2) |
| Chemin suivi | Décidé par le LLM | Fixé par le graphe, visible et testable |

Le RAG seul de `develop` (sans agent) sert de point de référence.

### Autres solutions étudiées (non mesurées)

| Solution | Principe | Complexité | Coût | Pourquoi elle n'est pas retenue |
|---|---|---|---|---|
| Règles et mots-clés sans LLM | Le Backend choisit l'outil par expressions régulières | Faible au début, puis forte (règles à maintenir) | Nul | N'extrait pas bien les arguments (formation, nom, créneau) et casse dès qu'une formulation change |
| Agent hybride (ancienne version) | Règles Backend d'abord, LLM en secours | Forte : deux chemins à maintenir et à tester | 1 à 2 appels | Retiré de develop (sauvegarde : `sauvegarde/develop-agent-hybride`) ; il fait le même travail que le Router avec plus de code |
| Appel d'outils natif d'Ollama, sans framework | Le modèle appelle les outils directement | Moyenne : boucle et contrôles à coder soi-même | Comme ReAct | Même mécanisme que ReAct, donc mêmes défauts avec un modèle 4B |
| Plan puis exécution | Le LLM écrit un plan de plusieurs étapes puis l'exécute | Forte | 3 appels LLM ou plus | Trop lent sur CPU ; nos questions demandent 1 ou 2 actions, pas un plan |
| Plusieurs agents avec superviseur | Un agent répartit le travail entre des agents spécialisés | Très forte | Le plus élevé | Surdimensionné pour 8 outils ; un modèle 4B se trompe davantage quand les étapes se multiplient |
| Modèle en ligne (API cloud) | Un grand modèle hébergé à l'extérieur | Faible | Payant à chaque question | Données des candidats envoyées hors de l'établissement ; le projet a choisi Ollama en local (ADR 0005) |

Seules les deux solutions mesurées restent compatibles avec un modèle local
de 4B sur CPU, des données qui restent sur place et une confirmation humaine
avant toute écriture.

## 3. Méthode

- Modèle : `qwen3.5:4b` via Ollama, `temperature=0`, sur CPU (poste de
  développement, sans GPU utilisable). Embeddings : `bge-m3`.
- Les deux agents reçoivent les mêmes 8 outils et passent par la même
  fonction Backend `executer`, qui applique le rôle, les outils activés, la
  limite d'appels et la confirmation avant écriture.
- 27 cas : formations, admission, tarifs, orientation, rendez-vous,
  préinscription, permissions, configuration, limite d'appels, hors sujet,
  documents (RAG) et question mixte.
- Deux sources : données figées (contrôle exact) puis données réelles
  (`services/catalog.py` et `services/answering.answer`, en lecture seule).

## 4. Résultats

### Données réelles (catalogue et RAG de la base)

| Critère | ReAct LangChain | Router LangGraph | RAG seul |
|---|---|---|---|
| Outil correct | 24/27 | **26/27** | — |
| Arguments corrects | 24/27 | **26/27** | — |
| Issue correcte | **25/27** | 24/27 | 16/27 |
| Chiffres inventés | 0 | 0 | 0 |
| Citations du RAG gardées | 0/2 | **2/2** | 2/2 |
| Latence moyenne | 139,9 s | **49,7 s** | 63,1 s |
| Latence maximale | 367,8 s | **235,4 s** | 208,5 s |
| Appels LLM par question | 2,22 | **1,30** | 0,19 |

### Données figées

| Critère | ReAct LangChain | Router LangGraph |
|---|---|---|
| Outil correct | 22/27 | **26/27** |
| Arguments corrects | 21/27 | **26/27** |
| Issue correcte | 24/27 | **25/27** |
| Citations du RAG gardées | 0/4 | **4/4** |
| Latence moyenne | 92,2 s | **31,0 s** |
| Appels LLM par question | 2,11 | **1,30** |

### Erreurs observées

- ReAct envoie des questions d'admission vers les documents au lieu du
  catalogue (A1), ne tente pas une préinscription que le Backend devait
  refuser (P3), gaspille son seul appel autorisé (L1), réécrit les réponses
  du RAG en perdant les renvois [n], et a ajouté une devise (« € ») et un
  nom inventé lors d'un essai.
- Router : « cycle préparatoire, quel bac » routé vers l'orientation (A2) ;
  une seule action par question, donc la question mixte M1 n'est traitée
  qu'à moitié.
- D3 échoue partout, RAG seul compris : aucun document indexé ne parle de
  réduction pour paiement anticipé. C'est un manque de contenu.
- Le RAG seul répond bien aux documents mais ne sait ni lire le catalogue
  structuré, ni orienter, ni préinscrire, ni réserver (16/27).

## 5. Comparaison

| Critère | ReAct LangChain | Router LangGraph |
|---|---|---|
| Complexité | Code court, mais comportement difficile à prévoir et à tester | Un graphe explicite de 3 nœuds, chaque étape est testable |
| Coût | 2,2 appels LLM par question, jusqu'à 5 | 1,3 appel en moyenne, au plus 2 |
| Performances | 3 fois plus lent sur CPU | Le plus rapide, plus juste sur le choix d'outil |
| Fidélité | Perd les citations, peut reformuler les chiffres | Transmet la réponse du RAG telle quelle |
| Besoins du projet | Utile pour des tâches ouvertes, rares ici | Adapté à un périmètre fermé d'outils métier |

## 6. Décision

**Architecture retenue : Router avec LangGraph.** LangChain sert seulement
pour l'appel au modèle (`ChatOllama`) et la sortie structurée.

### Corrections appliquées au Router (16/12/2026)

1. Admission : la consigne du routeur envoie « quel bac pour entrer en ... »
   vers `conditions_admission` (cas A2), et précise aussi les créneaux, la
   réservation d'un créneau numéroté et la préinscription.
2. Questions mixtes : le routeur renvoie toujours un `second_outil`
   (« aucun » s'il n'y a qu'une question). Le Backend exécute au plus
   2 outils différents, avec les mêmes contrôles, et assemble les réponses.
   Un champ facultatif ne suffisait pas : le modèle 4B l'oubliait.

Vérification (données figées, CPU) sur les cas visés et les cas sensibles
(A1, A2, M1, D1, R1, R2, R3, P1, P2, O3) :

| Critère | ReAct LangChain | Router corrigé |
|---|---|---|
| Outil correct | 9/10 | **10/10** |
| Arguments corrects | 9/10 | **10/10** |
| Issue correcte | 10/10 | **10/10** |
| Citations du RAG gardées | 0/1 | **1/1** |
| Latence moyenne | 108,5 s | **52,8 s** |
| Appels LLM par question | 2,2 | **1,4** |

Reste à faire côté contenu : ajouter aux documents publiés la politique de
réduction pour paiement anticipé (cas D3).

## 7. Partage des responsabilités

### Ce que décide l'agent (LLM)

- Comprendre la question et choisir l'outil (ou « aucun » si hors sujet).
- Extraire les arguments : formation, intérêts, informations de
  préinscription, créneau.
- Demander une précision quand une information manque.
- Rédiger une phrase à partir des données du catalogue, sans ajouter de
  chiffre, de devise ou de nom.

### Ce que fait le Backend

- Vérifier le rôle de l'utilisateur pour chaque outil (rendez-vous et
  écritures réservés au candidat connecté).
- Appliquer la configuration : outils activés et nombre maximal d'appels.
- Valider les arguments et ne servir que les données publiées et valides
  (formations, conditions, tarifs).
- Appeler le RAG et renvoyer sa réponse sans modification, avec ses sources.
- Produire les messages fixes : refus, information non publiée, aucune source.
- Préparer un récapitulatif avant toute écriture, sans rien enregistrer.
- Tracer chaque appel d'outil (outil, arguments, statut).

### Les validations humaines

- Le candidat confirme le récapitulatif avant l'enregistrement d'une
  préinscription ou d'une réservation d'entretien.
- L'administrateur choisit les outils activés et la limite d'appels.
- Le responsable académique garde les décisions d'admission et
  d'équivalence ; l'agent informe et oriente, il ne décide jamais.
- Le personnel publie les documents et le catalogue que l'agent utilise.

## 8. Limites

- Une seule répétition par cas, sur CPU : les latences seront plus faibles
  avec un GPU.
- 27 cas couvrent les besoins principaux, pas toutes les formulations.
- Le banc simule les écritures ; l'intégration devra être testée avec les
  vraies routes de préinscription (SA-74) et de rendez-vous (SA-75).