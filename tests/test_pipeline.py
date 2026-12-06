import csv
import json
import os
import subprocess
import sys
from pathlib import Path

from b3.fetchers import MockFetcher
from b3.models import RepoInfo, VideoInfo
from b3.pipeline import run_batch

ROOT = Path(__file__).resolve().parents[1]


def fixtures():
    with (ROOT / "data/submissions.csv").open(newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))
    with (ROOT / "data/applicants.csv").open(newline="", encoding="utf-8") as f:
        issued = {r["reference_code"]: r["email"] for r in csv.DictReader(f)}
    world = json.loads((ROOT / "data/world.json").read_text(encoding="utf-8"))
    return rows, issued, world


def test_all_synthetic_submissions_match_expected_labels():
    rows, issued, world = fixtures()
    results = run_batch(rows, issued, MockFetcher(world), "2026-12-06T23:59:59+05:30")
    actual = {r.submission_id: r.verdict for r in results}
    with (ROOT / "data/labels.csv").open(newline="", encoding="utf-8") as f:
        labels = list(csv.DictReader(f))
    assert len(results) == 30
    assert all(actual[row["submission_id"]] == row["expected_verdict"] for row in labels)
    assert all(not r.auto_send for r in results)


def test_late_and_superseded_rows_do_not_fetch():
    rows, issued, _ = fixtures()

    class NoFetch:
        def get_repo(self, *_):
            raise AssertionError("repo fetch must not run")
        def get_video(self, *_):
            raise AssertionError("video fetch must not run")

    results = run_batch(rows, issued, NoFetch(), "2026-12-06T23:59:59+05:30")
    assert [r.verdict for r in results].count("LATE") == 1
    assert [r.verdict for r in results].count("SUPERSEDED") == 2


def test_fetch_exception_isolated_as_human_review():
    rows, issued, _ = fixtures()
    target = next(row for row in rows if row["submission_id"] == "S001")

    class Broken:
        def get_repo(self, *_):
            raise TimeoutError("do not expose exception detail")
        def get_video(self, *_):
            return VideoInfo("ok", 220)

    result = run_batch([target], issued, Broken(), "2026-12-06T23:59:59+05:30")[0]
    assert result.verdict == "NEEDS_HUMAN"


def test_malformed_required_data_avoids_fetch():
    rows, issued, _ = fixtures()
    row = dict(rows[0], email="")

    class NoFetch:
        def get_repo(self, *_):
            raise AssertionError("missing input should not fetch")
        def get_video(self, *_):
            raise AssertionError("missing input should not fetch")

    result = run_batch([row], issued, NoFetch(), "2026-12-06T23:59:59+05:30")[0]
    assert result.verdict == "NEEDS_HUMAN"


def test_short_row_with_none_cells_becomes_human_not_crash():
    rows = [{
        "submission_id": "S999", "submitted_at": "2026-12-06T10:00:00+05:30",
        "email": None, "reference_code": None, "repo_url": None,
        "video_url": None, "option": None, "hours": None,
    }]
    result = run_batch(rows, {"WFA0123": "cand123@example.com"},
                       MockFetcher({"repos": {}, "videos": {}}), "2026-12-06T23:59:59+05:30")[0]
    assert result.verdict == "NEEDS_HUMAN"


def test_non_dict_row_is_isolated_without_crashing():
    result = run_batch([None], {}, MockFetcher({"repos": {}, "videos": {}}),
                       "2026-12-06T23:59:59+05:30")[0]
    assert result.verdict == "NEEDS_HUMAN"


def test_unexpected_exception_is_isolated_and_batch_continues():
    rows, issued, world = fixtures()
    targets = [row for row in rows if row["submission_id"] in {"S001", "S002"}]
    mock = MockFetcher(world)
    broken_url = targets[0]["repo_url"]

    class Flaky:
        def get_repo(self, url, deadline=""):
            if url == broken_url:
                return RepoInfo(status="ok", name="bad", readme_lines=["# bad"],
                                files=[], contents=None)
            return mock.get_repo(url, deadline)

        def get_video(self, url):
            return mock.get_video(url)

    results = run_batch(targets, issued, Flaky(), "2026-12-06T23:59:59+05:30")
    assert len(results) == 2
    assert results[0].verdict == "NEEDS_HUMAN"
    assert results[1].verdict == "COMPLETE"


def test_equal_timestamps_break_ties_deterministically_by_submission_id():
    rows, issued, world = fixtures()
    row = next(r for r in rows if r["submission_id"] == "S001")
    duplicate = dict(row, submission_id="S999")
    results = run_batch([row, duplicate], issued, MockFetcher(world), "2026-12-06T23:59:59+05:30")
    by_id = {r.submission_id: r for r in results}
    assert by_id["S999"].counted is True
    assert by_id["S001"].verdict == "SUPERSEDED"


def test_generator_outputs_are_reproducible():
    paths = [ROOT / "data" / name for name in ("applicants.csv", "submissions.csv", "world.json", "labels.csv")]
    before = [p.read_bytes() for p in paths]
    subprocess.run([sys.executable, str(ROOT / "data/generate.py")], check=True)
    after = [p.read_bytes() for p in paths]
    assert before == after


def test_cli_writes_gate_results_with_evidence(tmp_path):
    env = dict(os.environ, PYTHONPATH=str(ROOT / "src"))
    subprocess.run([
        sys.executable, "-m", "b3.run", "--data", str(ROOT / "data"),
        "--out", str(tmp_path), "--fetcher", "mock",
    ], cwd=ROOT, env=env, check=True, capture_output=True, text=True)
    with (tmp_path / "decisions.csv").open(newline="", encoding="utf-8") as handle:
        decisions = list(csv.DictReader(handle))
    assert len(decisions) == 30
    assert "G1=" in decisions[0]["gate_results"]
    assert "G2=" in decisions[0]["gate_results"]
    assert decisions[0]["gate_evidence"]
    assert all(row["auto_send"] == "false" for row in decisions)
