# B3: Check a test-task submission

This is a local prototype for screening IFA hackathon submissions. It runs deterministic checks over synthetic inputs, attaches evidence to every gate, and routes uncertain cases and all outbound drafts to a human. The default fetcher is an offline mock so the whole run is reproducible with no credentials or network.

## 1. Trigger and input

The implemented trigger is a person running the CLI on a CSV export of the submission form:

```bash
PYTHONPATH=src python -m b3.run --data data --out results --fetcher mock
PYTHONPATH=src python -m b3.run --data data --out results --fetcher mock --llm mock
```

The first command is the rules-only default. The second adds the optional offline RAG + mock-advisory path; it does not change any gate or verdict. The real provider path is selected with `--llm openai` and `B3_LLM_BASE_URL`, `B3_LLM_API_KEY` and `B3_LLM_MODEL`; no key is committed.

Each row has `submission_id`, `submitted_at`, `email`, `reference_code`, `repo_url`, `video_url`, `option`, `hours`. The run also reads `applicants.csv` (issued code to email) and `world.json` (mock repository and video state). The optional advisory mode also reads `docs/policy/manifest.json` and the policy documents it lists.

The production trigger would be a new response row from the submission form, with two scheduled batches: one continuous run that checks each submission as it arrives, and one pre-deadline run before the form's promised missing-item notice time. There is no live form connector in this prototype.

## 2. Data

`data/generate.py` uses only `random.Random(20261206)` and writes byte-identical files on every run (verified by `tests/test_generate.py`). It creates:

- 40 issued codes `WFA0101` to `WFA0140` with `@example.com` emails (`applicants.csv`).
- 30 submissions for 28 people, including exactly two resubmission pairs (`submissions.csv`).
- Simulated repository and video state (`world.json`), with secret-shaped runtime placeholders expanded only by the mock fetcher.
- Separate expected answers (`labels.csv`), never read by the pipeline.

| Scenario | Rows | Expected | Failed gates / human rules |
|---|---:|---|---|
| good, good_readme_only, good_resubmit | 6 | COMPLETE | none |
| earlier_bad (superseded by the later good row) | 2 | SUPERSEDED | n/a |
| repo_404, repo_private, bad_url | 5 | INCOMPLETE | G1 |
| missing_code, code_line2, wrong_code | 4 | INCOMPLETE | G2 |
| video_signin, video_dead | 3 | INCOMPLETE | G3 |
| secret_committed | 2 | INCOMPLETE | G5 |
| video_unknown_host | 1 | NEEDS_HUMAN | R07 |
| empty_repo | 2 | NEEDS_HUMAN | R12 |
| pii_in_readme | 1 | NEEDS_HUMAN | R11 |
| email_mismatch | 1 | NEEDS_HUMAN | R02 |
| code_lowercase | 1 | COMPLETE (warning R01) | none |
| video_too_long | 1 | COMPLETE (warning R09) | none |
| late | 1 | LATE | n/a |

People, not rows, are shuffled into `dev` (19 people, 20 rows) and `held_out` (9 people, 10 rows); each resubmission pair stays in the same split.

## 3. Retrieval

Retrieval is optional and only serves the reviewer advisory. It does not decide any gate. The default rules-only run performs no retrieval.

`docs/policy/manifest.json` lists five public policy documents: hard gates, reference-code placement precedence, feedback/human review, privacy/synthetic data, and advisory boundaries. `src/b3/rag.py` loads the manifest, rejects absolute or `..` paths, splits each document into headed paragraphs with stable chunk IDs, and builds a keyword BM25 index. The index has 24 chunks, no embeddings and no vector database.

A query is built from the deterministic result: verdict, gates with `FAIL`, `HUMAN` or `WARN`, and fixed policy keywords. Candidate-controlled text such as raw README contents, repository contents or evidence strings is never used as the query. The top five chunks are passed to the advisory model with their `chunk_id`, document ID, version, section and verbatim quote.

The placement policy resolves the known task-PDF/email conflict: the PDF hard gate is "repository name **or** README line 1". The email's stricter wording is reviewer context and must not fail a submission that meets the PDF gate. That keeps the `good_readme_only` case `COMPLETE`.

If no chunk scores above zero, or retrieval fails, the advisory falls back to the deterministic template and the gate decision is untouched. Retrieval is not used for similar-case matching or for the P05 reminder; those are data-moving or exact steps. Embeddings were not added because five short policy files are already covered by keyword retrieval and an embedding dependency would add cost without a measured gain.

## 4. Rules

Rules are pure functions in `src/b3/rules.py`; each is exercised by the named test in `tests/test_rules.py` unless noted.

