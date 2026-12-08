# Informations officielles à obtenir de l'IIT et de l'ISB

Tant qu'elles manquent, l'assistant le dit et renvoie vers l'établissement. Rien ne doit être
saisi sans source, ni publié sans validation.

**Mise à jour (voir `verite-sources.md`) :** les contacts, les prérequis des mastères et les frais des programmes IIT figurent sur les sites ; ils manquaient à cause de l'extraction. Restent à obtenir : les enregistrements vérifiés au catalogue, les frais ISB, l'arbitrage sur le cycle préparatoire (5800 DT contre 556 DT/9 mois) et le sens de « /9 mois ».

Champs communs à chaque information : établissement, année universitaire, source (URL ou
référence du document signé), date de vérification, responsable de la validation, période de
validité, statut (brouillon / publié / archivé).

| Priorité | Information | Champs à fournir | Source à demander | Structure |
| --- | --- | --- | --- | --- |
| 1 | Frais | formation, libellé (inscription, scolarité, autre), montant, devise, échéancier | grille tarifaire signée (scolarité) | `program_fees`, lue par l'assistant une fois la ligne publiée ; remplacer les lignes « DÉMO FICTIVE » |
| 2 | Conditions d'admission | formation, sections de bac, moyenne minimale, diplômes admis, procédure | direction des études | colonnes `programs.admission_*` : 4 formations renseignées |
| 3 | Pièces à fournir | formation, pièce, obligatoire ou non, format, cas des étrangers | scolarité | nouvelle table `program_documents` (aujourd'hui : architecture seule, en page web) |
| 4 | Mastères | intitulé, durée, conditions | direction des études | type « mastère » disponible (migration 0015) ; aucune formation saisie |
| 5 | Contacts | service, téléphone, courriel, adresse, horaires | administration | nouvelle table `institution_contacts` |
| 6 | Calendrier | événement, dates de début et de fin | administration | `admission_campaigns` existe pour les candidatures |
| 7 | Bourses | nom exact, critères, taux, échéance | direction | page actuelle incomplète : liste de mots sans critères |
| 8 | Vie étudiante | internat, bibliothèque, transport, restauration | administration | pages web officielles |

Les deux nouvelles tables sont une proposition : aucune n'est créée.

## À corriger dans les sources

- Ne pas publier « INTERNATIONAL - Copy » ni « Droit privé old ».
