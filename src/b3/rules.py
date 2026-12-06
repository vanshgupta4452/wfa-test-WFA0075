import re
from datetime import datetime
from urllib.parse import urlsplit

from .config import (
    ALLOWED_VIDEO_HOSTS, DEADLINE_ISO, FAKE_EMAIL_DOMAINS,
    MAX_VIDEO_SECONDS, REQUIRED_DIRS, REQUIRED_FILES,
)
from .models import RepoInfo, RuleResult, VideoInfo, normalise_row

SECRET_PATTERNS = [
    ("aws_access_key", re.compile(r"AKIA[0-9A-Z]{16}")),
    ("anthropic_key", re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}")),
    ("openai_style_key", re.compile(r"sk-[A-Za-z0-9]{32,}")),
    ("github_token", re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}")),
    ("private_key_block", re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----")),
]
GENERIC = re.compile(
    r"(?i)\b([A-Z0-9_]*(?:api[_-]?key|secret|token|password|passwd)[A-Z0-9_]*)"
    r"\s*[:=]\s*['\"]?([A-Za-z0-9/+_\-.]{16,})"
)
PLACEHOLDER_WORDS = ("your", "example", "xxx", "changeme", "placeholder", "dummy", "sample", "replace")
SECRET_FILENAMES = re.compile(
    r"(^|/)(\.env(\.(?!example$)[^/]+)?|id_rsa|id_ed25519|[^/]+\.pem|[^/]+\.p12)$",
    re.IGNORECASE,
)
EMAIL_RE = re.compile(r"(?i)\b[A-Z0-9._%+-]+@[A-Z0-9.-]+\.[A-Z]{2,}\b")
PHONE_RE = re.compile(r"(?<!\d)(?:\+91[\s-]?)?[6-9]\d{9}(?!\d)")
CODE_RE = re.compile(r"(?i)(?<![A-Z0-9])WFA\d{4}(?!\d)")
GATE_ORDER = ("G1", "G2", "G3", "G4", "G5")
STATUS_ORDER = {"SKIP": 0, "PASS": 1, "WARN": 2, "HUMAN": 3, "FAIL": 4}


def _result(rule: str, gate: str, status: str, evidence: str) -> RuleResult:
    return RuleResult(rule, gate, status, evidence)


def _email_domain(email: str) -> str:
    return email.rsplit("@", 1)[-1].lower() if "@" in email else ""


def _code_in(text: str, code: str) -> bool:
    return bool(re.search(r"(?i)(?<![A-Z0-9])" + re.escape(code) + r"(?![A-Z0-9])", text))


def check_secret_scan(repo: RepoInfo) -> list[str]:
    findings: list[str] = []
    for path in repo.files:
        if SECRET_FILENAMES.search(path):
            findings.append(f"{path}: secret-bearing filename")
    for path, content in repo.contents.items():
        for name, pattern in SECRET_PATTERNS:
            for match in pattern.finditer(content):
                token = match.group(0)
                findings.append(f"{path}: {name} starts '{token[:4]}…' ({len(token)} chars)")
        for match in GENERIC.finditer(content):
            value = match.group(2)
            low = value.lower()
            if any(word in low for word in PLACEHOLDER_WORDS):
                continue
            findings.append(f"{path}: generic credential '{match.group(1)}' starts '{value[:4]}…' ({len(value)} chars)")
    return findings


def _fake_email(email: str) -> bool:
    domain = _email_domain(email)
    return (
        domain in FAKE_EMAIL_DOMAINS
        or domain.endswith((".test", ".invalid", ".example"))
    )


def _repo_url_valid(url: str) -> bool:
    try:
        parsed = urlsplit(url.strip())
        if parsed.scheme.lower() != "https":
            return False
        if parsed.hostname not in {"github.com", "www.github.com"} or parsed.username or parsed.password:
            return False
        if parsed.query or parsed.fragment:
            return False
        parts = [part for part in parsed.path.split("/") if part]
        if any(part in {".", ".."} for part in parts):
            return False
        return len(parts) >= 2 and bool(parts[0]) and bool(parts[1]) and not parts[1].startswith(".")
    except (ValueError, AttributeError, TypeError):
        return False


def _video_host(url: str) -> str | None:
    try:
        p = urlsplit(url.strip())
        if p.scheme.lower() != "https":
            return None
        if not p.hostname or p.username or p.password:
            return None
        return p.hostname.lower()
    except (ValueError, AttributeError, TypeError):
        return None


def evaluate_rules(
    row: dict[str, str], issued: dict[str, str], repo: RepoInfo, video: VideoInfo,
    deadline_iso: str = DEADLINE_ISO,
) -> list[RuleResult]:
    row = normalise_row(row)
    results: list[RuleResult] = []
    raw_code = row.get("reference_code", "").strip()
    code = raw_code.upper()
    valid_code = re.fullmatch(r"WFA\d{4}", code) is not None
    if valid_code:
        results.append(_result("R01", "-", "PASS" if raw_code == code else "WARN",
                               "reference code valid" if raw_code == code else "reference code normalized to uppercase"))
    else:
        results.append(_result("R01", "-", "HUMAN", "reference code missing or malformed; verify with applicant"))

    if not valid_code:
        results.append(_result("R02", "-", "SKIP", "code cannot be safely matched"))
    elif code not in issued:
        results.append(_result("R02", "-", "HUMAN", f"{code} is not in the issued-code list"))
    else:
        submitted_email = row.get("email", "").strip().lower()
        expected_email = issued[code].strip().lower()
        if submitted_email == expected_email:
            results.append(_result("R02", "-", "PASS", f"issued code matches {mask_email(expected_email)}"))
        else:
            results.append(_result("R02", "-", "HUMAN",
                                   f"email mismatch: submitted {mask_email(submitted_email)}, issued {mask_email(expected_email)}"))

    try:
        submitted_at = datetime.fromisoformat(row.get("submitted_at", "").strip())
        deadline = datetime.fromisoformat(deadline_iso)
        if submitted_at.tzinfo is None or deadline.tzinfo is None:
            raise ValueError("timezone required")
        results.append(_result("R03", "-", "PASS" if submitted_at <= deadline else "FAIL",
                               "submitted on time" if submitted_at <= deadline else "submitted after deadline"))
    except (ValueError, TypeError, OverflowError):
        results.append(_result("R03", "-", "HUMAN", "submission timestamp missing or invalid; verify form record"))

    if _repo_url_valid(row.get("repo_url", "")):
        results.append(_result("R04", "G1", "PASS", "GitHub repository URL has owner and repository"))
    else:
        results.append(_result("R04", "G1", "FAIL", "not a GitHub repository URL"))

    if repo.status == "ok":
        results.append(_result("R05", "G1", "PASS", "repository readable without login (mock evidence)"))
    elif repo.status == "not_found_or_private":
        results.append(_result("R05", "G1", "FAIL", "HTTP 404 anonymously: private or does not exist"))
    else:
        results.append(_result("R05", "G1", "HUMAN", "repository could not be checked; service or network error"))

    repo_readable = _repo_url_valid(row.get("repo_url", "")) and repo.status == "ok"
    if not repo_readable:
        for rule, gate in (("R06", "G2"), ("R10", "G5"), ("R11", "G4"), ("R12", "-"), ("R13", "-")):
            results.append(_result(rule, gate, "SKIP", "repo not readable"))
    elif not valid_code:
        results.append(_result("R06", "G2", "HUMAN", "cannot compare repository against malformed reference code"))
    else:
        name_match = _code_in(repo.name, code)
        first_match = _code_in(repo.readme_first_line, code)
        if name_match or first_match:
            where = "repo name and README line 1" if name_match and first_match else "repo name" if name_match else "README line 1"
            results.append(_result("R06", "G2", "PASS", f"{code} found in {where}"))
        else:
            other = next((m.group(0).upper() for m in CODE_RE.finditer("\n".join(repo.readme_lines) + " " + repo.name)
                          if m.group(0).upper() != code), None)
            later_line = next((i for i, line in enumerate(repo.readme_lines[1:], start=2) if _code_in(line, code)), None)
            if other:
                evidence = f"found {other}, not candidate code {code}"
            elif later_line:
                evidence = f"{code} found on README line {later_line}; must be in repo name or line 1"
            else:
                evidence = f"{code} not found in repo name or README line 1"
            results.append(_result("R06", "G2", "FAIL", evidence))

    host = _video_host(row.get("video_url", ""))
    if host is None:
        results.append(_result("R07", "G3", "FAIL", "video URL is invalid"))
    elif host not in ALLOWED_VIDEO_HOSTS:
        results.append(_result("R07", "G3", "HUMAN", f"video host {host} is outside supported hosts"))
    else:
        results.append(_result("R07", "G3", "PASS", f"video host {host} is supported"))
    r07 = results[-1]
    if r07.status != "PASS":
        results.append(_result("R08", "G3", "SKIP", "video host not accepted for automatic check"))
        results.append(_result("R09", "-", "SKIP", "video host not accepted for automatic check"))
    elif video.status == "ok":
        results.append(_result("R08", "G3", "PASS", "video opens without login (mock evidence)"))
        if video.duration_s is None:
            results.append(_result("R09", "-", "WARN", "duration unknown; check by hand"))
        elif video.duration_s <= MAX_VIDEO_SECONDS:
            results.append(_result("R09", "-", "PASS", f"duration is {video.duration_s} seconds"))
        else:
            results.append(_result("R09", "-", "WARN", f"duration is {video.duration_s} seconds; limit is 300"))
    elif video.status in {"signin_required", "not_found"}:
        results.append(_result("R08", "G3", "FAIL", "video requires sign-in or does not exist"))
        results.append(_result("R09", "-", "SKIP", "video is not anonymously viewable"))
    else:
        results.append(_result("R08", "G3", "HUMAN", "video check failed; verify manually"))
        results.append(_result("R09", "-", "SKIP", "video duration unavailable"))

    if repo_readable:
        findings = check_secret_scan(repo)
        results.append(_result("R10", "G5", "FAIL" if findings else "PASS",
                               "; ".join(findings) if findings else "no secret patterns or secret filenames detected"))
        pii: list[str] = []
        for path, content in repo.contents.items():
            for email in EMAIL_RE.findall(content):
                if not _fake_email(email):
                    pii.append(f"{path}: non-example email {mask_email(email)}")
            for phone in PHONE_RE.findall(content):
                pii.append(f"{path}: possible Indian phone ending {phone[-4:]}")
        results.append(_result("R11", "G4", "HUMAN" if pii else "PASS",
                               "; ".join(pii) if pii else "no matching PII indicators found in scanned mock files; screen is not proof"))

        src_present = any(p.startswith("src/") and not p.endswith("/") for p in repo.files)
        tests_present = any(p.startswith("tests/") and not p.endswith("/") for p in repo.files)
        if not src_present and not tests_present:
            results.append(_result("R12", "-", "HUMAN", "no src/ or tests/ content"))
        elif not src_present or not tests_present:
            results.append(_result("R12", "-", "WARN", "one of src/ or tests/ has no files"))
        else:
            results.append(_result("R12", "-", "PASS", "src/ and tests/ contain files"))
        missing = [f for f in REQUIRED_FILES if f not in repo.files]
        missing += [d for d in REQUIRED_DIRS if not any(p.startswith(d) for p in repo.files)]
        results.append(_result("R13", "-", "WARN" if missing else "PASS",
                               "missing: " + ", ".join(missing) if missing else "required layout present"))

    option = row.get("option", "").strip().upper()
    results.append(_result("R14", "-", "PASS" if option in {"B1", "B2", "B3"} else "WARN",
                           f"option {option!r}" if option in {"B1", "B2", "B3"} else "option must be B1, B2, or B3"))
    try:
        hours = float(row.get("hours", ""))
        ok = 0 < hours <= 40
        results.append(_result("R15", "-", "PASS" if ok else "WARN",
                               f"hours recorded as {hours:g}" if ok else "hours must be greater than 0 and at most 40"))
    except (ValueError, TypeError):
        results.append(_result("R15", "-", "WARN", "hours is not a number"))
    return results


def mask_email(email: str) -> str:
    if "@" not in email:
        return "[invalid email]"
    name, domain = email.split("@", 1)
    if not name:
        return "***@" + domain
    if len(name) <= 2:
        return name[0] + "***@" + domain
    return f"{name[:2]}***{name[-1]}@{domain}"


def aggregate_gates(rules: list[RuleResult]) -> dict[str, str]:
    gates: dict[str, str] = {}
    for gate in GATE_ORDER:
        statuses = [r.status for r in rules if r.gate == gate]
        gates[gate] = max(statuses, key=lambda s: STATUS_ORDER[s]) if statuses else "SKIP"
    return gates
