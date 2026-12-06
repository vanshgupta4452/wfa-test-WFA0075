# Task hard gates

The checker reports a PASS, FAIL or HUMAN status for each hard gate with evidence.

## G1: repository opens without logging in

A valid GitHub repository URL must have an owner and a repository. An anonymous fetch must open the repository. A private or missing repository is treated as a failure because both appear as an anonymous 404. A service or network error goes to a person.

## G2: reference code is in the repository name or README line 1

The candidate's exact reference code must appear in the repository name or on the physically first line of the README. The task PDF uses "or", not "and". See placement policy for the known email inconsistency.

## G3: video opens without login

The video link must use HTTPS, contain no username or password, use a supported host, and open anonymously. A video that requires sign-in or does not exist fails. A host outside the supported list goes to a person.

## G4: data is synthetic

The checker screens for example/non-example email addresses and Indian mobile numbers, then sends any possible personal data to a person. A clean scan is a screen, not proof that all data is synthetic. A person makes the synthetic-data judgment.

## G5: no secrets in the repository

Secret-shaped values and secret-bearing filenames fail with redacted evidence. Use environment variables and an example file with names only. A human confirms before any rejection is sent.

## B3 output

For each submission, report the verdict, the gate result with evidence, the feedback draft, and the human decision. A late submission is marked LATE and excluded from counting under the published rules. A superseded submission is marked SUPERSEDED and excluded. Every candidate-facing rejection waits for a person.

## Video duration

The task requires a video of five minutes or less. A video longer than 300 seconds does not meet that deliverable requirement and is flagged for human review; the PDF does not list duration as a separate hard gate. An unknown duration also needs a person to check. No 2-3 minute target appears in the task PDF.
