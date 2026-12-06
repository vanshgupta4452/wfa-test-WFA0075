from dataclasses import dataclass, field
from typing import Any


def normalise_row(row) -> dict[str, str]:
    """Coerce every key/value to text so malformed CSV cells cannot crash a rule."""
    if not isinstance(row, dict):
        return {}
    return {str(key): "" if value is None else str(value) for key, value in row.items()}


@dataclass
class RepoInfo:
    status: str
    name: str = ""
    readme_lines: list[str] = field(default_factory=list)
    files: list[str] = field(default_factory=list)
    contents: dict[str, str] = field(default_factory=dict)
    detail: str = ""

    @property
    def readme_first_line(self) -> str:
        if not self.readme_lines:
            return ""
        return self.readme_lines[0].lstrip("\ufeff").rstrip("\r\n")


@dataclass
class VideoInfo:
    status: str
    duration_s: int | None = None
    detail: str = ""


@dataclass
class RuleResult:
    rule: str
    gate: str = "-"
    status: str = "PASS"
    evidence: str = ""


@dataclass
class CheckResult:
    submission_id: str
    reference_code: str
    verdict: str
    gates: dict[str, str] = field(default_factory=dict)
    rules: list[RuleResult] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)
    counted: bool = True
    needs_human_approval: bool = True
    auto_send: bool = False
    draft: str = ""
    duration_ms: float = 0.0
    metadata: dict[str, Any] = field(default_factory=dict)


@dataclass
class Advisory:
    submission_id: str
    provider: str
    model: str
    prompt_version: str
    summary: str
    feedback: str
    citations: list[dict[str, str]] = field(default_factory=list)
    uncertainties: list[str] = field(default_factory=list)
    policy_support: bool = False
    fallback_used: bool = False
    error: str = ""
    policy_manifest_version: str = "unknown"
