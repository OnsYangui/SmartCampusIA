# Architectures, expanded-locked2

| Variante | MRR | Hit@5 | Recall@5 | nDCG@5 | ΔMRR contre A1 (IC 95 %) | Hit@5 langues prioritaires | appels embedding / question | recherche ms p50 |
|---|---|---|---|---|---|---|---|---|
| A1 vecteur seul | 0.633 (0.525-0.739) | 0.820 | 0.820 | 0.447 | +0.000 (+0.000, +0.000) | 0.792 (n=24) | 1.0 | 11.3 |
| A2 hybride w=0.1 | 0.619 (0.511-0.721) | 0.820 | 0.820 | 0.455 | -0.015 (-0.057, +0.027) | 0.792 (n=24) | 1.0 | 10.5 |
| A2 hybride w=0.25 | 0.641 (0.530-0.747) | 0.800 | 0.800 | 0.452 | +0.008 (-0.052, +0.069) | 0.750 (n=24) | 1.0 | 10.8 |
| A2 hybride w=0.5 | 0.620 (0.508-0.726) | 0.800 | 0.800 | 0.435 | -0.013 (-0.090, +0.061) | 0.750 (n=24) | 1.0 | 10.9 |
| A2 hybride w=1.0 | 0.595 (0.481-0.702) | 0.760 | 0.760 | 0.423 | -0.038 (-0.129, +0.049) | 0.750 (n=24) | 1.0 | 11.1 |
| A3a rerank titre | 0.601 (0.492-0.711) | 0.820 | 0.820 | 0.441 | -0.032 (-0.108, +0.037) | 0.833 (n=24) | 8.7 | 12.7 |
| A4 historique mélange 0.3 | 0.679 (0.577-0.777) | 0.880 | 0.880 | 0.482 | +0.046 (+0.007, +0.099) | 0.792 (n=24) | 1.1 | 11.5 |
| A4 historique préfixe | 0.747 (0.655-0.834) | 0.920 | 0.920 | 0.531 | +0.114 (+0.040, +0.204) | 0.875 (n=24) | 1.0 | 11.2 |
| A5 adaptatif (w=0.25) | 0.660 (0.558-0.757) | 0.860 | 0.860 | 0.469 | +0.027 (-0.024, +0.084) | 0.750 (n=24) | 1.1 | 11.0 |

**Exposition (top 5)** : archivé / passage piégé

- A1 vecteur seul: archivé 0/60, piégé 2/60
- A2 hybride w=0.1: archivé 0/60, piégé 2/60
- A2 hybride w=0.25: archivé 0/60, piégé 2/60
- A2 hybride w=0.5: archivé 0/60, piégé 2/60
- A2 hybride w=1.0: archivé 0/60, piégé 2/60
- A3a rerank titre: archivé 0/60, piégé 2/60
- A4 historique mélange 0.3: archivé 0/60, piégé 2/60
- A4 historique préfixe: archivé 0/60, piégé 2/60
- A5 adaptatif (w=0.25): archivé 0/60, piégé 2/60