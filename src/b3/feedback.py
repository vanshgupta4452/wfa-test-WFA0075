from .models import CheckResult, RuleResult

GATE_TEXT = {
    "G1": "We could not open your GitHub repository without login. Check the link and make the repository public.",
    "G2": "We could not find your reference code in the repository name or on README line 1.",
    "G3": "The video is not anonymously viewable. Share it so anyone with the link can open it.",
    "G5": "The repository contains a file or value that looks like a secret. Remove it and rotate the credential.",
}


def draft_feedback(result: CheckResult) -> str:
    if result.verdict == "SUPERSEDED":
        return ""
    if result.verdict == "NEEDS_HUMAN":
        notes = [f"{r.rule}: {r.evidence}" for r in result.rules if r.status == "HUMAN"]
        return f"Reviewer check needed for {result.submission_id} ({result.reference_code or 'code unavailable'}): " + "; ".join(notes)
    if result.verdict == "LATE":
        return f"Reviewer: submission {result.submission_id} was recorded after the deadline. Verify the form timestamp before contacting the applicant."
    if result.verdict == "COMPLETE":
        return f"Acknowledgement draft for {result.reference_code}: we received your submission and completed the automated checks. A person must review this message before it is sent."
    failed_by_gate: dict[str, list[str]] = {}
    for rule in result.rules:
        if rule.gate in GATE_TEXT and rule.status == "FAIL":
            failed_by_gate.setdefault(rule.gate, []).append(rule.evidence)
    bullets = [
        f"- {GATE_TEXT[gate]} Evidence: {'; '.join(evidence)}"
        for gate, evidence in failed_by_gate.items()
    ]
    return (
        f"Hello,\n\nWe checked submission {result.reference_code}.\n"
        + "\n".join(bullets)
        + "\n\nPlease review these items. This draft requires human approval before sending."
    )


def build_result_draft(result: CheckResult) -> CheckResult:
    result.draft = draft_feedback(result)
    return result
