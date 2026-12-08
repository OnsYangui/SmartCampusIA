# Fusion frontend avec `origin/develop` (PR n° 8) : comparaison avant décision

> Certains fichiers cités ici ne sont pas versionnés : voir [artefacts non versionnés](artefacts-non-versionnes.md).

Aucun fichier modifié. Local = `develop` (9a16d34) ; distant = `origin/develop` (88be66e, d866272), tel que connu au dernier `git fetch`.

## Conflits (essai `git merge-tree`) : 3 fichiers
`app/dashboard/page.tsx`, `app/documents/page.tsx`, `components/staff-shell.tsx`.

## Sécurité et fonctions
- Contrôle d'accès identique : mêmes `RequireRole` sur le tableau de bord et les documents ; mêmes appels `apiFetch`.
- Page Documents : **même logique** (ajout, modification, version, retrait, recherche, onglets). Seuls changent les couleurs et la façon d'afficher le titre.

| Point | Local | Distant |
|---|---|---|
| Couleurs de la page Documents | Jetons sémantiques (suit le thème, conforme à CLAUDE.md) | `slate`, `indigo`, `white` en dur |
| API de `StaffShell` | `title`, `description`, `actions` ; le cadre rend le `<main>` | `children` seul ; chaque page rend son `<main>` |
| Menu « Entretiens » (`interview_manager`) | Présent | Absent (la page `/entretiens` existe) |
| Menu du thème | Présent | Absent |
| Petit écran | Barre haute avec déconnexion | **Aucun bouton de déconnexion** (bloc `hidden md:flex`) |
| Marque | Logo NAU | Composant `Brand` |
| Tableau de bord | `staff-dashboard.tsx` (419 lignes) : formations par établissement, base de l'assistant, derniers documents | `dashboard-view.tsx` (197 lignes) : indicateurs, **accès rapides** (Documents, Assistant, Catalogue), documents récents ; « Conversations » sans valeur |

## Proposition préparée (non appliquée)
| Fichier | Résolution |
|---|---|
| `app/dashboard/page.tsx`, `app/documents/page.tsx`, `components/staff-shell.tsx` | Version locale (`ours`) |
| `components/staff-dashboard.tsx` | Version locale **+ section « Accès rapides »** : `docs/fusion-frontend-proposition.patch` (vérifié : types, lint, build) |
| `components/dashboard-view.tsx` (ajouté par la PR) | Supprimé, car plus importé ; à confirmer avec son auteur |

La déconnexion sur petit écran vient de notre version (la PR n'en a pas) : elle est conservée.

Après accord : `git merge --no-commit origin/develop`, `git checkout --ours` sur les 3 fichiers, `git apply docs/fusion-frontend-proposition.patch`, puis `npm run lint && npm run typecheck && npm test && npm run build`, et vérification dans un navigateur pour les trois rôles, en grand et petit écran.

Attention : l'arbre de travail contient des modifications non commitées ; les commiter avant la fusion.

**Rien n'est fusionné sans accord.**
