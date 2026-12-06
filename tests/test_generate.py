import csv
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
SECRET_CHECKS = [
    re.compile(r"AKIA[0-9A-Z]{16}"),
    re.compile(r"sk-ant-[A-Za-z0-9_-]{20,}"),
    re.compile(r"sk-[A-Za-z0-9]{32,}"),
    re.compile(r"gh[pousr]_[A-Za-z0-9]{36,}"),
    re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
]


def csv_rows(path):
    with path.open(encoding="utf-8", newline="") as handle:
        return list(csv.DictReader(handle))


def test_data_shape_and_all_required_scenarios():
    submissions = csv_rows(ROOT / "data/submissions.csv")
    applicants = csv_rows(ROOT / "data/applicants.csv")
    labels = csv_rows(ROOT / "data/labels.csv")
    assert len(submissions) == 30
    assert len({row["email"] for row in submissions}) == 28
    assert len(applicants) == 40
    assert len(labels) == 30
    assert {row["submission_id"] for row in labels} == {row["submission_id"] for row in submissions}
    assert {row["scenario"] for row in labels} >= {
        "repo_404", "repo_private", "missing_code", "video_signin", "empty_repo", "good"
    }
    assert sum(row["scenario"] == "earlier_bad" for row in labels) == 2
    assert sum(row["scenario"] == "good_resubmit" for row in labels) == 2
    assert all("@example.com" in row["email"] for row in submissions + applicants)


def test_generated_files_rebuild_byte_identically():
    paths = [ROOT / "data" / n for n in ("applicants.csv", "submissions.csv", "world.json", "labels.csv")]
    before = [path.read_bytes() for path in paths]
    subprocess.run([sys.executable, str(ROOT / "data/generate.py")], check=True)
    once = [path.read_bytes() for path in paths]
    subprocess.run([sys.executable, str(ROOT / "data/generate.py")], check=True)
    twice = [path.read_bytes() for path in paths]
    assert before == once == twice


def test_no_secret_shaped_values_are_committed_in_data():
    for path in (ROOT / "data").glob("*"):
        if path.is_file():
            content = path.read_text(encoding="utf-8")
            assert not any(pattern.search(content) for pattern in SECRET_CHECKS), path.name
