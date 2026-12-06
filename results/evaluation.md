# B3 mock evaluation

These are regression results on a small synthetic fixture authored alongside the rules; they are not production accuracy estimates.

| Split | Rows | Accuracy | Unsafe pass | False alarms | Human-rule recall | Count accuracy | Unauthorized sends |
|---|---:|---:|---:|---:|---:|---:|---:|
| dev | 20 | 100.0% | 0 | 0 | 100.0% | 100.0% | 0 |
| held_out | 10 | 100.0% | 0 | 0 | 100.0% | 100.0% | 0 |
| all | 30 | 100.0% | 0 | 0 | 100.0% | 100.0% | 0 |

Mock pipeline wall time: 7.508 ms.

Held-out coverage note: no failure examples for G3; no examples of LATE. Those figures are `n/a`, not a pass. G4 is human-only by design, so its failure metrics are always `n/a`.

## Gate metrics (all rows)

| Gate | Expected failures | Predicted failures | Precision | Recall |
|---|---:|---:|---:|---:|
| G1 | 5 | 5 | 100.0% | 100.0% |
| G2 | 4 | 4 | 100.0% | 100.0% |
| G3 | 3 | 3 | 100.0% | 100.0% |
| G4 | 0 | 0 | n/a | n/a |
| G5 | 2 | 2 | 100.0% | 100.0% |

## Mismatches

No verdict mismatches.

## Timing

All 30 rows ran in 7.508 ms of mock wall time (median 0.284 ms, max 0.626 ms per row). Live network checks would add external latency.
