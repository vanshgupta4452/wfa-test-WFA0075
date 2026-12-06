import pytest

from b3.guardrails import GuardrailError, sanitise_text, validate_advisory


def test_sanitise_text_masks_contacts_and_secrets():
    secret = "AKIA" + "ABCDEFGHIJKLMNOP"
    text = f"email cand123@example.com phone 9876543210 token {secret}"
    cleaned = sanitise_text(text)
    assert "cand123@example.com" not in cleaned
    assert "9876543210" not in cleaned
    assert secret not in cleaned
    assert "[redacted secret]" in cleaned


def test_valid_advisory_passes():
    data = {
        "summary": "The policy supports a human review.",
        "feedback": "Please check the repository link.",
        "citations": ["chunk-1"],
        "uncertainties": ["Synthetic fixture."],
        "policy_support": True,
    }
    assert validate_advisory(data, {"chunk-1"})["citations"] == ["chunk-1"]


def test_unknown_citation_is_rejected():
    with pytest.raises(GuardrailError):
        validate_advisory({
            "summary": "ok", "feedback": "", "citations": ["unknown"],
            "uncertainties": [], "policy_support": True,
        }, {"chunk-1"})


def test_policy_claim_requires_citation():
    with pytest.raises(GuardrailError):
        validate_advisory({
            "summary": "ok", "feedback": "", "citations": [],
            "uncertainties": [], "policy_support": True,
        }, {"chunk-1"})


def test_sensitive_output_is_rejected():
    with pytest.raises(GuardrailError):
        validate_advisory({
            "summary": "Contact cand123@example.com", "feedback": "", "citations": ["chunk-1"],
            "uncertainties": [], "policy_support": True,
        }, {"chunk-1"})


def test_invalid_shape_is_rejected():
    with pytest.raises(GuardrailError):
        validate_advisory([], {"chunk-1"})
