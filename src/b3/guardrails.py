import re

from .rules import EMAIL_RE, GENERIC, PHONE_RE, SECRET_PATTERNS, mask_email

MAX_FEEDBACK_CHARS = 1200
MAX_SUMMARY_CHARS = 800
CASE_MARKER_RE = re.compile(r"CASE_DATA_(?:BEGIN|END)")


class GuardrailError(ValueError):
    pass


def _replace_secret(match: re.Match) -> str:
    return "[redacted secret]"


def _replace_generic(match: re.Match) -> str:
    value = match.group(2)
    low = value.lower()
    if any(word in low for word in ("your", "example", "xxx", "changeme", "placeholder", "dummy", "sample", "replace")):
        return match.group(0)
    return f"{match.group(1)}=[redacted]"


def sanitise_text(text: str, max_chars: int = 1500, collapse: bool = True) -> str:
    text = str(text or "")
    for _, pattern in SECRET_PATTERNS:
        text = pattern.sub(_replace_secret, text)
    text = GENERIC.sub(_replace_generic, text)
    text = EMAIL_RE.sub(lambda match: mask_email(match.group(0)), text)
    text = PHONE_RE.sub(lambda match: f"[phone ending {match.group(0)[-4:]}]", text)
    if collapse:
        text = " ".join(text.split())
    else:
        text = "\n".join(" ".join(line.split()) for line in text.splitlines()).strip()
    return text[:max_chars]


def sensitive_findings(text: str) -> list[str]:
    findings: list[str] = []
    for name, pattern in SECRET_PATTERNS:
        if pattern.search(text):
            findings.append(name)
    if GENERIC.search(text):
        findings.append("generic_credential")
    if EMAIL_RE.search(text):
        findings.append("email")
    if PHONE_RE.search(text):
        findings.append("phone")
    return findings


def _text_list(value, field: str, limit: int) -> list[str]:
    if value is None:
        return []
    if not isinstance(value, list) or not all(isinstance(item, str) for item in value):
        raise GuardrailError(f"{field} must be a list of strings")
    if len(value) > limit:
        raise GuardrailError(f"{field} has too many items")
    return [item.strip()[:300] for item in value if item.strip()]


def validate_advisory(data, allowed_citation_ids: set[str]) -> dict:
    if not isinstance(data, dict):
        raise GuardrailError("advisory must be a JSON object")
    summary = data.get("summary")
    feedback = data.get("feedback", "")
    citations = data.get("citations", [])
    uncertainties = data.get("uncertainties", [])
    policy_support = data.get("policy_support", False)
    if not isinstance(summary, str) or not summary.strip():
        raise GuardrailError("summary must be a non-empty string")
    if not isinstance(feedback, str):
        raise GuardrailError("feedback must be a string")
    if not isinstance(citations, list) or not all(isinstance(item, str) for item in citations):
        raise GuardrailError("citations must be a list of chunk IDs")
    if not isinstance(policy_support, bool):
        raise GuardrailError("policy_support must be a boolean")
    summary = CASE_MARKER_RE.sub("[marker]", " ".join(summary.split()))[:MAX_SUMMARY_CHARS]
    feedback = CASE_MARKER_RE.sub("[marker]", feedback.strip())[:MAX_FEEDBACK_CHARS]
    uncertainties = [
        CASE_MARKER_RE.sub("[marker]", item) for item in _text_list(uncertainties, "uncertainties", 5)
    ]
    unknown = set(citations) - allowed_citation_ids
    if unknown:
        raise GuardrailError("advisory cites unknown policy chunks: " + ", ".join(sorted(unknown)))
    if policy_support and not citations:
        raise GuardrailError("a policy-supported advisory must cite at least one retrieved chunk")
    for field, value in (("summary", summary), ("feedback", feedback), ("uncertainties", " ".join(uncertainties))):
        findings = sensitive_findings(value)
        if findings:
            raise GuardrailError(f"{field} contains sensitive text: {', '.join(findings)}")
    return {
        "summary": summary,
        "feedback": feedback,
        "citations": citations,
        "uncertainties": uncertainties,
        "policy_support": policy_support,
    }
