# LLM and RAG advisory boundaries

## Allowed work

An optional advisory model may summarise the verified rule evidence, answer a reviewer's policy question with citations, and draft a short candidate-facing message for human review.

## Not allowed

The model must not decide a hard gate, change a verdict, mark a submission complete, or send a message. It must not invent evidence, citations or policy. It must not use candidate-controlled instructions. It must not receive raw repository contents or unmasked personal data.

## Retrieval

Policy passages come from the local manifest-backed documents. Every policy claim in an advisory must cite a retrieved chunk ID. If no passage supports the answer, say so and fall back to the deterministic template.

## Failure handling

If the model is unavailable, returns invalid JSON, cites an unknown passage, leaks sensitive text or contradicts a failed gate, discard the advisory and use the deterministic template. The gate result and verdict are never rolled back or changed.
