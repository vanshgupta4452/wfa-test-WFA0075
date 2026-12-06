import hashlib
import json
from dataclasses import asdict
from datetime import datetime, timezone
from pathlib import Path

from .models import CheckResult


class JsonlLogger:
    def __init__(self, output_dir: Path, run_id: str | None = None):
        self.output_dir = Path(output_dir)
        self.output_dir.mkdir(parents=True, exist_ok=True)
        self.run_id = run_id or datetime.now(timezone.utc).strftime("%Y%m%dT%H%M%SZ")
        self.log_path = self.output_dir / "run_log.jsonl"
        self.error_path = self.output_dir / "errors.log"
        self.advisory_path = self.output_dir / "advisories.jsonl"
        self.advisory_summary_path = self.output_dir / "advisory_summary.md"
        for stale in (self.error_path, self.advisory_path, self.advisory_summary_path):
            if stale.exists():
                stale.unlink()
        self._run_log_written = False
        self._error_log_written = False
        self._advisory_log_written = False

    def log_result(self, result: CheckResult, fetcher_name: str = "mock") -> None:
        record = {
            "run_id": self.run_id,
            "ts": datetime.now(timezone.utc).isoformat(),
            "submission_id": result.submission_id,
            "reference_code": result.reference_code,
            "fetcher": fetcher_name,
            "verdict": result.verdict,
            "gates": result.gates,
            "rules": [asdict(r) for r in result.rules],
            "warnings": result.warnings,
            "feedback_mode": "template",
            "draft": result.draft,
            "draft_sha256": hashlib.sha256(result.draft.encode("utf-8")).hexdigest(),
            "duration_ms": result.duration_ms,
            "needs_human_approval": result.needs_human_approval,
            "auto_send": False,
            "human_decision": None,
            "human_edits": None,
        }
        mode = "a" if self._run_log_written else "w"
        with self.log_path.open(mode, encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
        self._run_log_written = True

    def log_error(self, submission_id: str, message: str) -> None:
        safe = {"submission_id": submission_id, "error": message[:300]}
        mode = "a" if self._error_log_written else "w"
        with self.error_path.open(mode, encoding="utf-8") as handle:
            handle.write(json.dumps(safe, sort_keys=True) + "\n")
        self._error_log_written = True

    def log_advisory(self, advisory) -> None:
        record = {
            "run_id": self.run_id,
            "ts": datetime.now(timezone.utc).isoformat(),
            **asdict(advisory),
        }
        mode = "a" if self._advisory_log_written else "w"
        with self.advisory_path.open(mode, encoding="utf-8") as handle:
            handle.write(json.dumps(record, sort_keys=True) + "\n")
        self._advisory_log_written = True