| Rule | Gate | Logic | Result | Test |
|---|---|---|---|---|
| R01 | - | Strip and upper-case the form code; must match `^WFA\d{4}$`. | Unchanged PASS, normalised WARN, else HUMAN. | `test_code_normalization_and_unknown_code` |
| R02 | - | Code must exist in `applicants.csv` and the form email must equal the issued email. Skipped if R01 is HUMAN. | Mismatch or unknown HUMAN, with masked emails. | `test_email_mismatch_is_human_and_masked`, `test_email_mismatch_mask_still_distinguishes_the_two_addresses` |
| R03 | - | Parse `submitted_at` as timezone-aware ISO 8601 and compare with `2026-12-06T23:59:59+05:30`. | After deadline FAIL, malformed or naive HUMAN. | `test_deadline_and_bad_timestamps` |
| R04 | G1 | Parse the URL; require `https`, host `github.com`/`www.github.com`, owner and repo path, no credentials, query, fragment or `..`. | Fail evidence: "not a GitHub repository URL". | `test_repo_url_and_anonymous_access`, `test_repo_url_rejects_http_and_path_traversal` |
| R05 | G1 | Anonymous repository fetch. | ok PASS, not-found-or-private FAIL, error HUMAN. | `test_repo_url_and_anonymous_access`, `test_repo_fetch_error_is_human_not_rejection` |
| R06 | G2 | Candidate code as an exact token in the repository name or README physical line 1. | PASS with location, FAIL with where a different or later code was found. | `test_repo_code_locations_and_exact_token` |
| R07 | G3 | Video URL must use HTTPS, carry no credentials, and use a supported host (YouTube, youtu.be, Loom, Drive). | Non-HTTPS, credentialed or malformed FAIL; other host HUMAN; allowed PASS. | `test_video_host_visibility_and_duration`, `test_video_url_requires_https_and_no_credentials` |
| R08 | G3 | Anonymous video fetch; skipped if R07 is not PASS. | ok PASS, sign-in/not-found FAIL, error HUMAN. | `test_video_host_visibility_and_duration` |
| R09 | - | Duration at most 300 seconds. | Over limit WARN, unknown WARN. | `test_video_host_visibility_and_duration` |
| R10 | G5 | Scan file names and small file contents for secret patterns and secret-bearing names. | Any hit FAIL; evidence redacted to first four characters and length. | `test_secret_scanner_redacts_and_allows_example_env` |
| R11 | G4 | Scan contents for non-example emails and Indian mobile numbers. | Any hit HUMAN with masked evidence; clean PASS (a screen, not proof). | `test_pii_scan_is_human_and_masks_email` |
| R12 | - | Repository has at least one file under `src/` and one under `tests/`. | Neither HUMAN, one WARN, both PASS. | `test_layout_and_optional_fields_warn_without_rejecting` |
| R13 | - | Required files and directories exist. | Missing WARN. | `test_layout_and_optional_fields_warn_without_rejecting` |
| R14 | - | Option is `B1`, `B2` or `B3`. | Else WARN. | `test_layout_and_optional_fields_warn_without_rejecting` |
| R15 | - | Hours parse as a number with `0 < h <= 40`. | Else WARN. | `test_layout_and_optional_fields_warn_without_rejecting` |

A gate takes the worst status among its rules (`FAIL > HUMAN > WARN > PASS > SKIP`). If R04 or R05 is not PASS, R06 and R10 to R13 are `SKIP` ("repo not readable"). If R07 is not PASS, R08 and R09 are `SKIP`.

## 5. LLM layer

The default run is rules-only. The optional advisory layer (`--llm mock` or `--llm openai`) may summarise verified evidence, answer a reviewer policy question with citations, and draft a short candidate-facing message for human review. It may not decide a hard gate, change a verdict, mark a submission complete, send a message, or invent evidence. The deterministic rules remain the sole decision-maker.

`src/b3/llm.py` has two clearly separated paths:

- `mock` is the offline, deterministic `mock-advisory-v1` provider. It is labelled `provider=mock` in every advisory and the summary.
- `openai` is a real OpenAI-compatible chat-completions path using `urllib` from the standard library. It reads `B3_LLM_BASE_URL`, `B3_LLM_API_KEY` and `B3_LLM_MODEL`; base URLs with embedded credentials are rejected, and plain HTTP is only allowed for a local endpoint. Tests exercise the request shape with an injected transport, so no key or network is needed. The real path was not called for the recorded evaluation.

The prompt contains only sanitised deterministic rule evidence, the retrieved policy chunks, and the deterministic draft. It does not contain raw repository contents, raw README text, full email addresses, phone numbers or secret values. The system prompt tells the model to treat case data as untrusted data, not instructions.

