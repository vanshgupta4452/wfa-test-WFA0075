WFA0075 — IFA Workflow Automation test task (Option B3: submission checker)

# B3 submission checker

This project checks a CSV batch of test-task submissions against the IFA hard gates. The default fetcher is an offline mock backed by reproducible synthetic data. Every decision includes gate statuses and evidence; candidate-facing drafts wait for human approval and are never sent.

The gates are deterministic. An optional LLM + RAG advisory mode can summarise evidence and draft feedback for a human, but it is off by default, cites local policy passages, and cannot change a gate or verdict.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python data/generate.py
PYTHONPATH=src python -m b3.run --fetcher mock
PYTHONPATH=src python -m b3.run --fetcher mock --llm mock
pytest -q
PYTHONPATH=src python tests/evaluate.py
PYTHONPATH=src python tests/evaluate_advisory.py
```

The project uses Python 3.10+ and needs no API key or network access in either rules-only or `--llm mock` mode. `data/generate.py` rebuilds all fixture CSV/JSON files with seed `20261206`. The mock does not verify real GitHub or video URLs. `--llm openai` selects the real OpenAI-compatible path and reads `B3_LLM_BASE_URL`, `B3_LLM_API_KEY` and `B3_LLM_MODEL`; see [`.env.example`](.env.example). No key is committed.

## Results

| Split | Rows | Verdict accuracy | Unsafe pass | False alarms | Human-rule recall | Count accuracy | Auto-sends |
|---|---:|---:|---:|---:|---:|---:|---:|
| dev | 20 | 100% | 0 | 0 | 100% | 100% | 0 |
| held out | 10 | 100% | 0 | 0 | 100% | 100% | 0 |
| all | 30 | 100% | 0 | 0 | 100% | 100% | 0 |

These are regression results on 30 synthetic cases authored alongside the rules. They show that the implementation matches its designed labels; they do not estimate real-world accuracy. The held-out split has no G3 gate-failure or LATE examples, so those figures are `n/a` there rather than evidence of a pass. See [`results/evaluation.md`](results/evaluation.md) for the recorded run and limits.

The optional advisory check has 30/30 schema-valid advisories, 30/30 with valid citation IDs, 150 citations, 0 deterministic fallbacks, 0 sensitive leaks, 0 verdict changes and 0 gate changes, with about 0.5 ms median advisory time per row. It uses the clearly labelled mock provider, so it checks plumbing and guardrails, not real model quality. See [`results/advisory_evaluation.md`](results/advisory_evaluation.md).

## Decisions and human review

- **G1:** repository link is valid and anonymously readable. A private repo and a missing repo both appear as an anonymous 404.
- **G2:** the candidate's exact reference code is in the repository name or physical README line 1.
- **G3:** an HTTPS, credential-free link to a supported video host opens anonymously. HTTP or credentialed links fail; unknown hosts go to a person.
- **G4:** an email/mobile scan flags possible personal data for human judgment. A clean scan is only a screen, not proof that all content is synthetic.
- **G5:** secret-shaped values and secret-bearing filenames fail, with evidence redacted.

The gates are exact lookups and deterministic rules, and templates explain the result. The optional advisory layer is not allowed to decide a gate, change a verdict, mark a submission complete, send a message, or invent evidence. Fine-tuning is not used because a labelled corpus is unavailable and exact rules already decide the gate; retrieval plus rules is sufficient for explanation and drafting. Data-moving steps such as reminders remain "not used". Every candidate-facing draft, including COMPLETE and LATE, is held for review. Nothing is sent by the program.

## Optional LLM + RAG advisory

- `--llm mock` is an offline, deterministic `mock-advisory-v1` provider. Every record labels it as mock. It is what the recorded advisory evaluation uses.
- `--llm openai` is a real OpenAI-compatible chat-completions path using `urllib` from the standard library. It reads `B3_LLM_BASE_URL`, `B3_LLM_API_KEY` and `B3_LLM_MODEL`. Base URLs with embedded credentials are rejected, and plain HTTP is only allowed for a local endpoint. Tests exercise the request shape with an injected transport; the real path was not called for the recorded run.
- Retrieval uses five public policy documents under [`docs/policy/`](docs/policy/) listed by `manifest.json`. A keyword BM25 index builds stable chunk IDs; the top five chunks are passed to the model as citations. No embeddings or vector database are used.
- The placement policy records that the task PDF's "repo name **or** README line 1" governs G2. The stricter email wording is reviewer context and does not fail `good_readme_only`.
- The prompt contains only sanitised rule evidence, retrieved public policy passages and the deterministic draft. Raw repository contents, raw README text, full emails, phones and secrets are excluded.
- The model must return JSON with `summary`, `feedback`, `citations`, `uncertainties` and `policy_support`. Guardrails reject unknown citations, a policy claim without a citation, and sensitive text. Any failure falls back to the deterministic template.
- Advisories are logged separately in `results/advisories.jsonl`; `results/decisions.csv`, gate statuses and verdicts are unchanged. `results/advisory_summary.md` is written only when advisory mode is enabled. A recorded mock run is in [`results/advisory_example/`](results/advisory_example/).

## Part A status

`touchpoints.csv` lists every touchpoint from first seeing the role to the test task arriving: the LinkedIn post, the reference-code email, the registration form, the WhatsApp group, the application-confirmation email, the test-task email and the submission form. `touchpoints.md` records the deliberate reference-code inconsistency and the remaining defects. A few exact open/join times were not in the captured evidence and are recorded with their known time bound rather than invented; replace them with the exact source timestamps before final submission.

## Repository map

- `STEP_SPEC.md`: the ten design layers.
- `data/`: generator, synthetic submissions, mock external state, and separate expected labels.
- `docs/policy/`: manifest and five public policy documents used by optional RAG.
- `src/b3/`: rules, mock fetcher, pipeline, feedback templates, optional RAG/advisory/guardrails, logging and CLI.
- `tests/`: unit tests, deterministic evaluation and optional advisory evaluation.
- `docs/flow.md`: pipeline diagram.
- `results/`: sample decisions, summary, deterministic evaluation and advisory evaluation output.

## AI assistance

Claude, Codex and OpenCode all assisted with this project, including planning, implementation, tests and documentation. The applicant supplied and checked the touchpoint evidence, reviewed the code and remains responsible for every line. The optional advisory provider is off by default; recorded runs use the marked mock. AI assistance is disclosed on the submission form.
