from b3.fetchers import FAKE_AWS_KEY, FAKE_EMAIL, FAKE_PHONE
from b3.models import RepoInfo, VideoInfo
from b3.rules import aggregate_gates, check_secret_scan, evaluate_rules


def base_row(**changes):
    row = {
        "submission_id": "S001", "submitted_at": "2026-12-06T12:00:00+05:30",
        "email": "cand123@example.com", "reference_code": "WFA0123",
        "repo_url": "https://github.com/fake-user/wfa-test-WFA0123",
        "video_url": "https://youtu.be/abcdefghijk", "option": "B3", "hours": "5",
    }
    row.update(changes)
    return row


def good_repo(**changes):
    values = {
        "status": "ok", "name": "wfa-test-WFA0123",
        "readme_lines": ["# WFA0123 test task", ""],
        "files": ["README.md", "STEP_SPEC.md", "touchpoints.csv", "touchpoints.md",
                  "data/generate.py", ".env.example", "docs/flow.md", "src/main.py",
                  "tests/test_main.py", "results/summary.md"],
        "contents": {"README.md": "# WFA0123 test task", ".env.example": "# none\n",
                     "src/main.py": "pass\n", "tests/test_main.py": "pass\n"},
    }
    values.update(changes)
    return RepoInfo(**values)


def run(row=None, repo=None, video=None, issued=None):
    return evaluate_rules(row or base_row(), issued or {"WFA0123": "cand123@example.com"},
                          repo or good_repo(), video or VideoInfo("ok", 200))


def by_id(results, rule):
    return next(r for r in results if r.rule == rule)


def test_code_normalization_and_unknown_code():
    assert by_id(run(row=base_row(reference_code="wfa0123")), "R01").status == "WARN"
    assert by_id(run(row=base_row(reference_code="WFA123")), "R01").status == "HUMAN"
    assert by_id(run(row=base_row(reference_code="WFA9999")), "R02").status == "HUMAN"


def test_email_mismatch_is_human_and_masked():
    rule = by_id(run(row=base_row(email="someone@example.com")), "R02")
    assert rule.status == "HUMAN"
    assert "someone@example.com" not in rule.evidence


def test_email_mismatch_mask_still_distinguishes_the_two_addresses():
    rule = by_id(run(row=base_row(email="cand124@example.com")), "R02")
    assert rule.status == "HUMAN"
    assert "ca***4@example.com" in rule.evidence
    assert "ca***3@example.com" in rule.evidence


def test_deadline_and_bad_timestamps():
    assert by_id(run(row=base_row(submitted_at="2026-12-06T23:59:59+05:30")), "R03").status == "PASS"
    assert by_id(run(row=base_row(submitted_at="2026-12-07T00:00:00+05:30")), "R03").status == "FAIL"
    assert by_id(run(row=base_row(submitted_at="2026-12-06T23:59:00")), "R03").status == "HUMAN"


def test_repo_url_and_anonymous_access():
    assert by_id(run(row=base_row(repo_url="https://github.com/fake-user")), "R04").status == "FAIL"
    assert by_id(run(row=base_row(repo_url="https://github.com/fake-user/wfa-test-WFA0123.git/tree/main")), "R04").status == "PASS"
    private = good_repo(status="not_found_or_private")
    results = run(repo=private)
    assert by_id(results, "R05").status == "FAIL"
    assert aggregate_gates(results)["G1"] == "FAIL"


def test_repo_url_rejects_http_and_path_traversal():
    assert by_id(run(row=base_row(repo_url="http://github.com/fake-user/wfa-test-WFA0123")), "R04").status == "FAIL"
    assert by_id(run(row=base_row(repo_url="https://github.com/fake-user/../wfa-test-WFA0123")), "R04").status == "FAIL"


def test_repo_fetch_error_is_human_not_rejection():
    results = run(repo=good_repo(status="error"))
    assert by_id(results, "R05").status == "HUMAN"
    assert aggregate_gates(results)["G1"] == "HUMAN"


