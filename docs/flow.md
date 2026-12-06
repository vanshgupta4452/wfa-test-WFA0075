# B3 submission-check flow

```mermaid
flowchart TD
    A[CLI reads submission CSV] --> B[Validate required fields and timestamp]
    B -->|Timestamp after deadline| L[LATE; no fetch]
    B -->|Malformed required input| H[NEEDS_HUMAN; no fetch]
    B -->|Valid and on time| C{Latest on-time row for person?}
    C -->|No| S[SUPERSEDED]
    C -->|Yes| D[Mock fetch repository and video]
    D --> E[Evaluate R01-R15 and collect evidence]
    E --> F{Any hard gate FAIL?}
    F -->|Yes| I[INCOMPLETE]
    F -->|No| G{Any rule needs human judgment?}
    G -->|Yes| N[NEEDS_HUMAN]
    G -->|No| K[COMPLETE]
    I --> Q[Human review queue]
    N --> Q
    H --> Q
    L --> Q
    K --> Q
    S --> O[Record superseded; no draft]
    E -. optional --llm mock/openai .-> P[Retrieve policy chunks and build advisory]
    P --> P2{Schema, citation and guardrail checks pass?}
    P2 -->|Yes| P3[Write advisories.jsonl; gates unchanged]
    P2 -->|No| P4[Use deterministic template]
    Q --> R[Review gate evidence and draft]
    R --> X[Human approves, edits, or rejects]
    X --> Z[Append decision to run log]
```

The default run uses generated fixtures only. It never sends email or messages. The dotted advisory branch is optional; it can add a summary and draft but cannot change the deterministic gate result.
