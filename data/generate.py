#!/usr/bin/env python3
"""Build the reproducible, synthetic B3 evaluation fixture."""
import csv
import json
import random
from datetime import datetime, timedelta
from pathlib import Path

SEED = 20261206
ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data"
SUBMISSION_FIELDS = [
    "submission_id", "submitted_at", "email", "reference_code", "repo_url",
    "video_url", "option", "hours",
]
LABEL_FIELDS = [
    "submission_id", "split", "scenario", "expected_verdict",
    "expected_failed_gates", "expected_human_rules", "expected_counted",
]


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields, lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


def build_plan() -> list[tuple[str, str]]:
    plan: list[tuple[str, str]] = []
    person_no = 0

    def add(scenario: str, count: int = 1, person: str | None = None) -> None:
        nonlocal person_no
        for _ in range(count):
            if person is None:
                person_no += 1
                person_key = f"person-{person_no:02d}"
            else:
                person_key = person
            plan.append((scenario, person_key))

    add("good", 3)
    add("earlier_bad", 1, "resubmit-01")
    add("earlier_bad", 1, "resubmit-02")
    add("good_readme_only")
    add("repo_404", 2)
    add("repo_private", 2)
    add("bad_url")
    add("missing_code", 2)
    add("code_line2")
    add("wrong_code")
    add("video_signin", 2)
    add("video_dead")
    add("video_unknown_host")
    add("secret_committed", 2)
    add("empty_repo", 2)
    add("pii_in_readme")
    add("late")
    add("code_lowercase")
    add("email_mismatch")
    add("video_too_long")
    add("good_resubmit", 1, "resubmit-01")
    add("good_resubmit", 1, "resubmit-02")
    return plan


def gate_expectations(scenario: str) -> tuple[str, list[str], list[str], bool]:
    failed = {
        "repo_404": ["G1"], "repo_private": ["G1"], "bad_url": ["G1"],
        "missing_code": ["G2"], "code_line2": ["G2"], "wrong_code": ["G2"],
        "video_signin": ["G3"], "video_dead": ["G3"],
        "secret_committed": ["G5"],
    }
    human = {
        "video_unknown_host": ["R07"], "empty_repo": ["R12"],
        "pii_in_readme": ["R11"], "email_mismatch": ["R02"],
    }
    if scenario == "earlier_bad":
        return "SUPERSEDED", [], [], False
    if scenario == "late":
        return "LATE", [], [], False
    if scenario in failed:
        return "INCOMPLETE", failed[scenario], [], True
    if scenario in human:
        return "NEEDS_HUMAN", [], human[scenario], True
    return "COMPLETE", [], [], True


def make_repo(scenario: str, code: str, url_code: str, row_index: int) -> dict | None:
    if scenario in {"repo_404", "bad_url"}:
        return None
    visibility = "private" if scenario == "repo_private" else "public"
    repo_name = f"wfa-test-{url_code}"
    readme_code = code
    if scenario == "missing_code":
        repo_name = f"project-{row_index:02d}"
        readme = "# Synthetic project\n\nA generated fixture.\n"
    elif scenario == "empty_repo":
        repo_name = f"project-{row_index:02d}"
        readme = f"# {code} synthetic project\n\nOnly a README is present.\n"
    elif scenario == "good_readme_only":
        repo_name = f"candidate-project-{row_index:02d}"
        readme = f"# {readme_code} synthetic project\n\nFixture.\n"
    elif scenario == "code_line2":
        repo_name = f"project-{row_index:02d}"
        readme = f"# Synthetic project\n\n{code}\n"
    elif scenario == "wrong_code":
        other_code = "WFA0140" if code != "WFA0140" else "WFA0139"
        repo_name = f"wfa-test-{other_code}"
        readme = f"# {other_code} synthetic project\n\nFixture.\n"
    elif scenario == "earlier_bad" and row_index % 2 == 0:
        repo_name = f"project-{row_index:02d}"
        readme = "# Synthetic project\n\nFirst attempt.\n"
    else:
        readme = f"# {code} synthetic project\n\nSynthetic data only.\n"

    full_files = [
        "README.md", "STEP_SPEC.md", "touchpoints.csv", "touchpoints.md",
        "data/generate.py", ".env.example", "docs/flow.md", "src/main.py",
        "tests/test_main.py", "results/summary.md",
    ]
    if scenario == "empty_repo":
        files = ["README.md"]
        contents = {"README.md": readme}
    elif scenario == "secret_committed" and row_index % 2 == 0:
        files = full_files + [".env"]
        contents = {"README.md": readme, ".env": "DEMO=not-a-real-value\n"}
    elif scenario == "secret_committed":
        files = full_files
        contents = {
            "README.md": readme,
            "src/main.py": "API_KEY={{FAKE_AWS_KEY}}\n",
        }
    elif scenario == "pii_in_readme":
        files = full_files
        contents = {
            "README.md": readme + "Contact {{FAKE_EMAIL}} or {{FAKE_PHONE}}\n",
            ".env.example": "# no values\n",
        }
    else:
        files = full_files
        contents = {
            "README.md": readme,
            ".env.example": "# Mock mode requires no credentials.\n",
            "src/main.py": "def main():\n    return 'synthetic'\n",
            "tests/test_main.py": "def test_main():\n    assert True\n",
        }
    return {
        "visibility": visibility,
        "name": repo_name,
        "readme": readme,
        "files": files,
        "contents": contents,
    }


