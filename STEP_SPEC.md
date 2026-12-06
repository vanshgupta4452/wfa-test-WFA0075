# B3: Check a test-task submission

This is a local, offline prototype for screening IFA hackathon submissions. It runs deterministic checks over synthetic inputs and routes uncertain cases and all outbound drafts to a human.

## 1. Trigger and input

The implemented trigger is a person running the CLI on a CSV export of the submission form. Each row contains `submission_id`, `submitted_at`, `email`, `reference_code`, `repo_url`, `video_url`, `option`, and `hours`. The run also reads `applicants.csv` to match issued codes to synthetic emails and `world.json` as mock repository/video state. There is no live form connector.

## 2. Data

The fixed-seed generator creates 30 submissions for 28 synthetic people, 40 issued codes, simulated repository/video states, and separate labels. Scenarios cover good submissions and resubmissions, missing/private/broken repositories, reference-code errors, inaccessible/unknown/long videos, secret patterns, empty repositories, suspected PII, email mismatch and a late submission. See `data/labels.csv` for the expected result of each generated row.

## 3. Retrieval

Not used. Each check uses the submitted link, the issued-code map, or repository metadata; there are no historical examples or similarity search needs.

## 4. Rules

Rules R01–R15 are implemented in `src/b3/rules.py` and tested individually. R01–R03 check code format, code/email association and deadline. R04–R06 check GitHub URL/access and reference-code placement. R07–R09 check supported video host, anonymous access and duration. R10 scans secret patterns and filenames. R11 screens for non-example email addresses and Indian mobile numbers; hits require human judgment and are never an automatic G4 rejection. R12–R13 check repository substance/layout; R14–R15 validate option and reported hours.

G1–G5 represent repository access, reference-code placement, video access, synthetic-data screening and secret exposure. A gate takes its worst rule status (`FAIL` before `HUMAN`, then `WARN`, `PASS`, `SKIP`). HTTP 404 is documented as “private or does not exist,” since anonymous access cannot distinguish those cases. Secret and PII evidence is redacted.

## 5. LLM layer

Not used. Gate decisions are exact rule checks, and feedback only needs to explain the result. A model would add cost and risk without improving this narrow task.

## 6. Checks and human gate

The program emits a status and evidence for each G1–G5 gate in `results/decisions.csv`; detailed rule evidence is also stored in the run log. Any failed gate produces `INCOMPLETE`; uncertainty produces `NEEDS_HUMAN`; late rows are `LATE`; earlier on-time resubmissions are `SUPERSEDED`. A rejection draft is never sent automatically. All candidate-facing drafts, including acknowledgements, wait for human approval (`auto_send` is always false). G4 screening hits are referred to a person and are not treated as proof of real data.

## 7. Failure handling

Malformed required input becomes `NEEDS_HUMAN` without a fetch. A fetch exception is isolated to that row and becomes a human review case. Unknown video hosts are referred to a person. Rows after the deadline are marked `LATE` without external checks. For repeat submissions, the latest on-time row counts and earlier ones are `SUPERSEDED`. Mock mode has no external service outages; live integrations were not implemented or tested.

## 8. Tests and evaluation

`pytest -q` runs unit and pipeline tests. `PYTHONPATH=src python tests/evaluate.py` compares results against the held-out labels and writes `results/evaluation.json` and `results/evaluation.md`. On this generated fixture, verdict accuracy is 100% on dev (20 rows), held-out (10 rows), and all 30 rows; unsafe pass is 0; human-rule recall and counting accuracy are 100%; unauthorized sends are 0. These numbers validate fixture behavior only: the rules and labels were designed together, and the dataset is small.

## 9. Cost and speed

No model or third-party API is called in mock mode. On the recorded run, all 30 rows took about 4.4 ms wall-clock time on the development machine. Local machine cost is excluded. For illustration, processing 300 submissions in a monthly batch still has no per-call API expense in mock mode. Any future live integration would have separate latency and service limits and needs measurement.

## 10. Logging

`results/run_log.jsonl` records the run and submission IDs, fetcher, verdict, each rule/gate status and evidence, warnings, draft hash, timing, and human-decision fields. `results/decisions.csv` provides the reviewer-facing gate summary. Error records omit exception details that could expose sensitive input. Human decisions and edits can be recorded for later review, but are not used to change the synthetic labels automatically.

## What I would do next

- Complete the Part A log from real source messages and actions.
- Test anonymous GitHub and video checks against representative links before adding live integrations.
- Add duplicate-repository detection and a pre-deadline missing-item run.
- Store reviewer decisions only after defining retention and access controls.
