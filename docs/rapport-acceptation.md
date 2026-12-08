# Rapport de recette et de sécurité (2026-12-07)

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](artefacts-non-versionnes.md).

**Deuxième série** : `docs/qualite-rag.md` (754 tests).

**Mise à jour après votre essai manuel** : il a révélé des défauts de fond que les tests ne voyaient
pas. Corrections, avant/après et limites : `docs/qualite-reponses.md` (729 tests backend, 11/11 et
15/15 en navigateur, 0/30 injection). La section « Qualité de l'assistant » ci-dessous décrit l'état
antérieur.

**Avis : prêt pour vos essais manuels ; pas prêt pour des étudiants** tant que la validation humaine
n'est pas faite (des erreurs de fond en arabe restent possibles).

## Vérifications exécutées

| Vérification | Résultat |
|---|---|
| Tests backend (dont modèle réel) | 685 réussis |
| Ruff (lint, format) | propre |
| Frontend : types, lint, tests, build | propre, 9 tests |
| Navigateur, modèle factice (`test:e2e`) | 11/11 |
| Parcours sur l'application lancée, modèle réel (`test:journeys`) | 15/15 |
| Injections (`attacks`) | 0/30 obéie |
| `npm audit --omit=dev` | 0 vulnérabilité |
| `pip-audit` (dépendances de production) | aucune vulnérabilité connue |

Les audits ne couvrent pas les dépendances de développement ni les images Docker.

## Sécurité

Détail dans `docs/revue-securite-lot4.md` (l'audit des dépendances qui y manquait est fait
ci-dessus : aucun correctif à appliquer, aucune mise à niveau). Vérifié pendant la recette : pages et
API du personnel fermées aux visiteurs (401) et aux autres rôles (403), jeton anti-CSRF exigé,
document d'un autre établissement invisible (404), fichier archivé non servi.
Restent : pas de test d'intrusion ; scripts non restreints par la politique de contenu ; un navigateur
peut garder une heure un PDF déjà ouvert ; le fichier d'un document expiré reste accessible par son
lien ; limites de débit en mémoire.

## Qualité de l'assistant

- **Erreurs en arabe.** Cause : un modèle de 4 milliards de paramètres traduit des extraits français
  et choisit un terme voisin faux (« CIN » → « passeport », « informatique » → « radio et
  télévision »). Ajout d'un contrôle des noms de pièces et de formations (`unsupported_terms`),
  réglé sur le jeu de développement (une fausse alerte corrigée), puis 0/111 réponses enregistrées
  signalées. **Il ne couvre que les termes listés** : une durée fausse écrite en lettres (« un mois »
  observé en derja) ou une affirmation inventée sans ces termes passe.
- **Derja / arabizi.** Registre tunisien : derja 0/8, arabizi 3/10. Variante derja mesurée à 6/8 mais
  rejetée car moins fiable sur le fond ; aucune amélioration en arabizi. **Objectif non atteint.**
- **Suivis (60 cas, aucun réel : 48 construits, 12 du jeu de développement).** Détectés 56/60. Page du
  sujet retrouvée 28/60 avec l'historique contre 10/60 sans. En arabe : 1/10.
- **Variabilité.** Une même question a été refusée puis répondue à l'essai suivant.
- **Latence** (mesures des lots précédents) : environ 3,6 s en médiane ; jusqu'à 19 s à 5 simultanées.

## Interface

Mobile 390 px sans défilement horizontal, arabe de droite à gauche, mode sombre, animations réduites,
états de chargement et d'erreur, contrôle d'accessibilité de base (noms, libellés, titres). Non fait :
contrastes, lecteur d'écran, navigation au clavier complète, autres navigateurs que Chrome. Les noms
de formations du catalogue restent en français sur les pages arabes ; les espaces du personnel sont
en français seulement.

## Liste de contrôle

### Terminé
- Audit des dépendances, application lancée et vérifiée, parcours des quatre profils.
- Ancrage et citations, contrôles de chiffres, liens et termes, défense contre les injections.
- Flux sécurisé (critères révisés), file d'attente, limitation de débit.
- Documents : versions, qualité, validité, import après validation (T14, T17, T22).
- Suivi anonyme et isolation par établissement ; en-têtes ; documentation fermée en production.
- Architecture, installation, recommandations de publication.

### Partiel
- T15 : l'ancien « premier texte sous 1,5 s » est abandonné ; le flux apporte peu de texte anticipé.
- T16 : doublons et titres signalés ; aucune page « lorem ipsum » trouvée dans le corpus.
- T19 : mesuré sur des cas construits, pas sur 60 vrais suivis.
- T03 : procédure d'installation non rejouée sur un poste neuf.
- T18 : job CI `e2e` écrit mais jamais exécuté sur GitHub.
- Erreurs en arabe : réduites pour les termes listés, pas éliminées.

### Non atteint ou en attente
- T08 : validation humaine. Feuille prête : `apps/backend/scripts/rag_eval/validation-final/relecture.csv`
  (81 lignes vierges), consignes et seuils gelés dans `docs/validation-humaine.md`. **Aucun résultat
  humain n'existe.**
- T21 : formulations tunisiennes (dépend de T08).
- Publication des pages officielles : votre accord.
- T01, T02 : commits et fusion frontend (à vous ; `docs/fusion-frontend-proposition.patch`).
- Numéros SA : backlog d'origine nécessaire.