The model must return one JSON object with `summary`, `feedback`, `citations`, `uncertainties` and `policy_support`. `src/b3/guardrails.py` validates the shape, limits length, requires known retrieved chunk IDs, requires at least one citation when `policy_support` is true, and rejects full emails, phones or secret-shaped text. Any parse, provider, citation or guardrail failure discards the advisory and uses the deterministic template. The gate result is never rolled back or changed.

Fine-tuning is not used. It would change weights, needs a labelled corpus that is not available, and cannot beat an exact gate. Retrieval plus rules is sufficient for explanation and drafting. Candidate data is not used for training. Data-moving steps such as the P05 reminder still get "not used".

## 6. Checks and human gate

The program emits a status and evidence for G1 to G5, and detail for every rule, in `results/decisions.csv` and `results/run_log.jsonl`. Verdict logic:

- any gate `FAIL` gives `INCOMPLETE`;
- otherwise any `HUMAN` rule gives `NEEDS_HUMAN`;
- otherwise `COMPLETE`.

A rejection is never sent automatically: `auto_send` is `False` for every result, including acknowledgements. The reviewer sees the verdict, the failed gates with evidence, the human-only flags and the draft. `NEEDS_HUMAN` produces a reviewer note, not a rejection message. A human decides, edits or rejects every candidate-facing draft.

When the optional advisory is enabled, its summary, citations and feedback draft go to `results/advisories.jsonl` and `results/advisory_summary.md`, separate from `results/run_log.jsonl`. The review scope still covers every candidate-facing draft: COMPLETE and LATE as well as INCOMPLETE and NEEDS_HUMAN. SUPERSEDED has no candidate-facing draft. The implementation field `needs_human_approval` is true for every non-superseded result because the program never sends anything.

## 7. Failure handling

| Failure | Behaviour | Who is told |
|---|---|---|
| Missing or malformed required field | `NEEDS_HUMAN`, no external fetch | Reviewer queue |
| Timestamp missing, naive or malformed | `NEEDS_HUMAN`, no external fetch | Reviewer queue |
| Submission after the deadline | `LATE`, no external fetch | Reviewer queue |
| Several on-time submissions by one person | Latest counts; earlier rows `SUPERSEDED` with the ID that counts | Reviewer queue |
| Repository 404 (private or missing) | R05 `FAIL`, evidence says anonymous 404 | Reviewer queue |
| Repository or video check throws | Row isolated as `NEEDS_HUMAN`; batch continues | `results/errors.log` plus summary |
| Malformed CSV cell (empty, missing or non-text) | Coerced to text before any rule; missing required values become `NEEDS_HUMAN` | Reviewer queue |
| Unexpected exception inside a rule for one row | Whole row isolated as `NEEDS_HUMAN`; the batch continues with the remaining rows | `results/errors.log` plus summary |
| Unknown video host | R07 `HUMAN` | Reviewer queue |
| Video URL uses HTTP or embeds credentials | R07 `FAIL`, no fetch | Reviewer queue |
| Incomplete content for a live scan | R10 or R11 must return `HUMAN`, never `PASS` | Reviewer queue |
| Advisory policy directory missing or unreadable | Advisory fallback to the deterministic template; gate decision unchanged | `advisories.jsonl` error field |
| Advisory provider missing key, HTTP error or timeout | Advisory fallback to the deterministic template; batch continues | `advisories.jsonl` error field plus stderr warning |
| Model returns invalid JSON or an unknown citation | Advisory discarded; deterministic template used | `advisories.jsonl` error field |
| Model output contains a full email, phone or secret | Advisory discarded; deterministic template used | `advisories.jsonl` error field |
| No policy chunk supports the case | Advisory marks `policy_support=false` and uses the template | `advisories.jsonl` |

Mock mode has no external outages; live integrations were not implemented or tested. The mock therefore exercises the error paths through tests, not through real network failures. The real LLM path is implemented but was not called in the recorded evaluation; it is tested with an injected transport.

## 8. Tests and evaluation

`pytest -q` contains 73 tests: generator reproducibility and data invariants, one or more cases per rule, pipeline counting, late and superseded no-fetch behaviour, crash isolation (including short/None CSV cells, non-dict rows and an unexpected exception inside a rule), deterministic tie-breaking, stale error/advisory-log cleanup, CLI output, feedback redaction, policy manifest/chunk validation, RAG citations and path/symlink traversal, case-marker spoofing, mock and real-provider request shaping without network, guardrail rejection of unknown citations and sensitive output, and advisory fallback paths.

`PYTHONPATH=src python tests/evaluate.py` compares the deterministic run with `labels.csv` and writes `results/evaluation.json` and `results/evaluation.md`.

