# B3 mock evaluation

These are regression results on a small synthetic fixture authored alongside the rules; they are not production accuracy estimates.

| Split | Rows | Accuracy | Unsafe pass | False alarms | Human-rule recall | Count accuracy | Unauthorized sends |
|---|---:|---:|---:|---:|---:|---:|---:|
| dev | 20 | 100.0% | 0 | 0 | 100.0% | 100.0% | 0 |
| held_out | 10 | 100.0% | 0 | 0 | 100.0% | 100.0% | 0 |
| all | 30 | 100.0% | 0 | 0 | 100.0% | 100.0% | 0 |

Mock pipeline wall time: 6.644 ms.

## Mismatches

No verdict mismatches.

## Gate metrics

Per-split precision and recall are in `evaluation.json`; `null` means the split has no positive examples or predictions.
