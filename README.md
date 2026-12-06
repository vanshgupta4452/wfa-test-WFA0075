WFA0075 — IFA Workflow Automation test task (Option B3: submission checker)

# B3 submission checker

This project checks a CSV batch of test-task submissions against the IFA hard gates. The default fetcher is an offline mock backed by reproducible synthetic data. Every decision includes gate statuses and evidence; candidate-facing drafts wait for human approval and are never sent.

## Run locally

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python data/generate.py
PYTHONPATH=src python -m b3.run --fetcher mock
pytest -q
PYTHONPATH=src python tests/evaluate.py
```

The project uses Python 3.10+ and needs no API key or network access in mock mode. `data/generate.py` rebuilds all fixture CSV/JSON files with seed `20261206`. The mock does not verify real GitHub or video URLs.

## Results

| Split | Rows | Verdict accuracy | Unsafe pass | False alarms | Human-rule recall | Count accuracy | Auto-sends |
|---|---:|---:|---:|---:|---:|---:|---:|
| dev | 20 | 100% | 0 | 0 | 100% | 100% | 0 |
| held out | 10 | 100% | 0 | 0 | 100% | 100% | 0 |
| all | 30 | 100% | 0 | 0 | 100% | 100% | 0 |

These are regression results on 30 synthetic cases authored alongside the rules. They show that the implementation matches its designed labels; they do not estimate real-world accuracy. The held-out split has no G3 gate-failure or LATE examples, so those figures are `n/a` there rather than evidence of a pass. See [`results/evaluation.md`](results/evaluation.md) for the recorded run and limits.

## Decisions and human review

- **G1:** repository link is valid and anonymously readable. A private repo and a missing repo both appear as an anonymous 404.
- **G2:** the candidate's exact reference code is in the repository name or physical README line 1.
- **G3:** an HTTPS, credential-free link to a supported video host opens anonymously. HTTP or credentialed links fail; unknown hosts go to a person.
- **G4:** an email/mobile scan flags possible personal data for human judgment. A clean scan is only a screen, not proof that all content is synthetic.
- **G5:** secret-shaped values and secret-bearing filenames fail, with evidence redacted.

No LLM or retrieval model is used: these checks are exact lookups and deterministic rules, and templates explain the result. Fine-tuning is not proposed because a labelled corpus is unavailable and exact rules already decide the gate; retrieval plus rules is sufficient. Data-moving steps such as reminders would also be marked "not used". Every candidate-facing draft is held for review. Nothing is sent by the program.

## Part A status

`touchpoints.csv` lists every touchpoint from first seeing the role to the test task arriving: the LinkedIn post, the reference-code email, the registration form, the WhatsApp group, the application-confirmation email, the test-task email and the submission form. `touchpoints.md` records the deliberate reference-code inconsistency and the remaining defects. A few exact open/join times were not in the captured evidence and are recorded with their known time bound rather than invented; replace them with the exact source timestamps before final submission.

## Repository map

- `STEP_SPEC.md`: the ten design layers.
- `data/`: generator, synthetic submissions, mock external state, and separate expected labels.
- `src/b3/`: rules, mock fetcher, pipeline, feedback templates, logging and CLI.
- `tests/`: unit tests and held-out fixture evaluation.
- `docs/flow.md`: pipeline diagram.
- `results/`: sample decisions, summary and evaluation output.

## AI assistance

An AI coding assistant (OpenCode) helped scaffold the implementation, tests and documentation from a specification, and helped format Part A from the applicant's captured evidence. The applicant reviewed the code, supplied the real touchpoint facts and remains responsible for every line; AI use is disclosed on the submission form.
