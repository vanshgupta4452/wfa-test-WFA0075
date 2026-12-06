import json
from pathlib import Path

from b3.run import main

ROOT = Path(__file__).resolve().parents[1]


def args(out):
    return [
        "--data", str(ROOT / "data"),
        "--out", str(out),
        "--policy-dir", str(ROOT / "docs" / "policy"),
    ]


def test_default_run_is_rules_only_and_removes_stale_advisories(tmp_path):
    (tmp_path / "advisories.jsonl").write_text("stale\n", encoding="utf-8")
    (tmp_path / "advisory_summary.md").write_text("stale\n", encoding="utf-8")
    assert main(args(tmp_path)) == 0
    assert (tmp_path / "decisions.csv").exists()
    assert (tmp_path / "summary.md").exists()
    assert not (tmp_path / "advisories.jsonl").exists()
    assert not (tmp_path / "advisory_summary.md").exists()


def test_mock_advisory_run_keeps_decisions_identical(tmp_path):
    plain = tmp_path / "plain"
    advisory = tmp_path / "advisory"
    assert main(args(plain)) == 0
    assert main(args(advisory) + ["--llm", "mock"]) == 0
    assert (plain / "decisions.csv").read_text(encoding="utf-8") == (
        advisory / "decisions.csv"
    ).read_text(encoding="utf-8")
    assert (plain / "summary.md").read_text(encoding="utf-8") == (
        advisory / "summary.md"
    ).read_text(encoding="utf-8")
    records = [
        json.loads(line)
        for line in (advisory / "advisories.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(records) == 30
    assert all(record["provider"] == "mock" for record in records)
    assert all("gates" not in record for record in records)
    assert (advisory / "advisory_summary.md").exists()


def test_unexpected_advisory_error_falls_back_per_row(tmp_path, monkeypatch):
    from b3 import run as run_module

    class ExplodingBuilder:
        def __init__(self, retriever, llm):
            pass

        def build(self, result):
            raise RuntimeError("boom")

    monkeypatch.setattr(run_module, "AdvisoryBuilder", ExplodingBuilder)
    assert main(args(tmp_path) + ["--llm", "mock"]) == 0
    records = [
        json.loads(line)
        for line in (tmp_path / "advisories.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(records) == 30
    assert all(record["fallback_used"] for record in records)
    assert all(record["provider"] == "template" for record in records)


def test_openai_without_key_falls_back_to_rules_only(tmp_path, monkeypatch):
    monkeypatch.delenv("B3_LLM_API_KEY", raising=False)
    monkeypatch.delenv("B3_LLM_MODEL", raising=False)
    assert main(args(tmp_path) + ["--llm", "openai"]) == 0
    assert (tmp_path / "decisions.csv").exists()
    records = [
        json.loads(line)
        for line in (tmp_path / "advisories.jsonl").read_text(encoding="utf-8").splitlines()
    ]
    assert len(records) == 30
    assert all(record["provider"] == "template" and record["fallback_used"] for record in records)
