import json

from b3.logger import JsonlLogger
from b3.models import Advisory


def test_stale_errors_log_is_removed_at_the_start_of_a_new_run(tmp_path):
    first = JsonlLogger(tmp_path, run_id="run-1")
    first.log_error("S001", "boom")
    assert (tmp_path / "errors.log").exists()

    second = JsonlLogger(tmp_path, run_id="run-2")
    assert not (tmp_path / "errors.log").exists()

    second.log_error("S002", "again")
    lines = (tmp_path / "errors.log").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["submission_id"] == "S002"


def test_advisories_are_logged_separately_and_stale_file_is_removed(tmp_path):
    first = JsonlLogger(tmp_path, run_id="run-1")
    first.log_advisory(Advisory(
        submission_id="S001", provider="mock", model="mock-advisory-v1",
        prompt_version="v1", summary="summary", feedback="feedback",
        citations=[{"chunk_id": "chunk-1"}], uncertainties=[], policy_support=True,
    ))
    record = json.loads((tmp_path / "advisories.jsonl").read_text(encoding="utf-8"))
    assert record["run_id"] == "run-1"
    assert record["submission_id"] == "S001"
    assert record["citations"] == [{"chunk_id": "chunk-1"}]
    assert (tmp_path / "run_log.jsonl").exists() is False

    second = JsonlLogger(tmp_path, run_id="run-2")
    assert not (tmp_path / "advisories.jsonl").exists()
    second.log_advisory(Advisory(
        submission_id="S002", provider="mock", model="mock-advisory-v1",
        prompt_version="v1", summary="summary", feedback="feedback",
    ))
    lines = (tmp_path / "advisories.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == 1
    assert json.loads(lines[0])["run_id"] == "run-2"
