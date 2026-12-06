import json

import pytest

from b3.llm import (
    CASE_DATA_BEGIN, CASE_DATA_END, LLMError, MockLLM, OpenAICompatibleLLM,
    create_llm, parse_json_object,
)


def payload_prompt(payload):
    return f"{CASE_DATA_BEGIN}\n{json.dumps(payload)}\n{CASE_DATA_END}\n"


def test_parse_json_object_accepts_fenced_json():
    assert parse_json_object('```json\n{"summary": "ok"}\n```') == {"summary": "ok"}


def test_parse_json_object_rejects_non_json():
    with pytest.raises(LLMError):
        parse_json_object("not json")


def test_mock_provider_is_labelled_and_deterministic():
    llm = MockLLM()
    raw = llm.generate(payload_prompt({
        "submission_id": "S001",
        "verdict": "INCOMPLETE",
        "gates": {"G2": "FAIL"},
        "rules": [{"rule": "R06", "status": "FAIL", "evidence": "missing code"}],
        "citation_ids": ["policy#one"],
        "deterministic_draft": "Hello,\nPlease fix G2.",
    }))
    parsed = parse_json_object(raw)
    assert llm.provider == "mock"
    assert llm.model == "mock-advisory-v1"
    assert parsed["policy_support"] is True
    assert parsed["citations"] == ["policy#one"]
    assert "INCOMPLETE" in parsed["summary"]
    assert parsed["feedback"] == "Hello,\nPlease fix G2."


def test_openai_provider_requires_key_and_model():
    with pytest.raises(LLMError):
        OpenAICompatibleLLM("https://example.com/v1", "", "model")
    with pytest.raises(LLMError):
        OpenAICompatibleLLM("https://example.com/v1", "test-key-not-real", "")


def test_openai_provider_rejects_unsafe_base_urls():
    with pytest.raises(LLMError):
        OpenAICompatibleLLM("http://example.com/v1", "test-key-not-real", "model")
    with pytest.raises(LLMError):
        OpenAICompatibleLLM("https://user:pass@example.com/v1", "test-key-not-real", "model")


def test_openai_provider_builds_request_without_network():
    seen = {}

    def transport(url, headers, body, timeout):
        seen.update({"url": url, "headers": headers, "body": json.loads(body), "timeout": timeout})
        return json.dumps({"choices": [{"message": {"content": '{"summary": "ok"}'}}]}).encode()

    llm = OpenAICompatibleLLM(
        "https://example.com/v1", "test-key-not-real", "test-model", timeout=3, transport=transport,
    )
    assert llm.generate("prompt") == '{"summary": "ok"}'
    assert seen["url"] == "https://example.com/v1/chat/completions"
    assert seen["headers"]["Authorization"] == "Bearer test-key-not-real"
    assert seen["body"]["model"] == "test-model"
    assert seen["body"]["messages"][1]["content"] == "prompt"
    assert seen["timeout"] == 3


def test_openai_provider_wraps_bad_response():
    llm = OpenAICompatibleLLM(
        "https://example.com/v1", "test-key-not-real", "test-model",
        transport=lambda *_: b'{"choices": []}',
    )
    with pytest.raises(LLMError):
        llm.generate("prompt")


def test_create_llm_modes(monkeypatch):
    assert create_llm("none") is None
    assert isinstance(create_llm("mock"), MockLLM)
    monkeypatch.setenv("B3_LLM_API_KEY", "test-key-not-real")
    monkeypatch.setenv("B3_LLM_MODEL", "test-model")
    assert isinstance(create_llm("openai"), OpenAICompatibleLLM)
    with pytest.raises(LLMError):
        create_llm("bogus")