def test_repo_code_locations_and_exact_token():
    assert by_id(run(), "R06").status == "PASS"
    readme_only = good_repo(name="candidate-project", readme_lines=["WFA0123 project"])
    assert by_id(run(repo=readme_only), "R06").status == "PASS"
    wrong = good_repo(name="wfa-test-WFA9999", readme_lines=["# WFA9999"])
    assert by_id(run(repo=wrong), "R06").status == "FAIL"
    line_two = good_repo(name="candidate-project", readme_lines=["project", "WFA0123"])
    assert "line 2" in by_id(run(repo=line_two), "R06").evidence
    suffix = good_repo(name="wfa-test-WFA01230", readme_lines=["# WFA01230"])
    assert by_id(run(repo=suffix), "R06").status == "FAIL"


def test_video_host_visibility_and_duration():
    assert by_id(run(row=base_row(video_url="https://vimeo.com/123")), "R07").status == "HUMAN"
    assert by_id(run(video=VideoInfo("signin_required")), "R08").status == "FAIL"
    assert by_id(run(video=VideoInfo("not_found")), "R08").status == "FAIL"
    assert by_id(run(video=VideoInfo("error")), "R08").status == "HUMAN"
    assert by_id(run(video=VideoInfo("ok", 300)), "R09").status == "PASS"
    assert by_id(run(video=VideoInfo("ok", 301)), "R09").status == "WARN"
    assert by_id(run(video=VideoInfo("ok", None)), "R09").status == "WARN"


def test_video_url_requires_https_and_no_credentials():
    assert by_id(run(row=base_row(video_url="http://youtu.be/abcdefghijk")), "R07").status == "FAIL"
    assert by_id(run(row=base_row(video_url="https://user:pass@youtu.be/abcdefghijk")), "R07").status == "FAIL"
    assert by_id(run(row=base_row(video_url="https://user@youtu.be/abcdefghijk")), "R07").status == "FAIL"
    assert by_id(run(row=base_row(video_url="https://youtu.be/abcdefghijk")), "R07").status == "PASS"


def test_secret_scanner_redacts_and_allows_example_env():
    secret = FAKE_AWS_KEY
    repo = good_repo(contents={"src/app.py": f"API_KEY={secret}\n"})
    findings = check_secret_scan(repo)
    assert findings
    assert secret not in " ".join(findings)
    assert not check_secret_scan(good_repo(files=[".env.example"], contents={".env.example": "KEY=your-key-here"}))
    assert check_secret_scan(good_repo(files=[".env.local"], contents={".env.local": ""}))
    assert check_secret_scan(good_repo(files=[".env.example.bak"], contents={".env.example.bak": ""}))


def test_pii_scan_is_human_and_masks_email():
    repo = good_repo(contents={"README.md": f"{FAKE_EMAIL} {FAKE_PHONE}"})
    results = run(repo=repo)
    r11 = by_id(results, "R11")
    assert r11.status == "HUMAN"
    assert FAKE_EMAIL not in r11.evidence
    assert FAKE_PHONE not in r11.evidence


def test_rules_tolerate_none_fields_without_crashing():
    row = {key: None for key in ("submitted_at", "email", "reference_code",
                                 "repo_url", "video_url", "option", "hours")}
    results = evaluate_rules(row, {}, good_repo(), VideoInfo("ok", 200))
    assert by_id(results, "R01").status == "HUMAN"
    assert by_id(results, "R07").status == "FAIL"


def test_layout_and_optional_fields_warn_without_rejecting():
    empty = good_repo(name="empty", readme_lines=["# WFA0123"], files=["README.md"], contents={"README.md": "# WFA0123"})
    rules = run(repo=empty)
    assert by_id(rules, "R12").status == "HUMAN"
    assert by_id(rules, "R13").status == "WARN"
    assert by_id(run(row=base_row(option="OTHER")), "R14").status == "WARN"
    assert by_id(run(row=base_row(hours="-1")), "R15").status == "WARN"
