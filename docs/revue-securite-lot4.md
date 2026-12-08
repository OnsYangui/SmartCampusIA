# Revue de sécurité (T23) — 2026-12-07, par lecture du code et tests

## Corrigé dans ce lot

| Constat | Correction |
|---|---|
| Compteurs de l'assistant visibles par tout responsable, tous établissements confondus | Chaque trace porte l'établissement (documents cités, sinon code nommé dans la question, sinon aucun) ; un responsable ne voit que les siennes |
| Aucun en-tête de protection | Pages : `next.config.ts` ; API : `app/api/security_headers.py` (nosniff, anti-intégration en cadre, referrer) |
| `/docs` et `/openapi.json` publics quel que soit l'environnement | Fermés si `ENVIRONMENT=production` |

## Relu sans défaut trouvé

- Cookies du personnel : HttpOnly, SameSite=Lax, Secure hors développement ; jeton de
  rafraîchissement limité à `/auth` ; jeton CSRF exigé sur les requêtes qui modifient.
- Fichiers cités : réservés à un visiteur avec session, versions indexées de documents actifs.
- Envoi de fichiers : taille bornée, signature PDF vérifiée, nom généré par le serveur.
- Catalogue et documents : portée par établissement vérifiée dans les services.
- Base : le rôle applicatif ne peut pas supprimer les messages.

## Non fait ou limites

- **Audit des dépendances non exécuté** (refusé par l'outil d'exécution). À lancer :
  `cd apps/frontend && npm audit --omit=dev` et, depuis `apps/backend`,
  `uv export --no-dev --no-hashes --no-emit-project -o req.txt && uvx pip-audit -r req.txt`.
  Le critère T23 « aucun défaut élevé ouvert » ne peut donc pas être déclaré atteint.
- La politique de contenu ne restreint pas les scripts (il faudrait un nonce par requête).
- Limites de débit et file de génération en mémoire : un seul processus backend.
- Pas de test d'intrusion ni de relecture par une seconde personne.
