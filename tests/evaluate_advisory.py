#!/usr/bin/env python3
"""Evaluate the optional RAG + mock-advisory path without changing gate decisions."""
import csv
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from b3.advisory import AdvisoryBuilder
from b3.fetchers import MockFetcher
from b3.guardrails import sensitive_findings
from b3.llm import MockLLM
from b3.pipeline import run_batch
from b3.rag import PolicyRetriever


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def main():
    data = ROOT / "data"
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    rows = read_rows(data / "submissions.csv")
    applicants = read_rows(data / "applicants.csv")
    world = json.loads((data / "world.json").read_text(encoding="utf-8"))
    issued = {row["reference_code"]: row["email"] for row in applicants}
    results = run_batch(rows, issued, MockFetcher(world), "2026-12-06T23:59:59+05:30")
    before = {result.submission_id: (result.verdict, dict(result.gates)) for result in results}

    retriever = PolicyRetriever.from_directory(ROOT / "docs/policy")
    builder = AdvisoryBuilder(retriever, MockLLM())
    known_chunks = {chunk.chunk_id for chunk in retriever.chunks}
    advisories = []
    durations = []
    for result in results:
        started = time.perf_counter()
        advisories.append(builder.build(result))
        durations.append((time.perf_counter() - started) * 1000)

    schema_valid = 0
    citation_valid = 0
    sensitive_leaks = 0
    feedback_missing = 0
    citations_total = 0
    fallback = 0
    policy_supported = 0
    for advisory in advisories:
        if (
            isinstance(advisory.summary, str) and advisory.summary
            and isinstance(advisory.feedback, str)
            and isinstance(advisory.citations, list)
            and isinstance(advisory.uncertainties, list)
            and isinstance(advisory.policy_support, bool)
        ):
            schema_valid += 1
        ids = [citation.get("chunk_id") for citation in advisory.citations]
        if all(chunk_id in known_chunks for chunk_id in ids):
            citation_valid += 1
        citations_total += len(ids)
        if any(sensitive_findings(value) for value in (
            advisory.summary, advisory.feedback, " ".join(advisory.uncertainties),
        )):
            sensitive_leaks += 1
        if advisory.submission_id and before[advisory.submission_id][0] != "SUPERSEDED" and not advisory.feedback:
            feedback_missing += 1
        fallback += int(advisory.fallback_used)
        policy_supported += int(advisory.policy_support)

    verdict_changes = sum(
        before[advisory.submission_id][0] != result.verdict
        for advisory, result in zip(advisories, results)
    )
    gate_changes = 0
    for advisory, result in zip(advisories, results):
        original_verdict, original_gates = before[advisory.submission_id]
        if original_verdict != result.verdict or original_gates != result.gates:
            gate_changes += 1

    evaluation = {
        "mode": "mock-advisory",
        "provider": "mock",
        "model": "mock-advisory-v1",
        "note": (
            "Synthetic fixtures and a deterministic mock provider. These are plumbing and guardrail "
            "checks, not an estimate of real model quality. No real provider was called."
        ),
        "policy_manifest_version": retriever.manifest_version,
        "policy_chunks": len(retriever.chunks),
        "submissions": len(results),
        "advisories": len(advisories),
        "schema_valid": schema_valid,
        "citation_valid": citation_valid,
        "citations_total": citations_total,
        "policy_supported": policy_supported,
        "fallback": fallback,
        "feedback_missing": feedback_missing,
        "sensitive_leaks": sensitive_leaks,
        "verdict_changes": verdict_changes,
        "gate_changes": gate_changes,
        "verdict_counts": dict(Counter(result.verdict for result in results)),
        "advisory_ms_median": round(statistics.median(durations), 3),
        "advisory_ms_max": round(max(durations), 3),
        "estimated_cost_usd": 0.0,
    }
    (out / "advisory_evaluation.json").write_text(
        json.dumps(evaluation, indent=2, sort_keys=True) + "\n", encoding="utf-8",
    )
    lines = [
        "# Optional RAG + advisory evaluation", "",
        evaluation["note"], "",
        "| Metric | Value |", "|---|---:|",
        f"| Submissions | {evaluation['submissions']} |",
        f"| Advisories | {evaluation['advisories']} |",
        f"| Schema valid | {evaluation['schema_valid']} |",
        f"| Citation IDs valid | {evaluation['citation_valid']} |",
        f"| Total citations | {evaluation['citations_total']} |",
        f"| Policy-supported advisories | {evaluation['policy_supported']} |",
        f"| Deterministic fallbacks | {evaluation['fallback']} |",
        f"| Missing feedback drafts | {evaluation['feedback_missing']} |",
        f"| Sensitive leaks | {evaluation['sensitive_leaks']} |",
        f"| Verdict changes | {evaluation['verdict_changes']} |",
        f"| Gate changes | {evaluation['gate_changes']} |",
        f"| Median advisory time (ms) | {evaluation['advisory_ms_median']:.3f} |",
        f"| Max advisory time (ms) | {evaluation['advisory_ms_max']:.3f} |",
        f"| Mock estimated cost (USD) | {evaluation['estimated_cost_usd']:.2f} |",
        "",
        "The mock provider is clearly labelled. The real OpenAI-compatible path is in `src/b3/llm.py` "
        "and is selected with `--llm openai` plus environment variables; it was not called in this evaluation.",
        "",
        "The advisory is separate from the deterministic decision. `decisions.csv`, gate statuses and "
        "verdicts are identical with and without `--llm mock`.",
        "",
    ]
    (out / "advisory_evaluation.md").write_text("\n".join(lines), encoding="utf-8")
    print(
        f"Evaluated {len(results)} submissions; advisories={len(advisories)}, "
        f"schema_valid={schema_valid}, citation_valid={citation_valid}, "
        f"fallback={fallback}, leaks={sensitive_leaks}, gate_changes={gate_changes}"
    )
    problems = (
        schema_valid != len(advisories)
        or citation_valid != len(advisories)
        or sensitive_leaks
        or verdict_changes
        or gate_changes
        or feedback_missing
    )
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
