# Synthetic data and privacy policy

## Synthetic data only

The fixtures are generated synthetic submissions. No real applicant data is used. Names, emails and phone numbers are fake examples. The mock fetcher does not call GitHub or any video host.

## Model boundary

Only deterministic rule evidence and public policy passages are sent to an optional advisory model. Raw repository contents, raw README text, full email addresses, phone numbers and secret values are not sent. Evidence is masked and sanitised before any prompt is built.

## No training

Candidate data is not used to fine-tune a model. The optional model is a stateless advisory call. The deterministic rules remain the decision-maker.

## Logging

Logs are local JSONL files. Model advisories are stored separately from rule decisions. Do not commit real credentials or personal data.
