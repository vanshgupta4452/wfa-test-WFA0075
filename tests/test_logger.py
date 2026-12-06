import json

from b3.logger import JsonlLogger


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
