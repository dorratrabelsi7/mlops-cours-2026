# Calibration des alertes — modèle v8

200 fenêtres tirées avec remise de `test.csv` (200 demandes). Part des
fenêtres en alerte : fausses alertes pour le trafic normal, détections sinon.

| Trafic | Demandes | PSI > 0.1 | PSI > 0.2 | PSI > 0.25 | Performance dégradée | Coût moyen |
|---|---|---|---|---|---|---|
| normal | 100 | 58.0% | 9.5% | 4.0% | 0.0% | 0.549 |
| normal | 300 | 14.5% | 0.0% | 0.0% | 0.5% | 0.545 |
| normal | 1000 | 0.0% | 0.0% | 0.0% | 0.0% | 0.542 |
| crédit × 2,5 | 100 | 100.0% | 98.5% | 92.5% | 5.0% | 0.598 |
| crédit × 2,5 | 300 | 100.0% | 91.0% | 72.5% | 9.0% | 0.600 |
| crédit × 2,5 | 1000 | 100.0% | 96.0% | 51.0% | 16.0% | 0.596 |
| crédit × 10 (erreur d'unité) | 100 | 100.0% | 100.0% | 100.0% | 37.5% | 0.643 |
| crédit × 10 (erreur d'unité) | 300 | 100.0% | 100.0% | 100.0% | 79.0% | 0.643 |
| crédit × 10 (erreur d'unité) | 1000 | 100.0% | 100.0% | 100.0% | 99.5% | 0.645 |

Coût de référence : 0.540 par demande.
