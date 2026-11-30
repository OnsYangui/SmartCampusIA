# Collecte des contenus institutionnels (Crawl4AI)

Outils **ponctuels de vérification**, hors de l'application : ils ne tournent ni dans le backend ni
dans le frontend. Ils ont servi à vérifier, sur les sites officiels, les contenus statiques de la
page d'accueil (établissements du groupe NAU, accréditations, contacts, logos et photos).

| Script | Rôle |
| --- | --- |
| `crawl_official_sites.py` | Visite les pages officielles (nau.tn, iit.tn, isb.tn, isa.tn, nauexecutive.com, 2i2s.tn) avec un navigateur Chromium sans interface et enregistre chaque page en Markdown, plus un rapport `report.json` (titre, logos, images, liens externes, couleurs du thème, mentions d'un mot-clé). |
| `prepare_assets.py` | Télécharge les logos et photos officiels retenus et les optimise pour le web (photos en WebP, logos recadrés en PNG) dans `apps/frontend/public/brand/`. |

Les deux scripts déclarent leurs dépendances en en-tête (PEP 723) : `uv` crée un environnement
isolé, sans toucher à celui du backend.

## Utilisation (depuis la racine du dépôt)

```powershell
uv run --with crawl4ai==0.9.6 crawl4ai-setup          # première fois : installe Chromium
uv run scripts/crawl/crawl_official_sites.py --find 2i2s
uv run scripts/crawl/prepare_assets.py --dry-run       # vérifie que chaque image répond
uv run scripts/crawl/prepare_assets.py                 # régénère public/brand/
```

Les pages et le rapport sont écrits dans `scripts/crawl/out/`, ignoré par Git.

## Démarche

1. Le crawler enregistre le texte des pages ; **rien n'est copié automatiquement** dans le code.
2. Une personne lit les pages et ne retient que ce qui y est écrit explicitement, avec sa source :
   - `apps/frontend/lib/institutions.ts` : établissements, sites, contact du groupe, réseaux sociaux,
     sources des accréditations ;
   - `apps/frontend/lib/i18n/{fr,en,ar}.ts` : descriptions et accréditations, traduites ;
   - `apps/frontend/public/brand/` : logos et photos, via `prepare_assets.py`.
3. Ce qui n'est pas confirmé est écarté. Exemple : 2I2S se présente comme membre du groupe NAU sur
   son site, mais nau.tn ne la cite pas et ses coordonnées sont fictives ; elle n'est donc pas
   affichée.

Dernière vérification : 27 novembre 2026.

## Ce que ces scripts ne font pas

- Les **formations et conditions d'admission** ne viennent pas d'ici : elles sont en base
  (`apps/backend/app/seed.py`, avec `admission_source_url` et `verified_on`) et servies par l'API.
- Aucune synchronisation automatique : si un site officiel change, il faut relancer la collecte et
  mettre à jour les fichiers à la main. La synchronisation des sources officielles pour le RAG est
  prévue par SA-14 (`official_sources`, `source_sync_runs`, `documents`), côté backend.
- Respectez les sites visités : quelques pages, une fois, sans boucle ni contournement.
