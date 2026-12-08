# Évaluation par rapport aux pages collectées (2026-12-07)

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](artefacts-non-versionnes.md).

Source de vérité : le HTML brut collecté le 2026-12-06. Jeu : `apps/backend/scripts/rag_eval/
source_truth.json` (12 faits, 6 variantes de langue, extraits vérifiés dans le HTML). Rédigé par
l'assistant et utilisé pour corriger : c'est un jeu de développement, sans validation humaine.

## Cause principale : l'extraction

1. Le constructeur de pages écrit des titres et des notes dans des balises `<header>`, toutes
   ignorées : les conditions des frais disparaissaient.
2. Tout paragraphe présent sur 6 pages ou plus était supprimé : « Frais national », « Frais
   international », « Pré-requis », « Contact », « Date limite d'inscription », « Prérequis :
   Licence », « 234€/9 mois* », les téléphones et le courriel.
3. Les pages contact, devenues trop courtes, n'étaient pas construites.

Ce qui avait été signalé auparavant comme manquant (contacts, prérequis des mastères, frais en
architecture et en ingénierie) figurait sur les sites.

## Les 189 €

Cinq pages de licences IIT écrivent : « Frais national 667DT/9 mois* · Frais international
189€/9 mois* ». C'est le tarif **international**. Notes : montants indicatifs ; première année
seulement, +5 % par an ensuite ; droit d'inscription de 800 DT / 800 € en plus. La page ne dit pas
si « /9 mois » est une mensualité ou le total (une mensualité est probable, mais c'est une
déduction). Index : libellés et notes perdus. Modèle : « 189€ par mois » pour tous. Contrôle :
ne vérifiait que la présence du nombre.

## Votre conversation (13 messages)

| Message | Défaut | Origine | État |
| --- | --- | --- | --- |
| comment ça va / hamdoullah | envoyés au modèle (26 s) | routage | corrigé |
| différence IIT / ISB | ne liste que les formations | réponse construite sans les pages de présentation (`iit.tn/a-propos/`, `isb.tn/isb/`) | ouvert |
| listes de formations | quasi-doublons | pages distinctes sur les sites | à trancher par l'établissement |
| documents d'inscription | procédure ingénieur présentée sans portée ; désormais « aucune information » | pas de liste par formation ; le modèle choisit la page du formulaire | ouvert |
| combien coûte la formation | 189 €/mois | extraction, modèle, contrôle | corrigé |
| comment rejoindre l'IIT (tunisien) | traduction fautive | modèle | ouvert |
| contacter l'administration | « aucun contact » | extraction et non-publication | publication requise |

## Corrections

Extraction réparée (`build_corpus.py`) ; nouveau corpus `bench/results/corpus_v2`, original
conservé. Base de démonstration : 67 pages déjà publiées réindexées (267 fragments recalculés),
94 documents comme avant, aucune page nouvelle publiée. Frais : le bloc de chaque page est recopié
avec ses notes et leurs sources, sans modèle ; le catalogue vérifié reste prioritaire. Contacts :
lus sur les pages publiées. « par mois » exige une source qui le dise. Vocabulaire de routage.
Deux erreurs serveur ou d'affichage corrigées : une réponse de plus de 2 000 caractères échouait à
l'enregistrement ; une réponse jugée hors sujet restait affichée.

## Résultats (72 questions)

| Mesure | Avant | Après |
| --- | --- | --- |
| Couverture : faits présents dans l'index | 6/12 | 10/12 |
| Recherche : page attendue retrouvée | 28/72 | 57/72 |
| Citations : réponses citant la page attendue | 28/35 | 57/59 |
| Exactitude : fait attendu dans la réponse | 19/72 | 53/72 |

12 échecs restants portent sur les contacts généraux, non publiés. Exactitude par langue (sur 12) :
français 10, anglais 9, arabe 9, tunisien 9, arabizi 7, mixte 9. Le score est mécanique : au moins
deux réponses justes sont comptées fausses ; il ne vérifie pas que le reste de la réponse est
exact. Vu à la lecture : « 3 enveloppes » traduit « 3 cartes d'identité » en arabe, listes de
pièces incomplètes en arabizi et mixte, « quand l'IIT a-t-il ouvert » mal compris en arabizi.

824 tests backend ; 15/15 parcours ; 0/30 injections. Les 11 scénarios navigateur sont passés
avant les derniers petits correctifs. Le jeu de 80 questions n'a pas été relancé : l'effet de la
réindexation sur lui est inconnu. Captures : `preuves-sources/`.

## Audit et lacunes

- Frais : publiés pour l'IIT (programmes avec bloc), aucun montant trouvé sur les pages ISB.
- **Contradiction** : cycle préparatoire à 5800 DT sur sa page, 556 DT/9 mois sur `iit.tn/prepa/`.
- La page Génie Logiciel porte une version tronquée de la note sur la majoration.
- Pages `/test/` : liées depuis le menu principal de l'IIT, donc officielles et en ligne.
- À publier après relecture : `iit.tn/contact-3/`, `isb.tn/contact/` (pour l'IIT, adresses et
  numéros diffèrent entre le corps de page et le pied de page : à confirmer).
- À retirer : « Droit privé old » (`isb.tn/droit-prive3/`), « INTERNATIONAL - Copy ».
- Paires à confirmer avec l'ISB : « Digital Marketing » / « Marketing Digital » ; « Finance &
  Ingénierie Financière » / « Finance d'Entreprise & Ingénierie Financière ».
- Absents : listes de pièces par formation (hors architecture), calendrier, vie sur le campus.
