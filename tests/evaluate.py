#!/usr/bin/env python3
"""Evaluate the deterministic mock pipeline against generated fixture labels."""
import csv
import json
import statistics
import sys
import time
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "src"))
from b3.fetchers import MockFetcher
from b3.pipeline import run_batch


def read_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def ratio(num, den):
    return round(num / den, 4) if den else None


def main():
    data = ROOT / "data"
    out = ROOT / "results"
    out.mkdir(exist_ok=True)
    rows = read_rows(data / "submissions.csv")
    applicants = read_rows(data / "applicants.csv")
    labels = read_rows(data / "labels.csv")
    world = json.loads((data / "world.json").read_text(encoding="utf-8"))
    issued = {r["reference_code"]: r["email"] for r in applicants}
    start = time.perf_counter()
    results = run_batch(rows, issued, MockFetcher(world), "2026-12-06T23:59:59+05:30")
    total_ms = (time.perf_counter() - start) * 1000
    by_id = {r.submission_id: r for r in results}
    label_by_id = {r["submission_id"]: r for r in labels}
    evaluation = {}
    for split in ("dev", "held_out", "all"):
        ids = [r["submission_id"] for r in labels if split == "all" or r["split"] == split]
        if not ids:
            evaluation[split] = {"rows": 0, "note": "n/a: no examples in split"}
            continue
        correct = sum(by_id[sid].verdict == label_by_id[sid]["expected_verdict"] for sid in ids)
        unsafe = sum(by_id[sid].verdict == "COMPLETE" and label_by_id[sid]["expected_verdict"] != "COMPLETE" for sid in ids)
        false_alarm = sum(label_by_id[sid]["expected_verdict"] == "COMPLETE" and by_id[sid].verdict != "COMPLETE" for sid in ids)
        pred_count = sum(by_id[sid].counted for sid in ids)
        expected_count = sum(label_by_id[sid]["expected_counted"] == "true" for sid in ids)
        counting_correct = sum(by_id[sid].counted == (label_by_id[sid]["expected_counted"] == "true") for sid in ids)
        human_expected = 0
        human_found = 0
        for sid in ids:
            expected_rules = [x for x in label_by_id[sid]["expected_human_rules"].split(";") if x]
            found_rules = {r.rule for r in by_id[sid].rules if r.status == "HUMAN"}
            human_expected += len(expected_rules)
            human_found += len(set(expected_rules) & found_rules)
        gate_metrics = {}
        for gate in ("G1", "G2", "G3", "G4", "G5"):
            expected_positive = 0
            predicted_positive = 0
            true_positive = 0
            for sid in ids:
                expected = gate in [x for x in label_by_id[sid]["expected_failed_gates"].split(";") if x]
                predicted = by_id[sid].gates.get(gate) == "FAIL"
                expected_positive += int(expected)
                predicted_positive += int(predicted)
                true_positive += int(expected and predicted)
            gate_metrics[gate] = {
                "precision": ratio(true_positive, predicted_positive),
                "recall": ratio(true_positive, expected_positive),
                "expected_failures": expected_positive,
                "predicted_failures": predicted_positive,
            }
        split_results = [by_id[sid] for sid in ids]
        durations = [r.duration_ms for r in split_results]
        scenarios = Counter(label_by_id[sid]["scenario"] for sid in ids)
        evaluation[split] = {
            "rows": len(ids),
            "verdict_counts": dict(Counter(by_id[sid].verdict for sid in ids)),
            "scenario_counts": dict(sorted(scenarios.items())),
            "verdict_accuracy": ratio(correct, len(ids)),
            "unsafe_pass": unsafe,
            "false_alarm": false_alarm,
            "gate_fail_metrics": gate_metrics,
            "human_rule_recall": ratio(human_found, human_expected),
            "expected_human_rules": human_expected,
            "counting_accuracy": ratio(counting_correct, len(ids)),
            "counted_rows": pred_count,
            "expected_counted_rows": expected_count,
            "unauthorized_sends": sum(r.auto_send for r in split_results),
            "duration_ms_median": statistics.median(durations),
            "duration_ms_max": max(durations),
        }
    evaluation["run"] = {"rows": len(rows), "wall_ms": round(total_ms, 3)}
    mismatches = []
    for label in labels:
        result = by_id[label["submission_id"]]
        if result.verdict != label["expected_verdict"]:
            mismatches.append({
                "submission_id": result.submission_id,
                "scenario": label["scenario"],
                "expected": label["expected_verdict"],
                "actual": result.verdict,
                "evidence": [r.evidence for r in result.rules if r.status in {"FAIL", "HUMAN"}],
            })
    evaluation["mismatches"] = mismatches
    (out / "evaluation.json").write_text(json.dumps(evaluation, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    lines = [
        "# B3 mock evaluation", "",
        "These are regression results on a small synthetic fixture authored alongside the rules; they are not production accuracy estimates.", "",
        "| Split | Rows | Accuracy | Unsafe pass | False alarms | Human-rule recall | Count accuracy | Unauthorized sends |", "|---|---:|---:|---:|---:|---:|---:|---:|",
    ]
    for split in ("dev", "held_out", "all"):
        d = evaluation[split]
        if not d.get("rows"):
            lines.append(f"| {split} | 0 | n/a | n/a | n/a | n/a | n/a | n/a |")
        else:
            human_recall = f"{d['human_rule_recall']:.1%}" if d["human_rule_recall"] is not None else "n/a"
            lines.append(
                f"| {split} | {d['rows']} | {d['verdict_accuracy']:.1%} | {d['unsafe_pass']} | {d['false_alarm']} | "
                f"{human_recall} | "
                f"{d['counting_accuracy']:.1%} | {d['unauthorized_sends']} |"
            )
    lines += ["", f"Mock pipeline wall time: {evaluation['run']['wall_ms']:.3f} ms.", ""]

    held = evaluation["held_out"]
    if held.get("rows"):
        missing_gates = [g for g, m in held["gate_fail_metrics"].items()
                         if g != "G4" and m["expected_failures"] == 0]
        missing_verdicts = [v for v in ("COMPLETE", "INCOMPLETE", "NEEDS_HUMAN", "LATE", "SUPERSEDED")
                            if held["verdict_counts"].get(v, 0) == 0]
        coverage = "Held-out coverage note: "
        notes = []
        if missing_gates:
            notes.append("no failure examples for " + ", ".join(missing_gates))
        if missing_verdicts:
            notes.append("no examples of " + ", ".join(missing_verdicts))
        if notes:
            coverage += "; ".join(notes) + ". Those figures are `n/a`, not a pass."
        else:
            coverage += "every failure gate and verdict has at least one example."
        coverage += " G4 is human-only by design, so its failure metrics are always `n/a`."
        lines += [coverage, ""]

    lines += ["## Gate metrics (all rows)", "", "| Gate | Expected failures | Predicted failures | Precision | Recall |", "|---|---:|---:|---:|---:|"]
    for gate, m in evaluation["all"]["gate_fail_metrics"].items():
        precision = f"{m['precision']:.1%}" if m["precision"] is not None else "n/a"
        recall = f"{m['recall']:.1%}" if m["recall"] is not None else "n/a"
        lines.append(f"| {gate} | {m['expected_failures']} | {m['predicted_failures']} | {precision} | {recall} |")

    lines += ["", "## Mismatches", ""]
    if mismatches:
        for m in mismatches:
            lines.append(f"- {m['submission_id']} ({m['scenario']}): expected {m['expected']}, got {m['actual']}; evidence: {m['evidence']}")
    else:
        lines.append("No verdict mismatches.")
    lines += [
        "",
        "## Timing",
        "",
        f"All 30 rows ran in {evaluation['run']['wall_ms']:.3f} ms of mock wall time "
        f"(median {evaluation['all']['duration_ms_median']:.3f} ms, max {evaluation['all']['duration_ms_max']:.3f} ms per row). "
        "Live network checks would add external latency.",
        "",
    ]
    (out / "evaluation.md").write_text("\n".join(lines), encoding="utf-8")
    print(f"Evaluated {len(rows)} submissions; wrote results/evaluation.json and results/evaluation.md")
    return 1 if mismatches else 0


if __name__ == "__main__":
    raise SystemExit(main())
