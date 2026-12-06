import argparse
import csv
import json
import sys
from pathlib import Path

from .fetchers import MockFetcher
from .logger import JsonlLogger
from .pipeline import run_batch


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_decisions(path: Path, results) -> None:
    fields = [
        "submission_id", "reference_code", "verdict", "gate_results", "gate_evidence",
        "failed_gates", "human_rules", "warnings", "needs_human_approval", "auto_send",
    ]
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        for result in results:
            writer.writerow({
                "submission_id": result.submission_id,
                "reference_code": result.reference_code,
                "verdict": result.verdict,
                "gate_results": ";".join(f"{g}={result.gates.get(g, 'SKIP')}" for g in ("G1", "G2", "G3", "G4", "G5")),
                "gate_evidence": " | ".join(
                    f"{gate}: " + "; ".join(f"{r.rule} {r.status}: {r.evidence}" for r in result.rules if r.gate == gate)
                    for gate in ("G1", "G2", "G3", "G4", "G5") if any(r.gate == gate for r in result.rules)
                ),
                "failed_gates": ";".join(g for g, s in result.gates.items() if s == "FAIL"),
                "human_rules": ";".join(r.rule for r in result.rules if r.status == "HUMAN"),
                "warnings": ";".join(result.warnings),
                "needs_human_approval": str(result.needs_human_approval).lower(),
                "auto_send": "false",
            })


def write_summary(path: Path, results) -> None:
    order = ("COMPLETE", "INCOMPLETE", "NEEDS_HUMAN", "LATE", "SUPERSEDED")
    counts = {verdict: sum(r.verdict == verdict for r in results) for verdict in order}
    lines = ["# B3 batch summary", "", "## Verdict counts", "", "| Verdict | Count |", "|---|---:|"]
    lines.extend(f"| {v} | {counts[v]} |" for v in order)
    lines += ["", "## Review queue", ""]
    actionable = [r for r in results if r.verdict in {"INCOMPLETE", "NEEDS_HUMAN", "LATE"}]
    if actionable:
        for result in actionable:
            evidence = next((r.evidence for r in result.rules if r.status in {"FAIL", "HUMAN"}), "review required")
            lines.append(f"- **{result.submission_id} — {result.verdict}:** {evidence}")
    else:
        lines.append("No actionable cases.")
    lines += ["", "All candidate-facing drafts require human approval; nothing is sent automatically.", ""]
    path.write_text("\n".join(lines), encoding="utf-8")


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description="Check synthetic B3 submissions")
    parser.add_argument("--data", type=Path, default=Path("data"))
    parser.add_argument("--out", type=Path, default=Path("results"))
    parser.add_argument("--fetcher", choices=("mock",), default="mock")
    args = parser.parse_args(argv)
    try:
        rows = read_csv(args.data / "submissions.csv")
        issued_rows = read_csv(args.data / "applicants.csv")
        issued = {r["reference_code"].upper(): r["email"] for r in issued_rows}
        world = json.loads((args.data / "world.json").read_text(encoding="utf-8"))
    except (OSError, ValueError, KeyError) as exc:
        parser.error(f"could not read fixture data: {exc}")
    args.out.mkdir(parents=True, exist_ok=True)
    fetcher = MockFetcher(world)
    logger = JsonlLogger(args.out)
    results = run_batch(rows, issued, fetcher, "2026-12-06T23:59:59+05:30", logger)
    write_decisions(args.out / "decisions.csv", results)
    write_summary(args.out / "summary.md", results)
    for result in results:
        print(f"{result.submission_id} {result.reference_code or '-'} {result.verdict}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
