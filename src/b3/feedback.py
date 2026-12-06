from .models import CheckResult

GATE_TEXT = {
    "G1": "We could not open your GitHub repository without logging in. Please check the link and make the repository public, then test it in a private or incognito window.",
    "G2": "We could not find your reference code in the repository name or on the first line of the README. Please put it on the first line of the README.",
    "G3": "Your video link asks for a sign-in or does not open. Please share it so anyone with the link can view it (unlisted YouTube, Loom or Drive) and test it in an incognito window.",
    "G5": "The repository contains a file or value that looks like a secret. Please remove it, rotate the credential, and use .env.example with names only.",
}


def draft_feedback(result: CheckResult) -> str:
    code = result.reference_code or "your reference code"
    if result.verdict == "SUPERSEDED":
        return ""
    if result.verdict == "NEEDS_HUMAN":
        notes = [f"{r.rule}: {r.evidence}" for r in result.rules if r.status == "HUMAN"]
        return (
            f"Reviewer check needed for {result.submission_id} ({result.reference_code or 'code unavailable'}): "
            + "; ".join(notes)
            + ". Decide before any candidate-facing message is sent."
        )
    if result.verdict == "LATE":
        return (
            f"Hello,\n\nWe recorded submission {result.submission_id} after the published deadline. "
            "We are checking the form timestamp and will confirm the outcome."
        )
    if result.verdict == "COMPLETE":
        return (
            f"Hello,\n\nWe received your submission for reference code {code} and completed the automated checks. "
            "We will contact you if anything needs attention."
        )
    failed_by_gate: dict[str, list[str]] = {}
    for rule in result.rules:
        if rule.gate in GATE_TEXT and rule.status == "FAIL":
            failed_by_gate.setdefault(rule.gate, []).append(rule.evidence)
    bullets = []
    for gate, evidence in failed_by_gate.items():
        text = GATE_TEXT[gate]
        if gate == "G2":
            text = text.replace("your reference code", f"your reference code {code}")
        bullets.append(f"- {text} Evidence: {'; '.join(evidence)}")
    return (
        f"Hello,\n\nWe checked submission {code}.\n"
        + "\n".join(bullets)
        + "\n\nPlease review these items and resubmit if needed."
    )


def build_result_draft(result: CheckResult) -> CheckResult:
    result.draft = draft_feedback(result)
    return result
