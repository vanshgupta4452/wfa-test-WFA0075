import time
from datetime import datetime

from .feedback import build_result_draft
from .models import CheckResult, RepoInfo, RuleResult, VideoInfo, normalise_row
from .rules import aggregate_gates, evaluate_rules


def _identity(row: dict[str, str], issued: dict[str, str]) -> str:
    code = row.get("reference_code", "").strip().upper()
    if code in issued:
        return code
    email = row.get("email", "").strip().lower()
    by_email = {v.strip().lower(): k for k, v in issued.items()}
    return by_email.get(email, "email:" + email)


def _timestamp(row: dict[str, str]) -> datetime | None:
    try:
        value = datetime.fromisoformat(row.get("submitted_at", "").strip())
        return value if value.tzinfo else None
    except (ValueError, TypeError, OverflowError):
        return None


def _short_error(exc: Exception) -> str:
    return f"{type(exc).__name__}: external check failed"


def _make_simple_result(row: dict[str, str], verdict: str, evidence: str, counted: bool) -> CheckResult:
    rid = row.get("submission_id", "unknown")
    code = row.get("reference_code", "").strip().upper()
    rules = []
    if verdict == "LATE":
        rules = [RuleResult("R03", "-", "FAIL", evidence)]
    elif verdict == "SUPERSEDED":
        rules = [RuleResult("COUNT", "-", "SKIP", evidence)]
    else:
        rules = [RuleResult("INPUT", "-", "HUMAN", evidence)]
    result = CheckResult(
        submission_id=rid, reference_code=code, verdict=verdict,
        gates={gate: "SKIP" for gate in ("G1", "G2", "G3", "G4", "G5")},
        rules=rules, counted=counted, needs_human_approval=verdict != "SUPERSEDED",
        auto_send=False,
    )
    return build_result_draft(result)


def _evaluate_row(row, index, parsed, deadline_dt, counted_indexes, rows, issued, fetcher, deadline, logger) -> CheckResult:
    submission_id = row.get("submission_id", f"row-{index + 1}")
    if parsed[index] is None:
        return _make_simple_result(row, "NEEDS_HUMAN", "required timestamp is malformed or lacks timezone", True)
    if parsed[index] > deadline_dt:
        return _make_simple_result(row, "LATE", "submitted after the published deadline", False)
    if index not in counted_indexes:
        later = next((rows[j].get("submission_id", "unknown") for j in counted_indexes
                      if _identity(rows[j], issued) == _identity(row, issued)), "later submission")
        return _make_simple_result(row, "SUPERSEDED", f"superseded by {later}", False)
    required = ("submitted_at", "email", "reference_code", "repo_url", "video_url")
    missing = [key for key in required if not row.get(key, "").strip()]
    if missing:
        return _make_simple_result(row, "NEEDS_HUMAN", "missing required fields: " + ", ".join(missing), True)
    try:
        repo = fetcher.get_repo(row["repo_url"], deadline)
    except Exception as exc:
        repo = RepoInfo(status="error", detail=_short_error(exc))
        if logger:
            logger.log_error(submission_id, _short_error(exc))
    try:
        video = fetcher.get_video(row["video_url"])
    except Exception as exc:
        video = VideoInfo(status="error", detail=_short_error(exc))
        if logger:
            logger.log_error(submission_id, _short_error(exc))
    rules = evaluate_rules(row, issued, repo, video, deadline)
    gates = aggregate_gates(rules)
    if any(status == "FAIL" for status in gates.values()):
        verdict = "INCOMPLETE"
    elif any(rule.status == "HUMAN" for rule in rules):
        verdict = "NEEDS_HUMAN"
    else:
        verdict = "COMPLETE"
    result = CheckResult(
        submission_id=submission_id,
        reference_code=row.get("reference_code", "").strip().upper(),
        verdict=verdict,
        gates=gates,
        rules=rules,
        warnings=[f"{r.rule}: {r.evidence}" for r in rules if r.status == "WARN"],
        counted=True,
        needs_human_approval=True,
        auto_send=False,
    )
    return build_result_draft(result)


def run_batch(rows, issued, fetcher, deadline, logger=None) -> list[CheckResult]:
    rows = [normalise_row(row) for row in rows]
    indexed = list(enumerate(rows))
    parsed = {i: _timestamp(row) for i, row in indexed}
    deadline_dt = datetime.fromisoformat(deadline)
    on_time = {
        i for i, _ in indexed
        if parsed[i] is not None and parsed[i] <= deadline_dt
    }

    def _recency(index: int) -> tuple[datetime, str]:
        return parsed[index], rows[index].get("submission_id", "")

    latest: dict[str, int] = {}
    for i, row in indexed:
        if i not in on_time:
            continue
        key = _identity(row, issued)
        prior = latest.get(key)
        if prior is None or _recency(i) > _recency(prior):
            latest[key] = i
    counted_indexes = set(latest.values())
    results: list[CheckResult] = []
    for i, row in indexed:
        started = time.perf_counter()
        submission_id = row.get("submission_id", f"row-{i + 1}")
        try:
            result = _evaluate_row(
                row, i, parsed, deadline_dt, counted_indexes, rows, issued, fetcher, deadline, logger,
            )
        except Exception as exc:
            if logger:
                logger.log_error(submission_id, _short_error(exc))
            result = _make_simple_result(
                row, "NEEDS_HUMAN", "unexpected error while checking this row; see errors log", True,
            )
        result.duration_ms = round((time.perf_counter() - started) * 1000, 3)
        if logger:
            logger.log_result(result, type(fetcher).__name__.replace("Fetcher", "").lower())
        results.append(result)
    return results
