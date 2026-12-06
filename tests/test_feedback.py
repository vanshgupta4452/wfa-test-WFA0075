from b3.feedback import build_result_draft
from b3.models import CheckResult, RuleResult


def test_incomplete_draft_explains_failed_gate_and_requires_review():
    result = CheckResult("S004", "WFA0123", "INCOMPLETE", gates={"G1": "FAIL"},
                         rules=[RuleResult("R05", "G1", "FAIL", "HTTP 404 anonymously")])
    build_result_draft(result)
    assert "public" in result.draft
    assert "HTTP 404" in result.draft
    assert result.needs_human_approval
    assert result.auto_send is False


def test_human_case_is_reviewer_note_and_masks_personal_data():
    result = CheckResult("S005", "WFA0123", "NEEDS_HUMAN",
                         rules=[RuleResult("R02", "-", "HUMAN", "email mismatch: c***@example.com")])
    build_result_draft(result)
    assert result.draft.startswith("Reviewer check needed")
    assert "rejected" not in result.draft.lower()
    assert "@gmail.com" not in result.draft


def test_superseded_has_no_draft_and_complete_is_held():
    superseded = build_result_draft(CheckResult("S001", "WFA0123", "SUPERSEDED"))
    complete = build_result_draft(CheckResult("S002", "WFA0123", "COMPLETE"))
    assert superseded.draft == ""
    assert complete.draft and complete.needs_human_approval and not complete.auto_send


def test_candidate_drafts_do_not_leak_internal_review_instructions():
    incomplete = build_result_draft(CheckResult("S004", "WFA0123", "INCOMPLETE", rules=[
        RuleResult("R05", "G1", "FAIL", "HTTP 404 anonymously")]))
    complete = build_result_draft(CheckResult("S002", "WFA0123", "COMPLETE"))
    for result in (incomplete, complete):
        text = result.draft.lower()
        assert "human approval" not in text
        assert "must review" not in text
        assert result.needs_human_approval is True


def test_late_draft_is_candidate_facing_not_reviewer_note():
    late = build_result_draft(CheckResult("S030", "WFA0125", "LATE"))
    assert late.draft.startswith("Hello")
    assert "Reviewer:" not in late.draft
    assert late.needs_human_approval is True
