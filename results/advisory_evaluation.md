# Optional RAG + advisory evaluation

Synthetic fixtures and a deterministic mock provider. These are plumbing and guardrail checks, not an estimate of real model quality. No real provider was called.

| Metric | Value |
|---|---:|
| Submissions | 30 |
| Advisories | 30 |
| Schema valid | 30 |
| Citation IDs valid | 30 |
| Total citations | 150 |
| Policy-supported advisories | 30 |
| Deterministic fallbacks | 0 |
| Missing feedback drafts | 0 |
| Sensitive leaks | 0 |
| Verdict changes | 0 |
| Gate changes | 0 |
| Median advisory time (ms) | 0.473 |
| Max advisory time (ms) | 0.563 |
| Mock estimated cost (USD) | 0.00 |

The mock provider is clearly labelled. The real OpenAI-compatible path is in `src/b3/llm.py` and is selected with `--llm openai` plus environment variables; it was not called in this evaluation.

The advisory is separate from the deterministic decision. `decisions.csv`, gate statuses and verdicts are identical with and without `--llm mock`.