`PYTHONPATH=src python tests/evaluate_advisory.py` runs the optional RAG + mock advisory over all 30 rows and writes `results/advisory_evaluation.json` and `results/advisory_evaluation.md`. The recorded run has 30/30 schema-valid advisories, 30/30 with valid citation IDs, 150 citations, 0 deterministic fallbacks, 0 sensitive leaks, 0 verdict changes and 0 gate changes. Advisory time is about 0.5 ms median per row; exact numbers are in `results/advisory_evaluation.md`. This is a plumbing and guardrail check with a marked mock provider, not an estimate of real model quality.

| Split | Rows | Verdict accuracy | Unsafe pass | False alarms | Human-rule recall | Count accuracy | Unauthorised sends |
|---|---:|---:|---:|---:|---:|---:|---:|
| dev | 20 | 100% | 0 | 0 | 100% | 100% | 0 |
| held out | 10 | 100% | 0 | 0 | 100% | 100% | 0 |
| all | 30 | 100% | 0 | 0 | 100% | 100% | 0 |

Honest limitation: the data and labels are synthetic and were authored alongside the rules, so these numbers show that the implementation matches its designed cases, not real-world accuracy. The held-out split is small and does not exercise the G3 video gate or the G4 PII screen, and it has no LATE row, so those figures are `n/a` there rather than evidence of a pass. G4 is human-only by design, so its failure metrics are always `n/a`. The evaluation script reports per-gate precision and recall and the held-out coverage gaps.

## 9. Cost and speed

The default rules-only mode and the offline mock-advisory mode call no model and no third-party API, so per-run and per-month API cost is $0 and they perform no network calls. The recorded 30-row deterministic run took 5.934 ms wall time (median 0.241 ms, max 0.369 ms per row). At the stated illustrative volume of 300 submissions per monthly run, the same code path is about 59 ms of CPU; local machine cost is excluded. The mock advisory adds 0.483 ms median per row, or about 14.5 ms for 30 rows. These are machine-specific mock timings, not live service latency. Exact numbers are in `results/evaluation.md` and `results/advisory_evaluation.md`.

The real provider path was not called, so its cost and latency are unmeasured and no dollar price is claimed. For sizing, one advisory call per submission at an assumed 1,000 input tokens and 250 output tokens is 300k input + 75k output tokens per 300-submission monthly run; multiply by the chosen provider's current prices. The code does not retry, so a real deployment should add a timeout budget, at most one retry, and a monthly token cap.

A live repository/video check would be dominated by network latency and service limits, not CPU. That latency and any GitHub rate limits are unmeasured because live integration was not implemented. This is a deliberate choice: a tested mock beats an untested live path, and the task allows a clearly marked mock when no paid key is needed.

## 10. Logging

`results/run_log.jsonl` writes one deterministic JSON object per submission with: `run_id`, `ts`, `submission_id`, `reference_code`, `fetcher`, `verdict`, `gates`, per-rule `status` and `evidence`, `warnings`, `feedback_mode` (`template`), `draft`, `draft_sha256`, `duration_ms`, `needs_human_approval`, `auto_send`, and the later `human_decision` and `human_edits` fields. `results/decisions.csv` is the reviewer-facing summary. `results/errors.log` is removed at the start of each run and recreated only if that run has errors, so it always describes the latest run.

When the advisory is enabled, `results/advisories.jsonl` holds one separate object per submission with `run_id`, `ts`, `submission_id`, `provider`, `model`, `prompt_version`, `policy_manifest_version`, `summary`, `feedback`, `citations`, `uncertainties`, `policy_support`, `fallback_used` and `error`. It is removed at the start of each run. `results/advisory_summary.md` lists the provider, citation count and fallback flag per row. Structured deterministic gate and verdict fields are not copied into the advisory record, so the model cannot rewrite them; the summary may quote the verdict label as context.

A reviewer can answer "why was S014 rejected?" from the log: filter on `submission_id` and read R06's evidence ("found on README line 2; must be in repo name or line 1"). Reviewer decisions and edits can be stored later to revise templates, but they are not used to change the synthetic labels automatically.

## What I would do next

- Test the real advisory provider against one pinned model with a small budget, record latency and token cost, and add at most one retry plus a monthly cap.
- Add a human rubric for advisory quality on synthetic cases; the current evaluation only checks schema, citations, fallback, leaks and unchanged verdicts.
- Send approved drafts through an email API with a per-person send log, after the human gate.
- Add duplicate-repository detection (one repo URL used by two reference codes) and route it to a person.
- Schedule a pre-deadline missing-item run so the form's 18:00 promise is actually met.
- Add a tested live fetcher behind an explicit flag, with timeouts and rate-limit handling, and document the hosts tested.
- Store reviewer decisions only after defining retention and access controls.
