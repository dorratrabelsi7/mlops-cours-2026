# Calibration des alertes — modèle v7

200 fenêtres tirées avec remise de `test.csv` (200 demandes). Part des
fenêtres en alerte : fausses alertes pour le trafic normal, détections sinon.

| Trafic | Demandes | PSI > 0.1 | PSI > 0.15 | PSI > 0.2 | PSI > 0.25 | Performance dégradée | Coût moyen |
|---|---|---|---|---|---|---|---|
| normal | 100 | 62.5% | 29.5% | 14.5% | 6.0% | 1.5% | 0.538 |
| normal | 300 | 3.5% | 0.0% | 0.0% | 0.0% | 0.5% | 0.531 |
| normal | 1000 | 0.0% | 0.0% | 0.0% | 0.0% | 0.0% | 0.528 |
| crédit × 2,5 | 100 | 95.5% | 84.5% | 63.0% | 37.5% | 2.5% | 0.565 |
| crédit × 2,5 | 300 | 99.0% | 88.5% | 48.5% | 19.0% | 1.0% | 0.561 |
| crédit × 2,5 | 1000 | 100.0% | 79.0% | 14.5% | 0.0% | 3.0% | 0.556 |
| crédit × 10 (erreur d'unité) | 100 | 100.0% | 100.0% | 100.0% | 100.0% | 25.5% | 0.637 |
| crédit × 10 (erreur d'unité) | 300 | 100.0% | 100.0% | 100.0% | 100.0% | 70.5% | 0.643 |
| crédit × 10 (erreur d'unité) | 1000 | 100.0% | 100.0% | 100.0% | 100.0% | 100.0% | 0.638 |

Coût de référence : 0.525 par demande.