def generate() -> None:
    rng = random.Random(SEED)
    DATA.mkdir(parents=True, exist_ok=True)
    applicants = [
        {"reference_code": f"WFA{n:04d}", "email": f"cand{n:03d}@example.com"}
        for n in range(101, 141)
    ]
    code_by_person: dict[str, str] = {}
    person_keys = list(dict.fromkeys(person for _, person in build_plan()))
    rng.shuffle(person_keys)
    for index, person in enumerate(person_keys):
        code_by_person[person] = applicants[index]["reference_code"]

    world = {"repos": {}, "videos": {}}
    planned_rows = []
    base = datetime.fromisoformat("2026-12-03T10:30:00+05:30")
    for i, (scenario, person) in enumerate(build_plan()):
        code = code_by_person[person]
        row_number = i + 1
        repo_url = f"https://github.com/fake-user-{row_number:02d}/repo-{row_number:02d}"
        if scenario == "bad_url":
            repo_url = f"https://github.com/fake-user-{row_number:02d}"
        video_url = f"https://youtu.be/fake{row_number:07d}"
        if scenario == "video_signin":
            video_url = f"https://drive.google.com/file/d/fake{row_number:07d}/view"
        elif scenario == "video_unknown_host":
            video_url = f"https://vimeo.com/{row_number:09d}"
        if scenario == "earlier_bad" and row_number % 2 == 1:
            video_url = f"https://drive.google.com/file/d/first{row_number:05d}/view"
        elif scenario == "video_dead":
            video_status = "not_found"
        else:
            video_status = "ok"
        if scenario == "earlier_bad" and row_number % 2 == 1:
            video_status = "signin_required"
        elif scenario == "video_signin":
            video_status = "signin_required"
        elif scenario == "video_too_long":
            video_status = "ok"
        duration = 412 if scenario == "video_too_long" else 251
        world["videos"][video_url] = {"status": video_status, "duration_s": duration}

        url_code = code
        if scenario == "code_lowercase":
            code_input = code.lower()
        else:
            code_input = code
        if scenario == "wrong_code":
            url_code = "WFA0140" if code != "WFA0140" else "WFA0139"
        repo = make_repo(scenario, code, url_code, row_number)
        if repo is not None:
            repo_url = f"https://github.com/fake-user-{row_number:02d}/{repo['name']}"
            world["repos"][repo_url] = repo
        submitted_email = next(a["email"] for a in applicants if a["reference_code"] == code)
        if scenario == "email_mismatch":
            submitted_email = submitted_email.replace("cand", "cnd")
        option = "B3" if row_number % 5 else "B2"
        hours = str(3 + row_number % 6)
        submitted_at = base + timedelta(minutes=17 * i)
        if scenario == "late":
            submitted_at = datetime.fromisoformat("2026-12-07T00:12:00+05:30")
        planned_rows.append({
            "submitted_at": submitted_at.isoformat(),
            "email": submitted_email,
            "reference_code": code_input,
            "repo_url": repo_url,
            "video_url": video_url,
            "option": option,
            "hours": hours,
            "_scenario": scenario,
            "_person": person,
        })

    planned_rows.sort(key=lambda r: (r["submitted_at"], r["_person"], r["_scenario"]))
    submissions = []
    labels = []
    shuffled_people = list(dict.fromkeys(r["_person"] for r in planned_rows))
    rng.shuffle(shuffled_people)
    dev_people = set(shuffled_people[:19])
    for i, row in enumerate(planned_rows, start=1):
        submission_id = f"S{i:03d}"
        scenario = row.pop("_scenario")
        person = row.pop("_person")
        submission = {"submission_id": submission_id, **row}
        submissions.append(submission)
        verdict, failed, human, counted = gate_expectations(scenario)
        labels.append({
            "submission_id": submission_id,
            "split": "dev" if person in dev_people else "held_out",
            "scenario": scenario,
            "expected_verdict": verdict,
            "expected_failed_gates": ";".join(failed),
            "expected_human_rules": ";".join(human),
            "expected_counted": str(counted).lower(),
        })

    if len(submissions) != 30 or len({r["email"] for r in submissions}) != 28:
        raise ValueError("fixture invariant failed: expected 30 rows and 28 people")
    if sum(r["scenario"] == "earlier_bad" for r in labels) != 2 or sum(r["scenario"] == "good_resubmit" for r in labels) != 2:
        raise ValueError("fixture invariant failed: expected two resubmission pairs")

    write_csv(DATA / "applicants.csv", ["reference_code", "email"], applicants)
    write_csv(DATA / "submissions.csv", SUBMISSION_FIELDS, submissions)
    write_csv(DATA / "labels.csv", LABEL_FIELDS, labels)
    with (DATA / "world.json").open("w", encoding="utf-8", newline="\n") as handle:
        json.dump(world, handle, indent=2, sort_keys=True)
        handle.write("\n")


if __name__ == "__main__":
    generate()
