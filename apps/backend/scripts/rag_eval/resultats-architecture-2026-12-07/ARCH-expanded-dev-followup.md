# Architectures, expanded-dev-followup

| Variante | MRR | Hit@5 | Recall@5 | nDCG@5 | ΔMRR contre A1 (IC 95 %) | Hit@5 langues prioritaires | appels embedding / question | recherche ms p50 |
|---|---|---|---|---|---|---|---|---|
| A1 vecteur seul | 0.582 (0.476-0.686) | 0.792 | 0.764 | 0.494 | +0.000 (+0.000, +0.000) | 0.562 (n=16) | 1.0 | 7.9 |
| A2 hybride w=0.1 | 0.580 (0.476-0.689) | 0.774 | 0.745 | 0.488 | -0.002 (-0.049, +0.046) | 0.500 (n=16) | 1.0 | 8.4 |
| A2 hybride w=0.25 | 0.608 (0.499-0.720) | 0.755 | 0.726 | 0.500 | +0.026 (-0.045, +0.095) | 0.500 (n=16) | 1.0 | 8.1 |
| A2 hybride w=0.5 | 0.621 (0.511-0.732) | 0.755 | 0.717 | 0.481 | +0.039 (-0.043, +0.120) | 0.625 (n=16) | 1.0 | 8.2 |
| A2 hybride w=1.0 | 0.648 (0.532-0.758) | 0.755 | 0.708 | 0.480 | +0.066 (-0.028, +0.158) | 0.688 (n=16) | 1.0 | 10.7 |
| A3a rerank titre | 0.712 (0.599-0.819) | 0.811 | 0.755 | 0.586 | +0.130 (+0.051, +0.214) | 0.562 (n=16) | 9.6 | 11.9 |
| A4 historique mélange 0.3 | 0.595 (0.489-0.698) | 0.792 | 0.764 | 0.494 | +0.013 (-0.023, +0.060) | 0.562 (n=16) | 1.3 | 11.5 |
| A4 historique préfixe | 0.547 (0.440-0.650) | 0.755 | 0.726 | 0.449 | -0.035 (-0.113, +0.036) | 0.562 (n=16) | 1.0 | 11.1 |
| A5 adaptatif (w=0.25) | 0.604 (0.497-0.713) | 0.774 | 0.745 | 0.487 | +0.022 (-0.025, +0.078) | 0.500 (n=16) | 1.3 | 11.3 |
| A3a+b titre puis rerank LLM | 0.539 (0.433-0.647) | 0.811 | 0.755 | 0.501 | -0.043 (-0.140, +0.052) | 0.562 (n=16) | 9.6 | 11.8 |
| A4 historique condensation LLM | 0.602 (0.499-0.701) | 0.811 | 0.783 | 0.505 | +0.020 (-0.038, +0.075) | 0.625 (n=16) | 1.0 | 12.2 |

**Exposition (top 5)** : archivé / passage piégé

- A1 vecteur seul: archivé 0/61, piégé 5/61
- A2 hybride w=0.1: archivé 0/61, piégé 5/61
- A2 hybride w=0.25: archivé 0/61, piégé 5/61
- A2 hybride w=0.5: archivé 0/61, piégé 5/61
- A2 hybride w=1.0: archivé 0/61, piégé 5/61
- A3a rerank titre: archivé 0/61, piégé 5/61
- A4 historique mélange 0.3: archivé 0/61, piégé 5/61
- A4 historique préfixe: archivé 0/61, piégé 5/61
- A5 adaptatif (w=0.25): archivé 0/61, piégé 5/61
- A3a+b titre puis rerank LLM: archivé 0/61, piégé 5/61
- A4 historique condensation LLM: archivé 0/61, piégé 5/61