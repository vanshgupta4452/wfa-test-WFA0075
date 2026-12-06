import json

from .guardrails import sanitise_text, validate_advisory
from .llm import CASE_DATA_BEGIN, CASE_DATA_END, LLMClient, parse_json_object
from .models import Advisory, CheckResult
from .rag import PolicyRetriever, build_policy_query

PROMPT_VERSION = "b3-advisory-v1"


def _safe_text(text: str, max_chars: int, collapse: bool = True) -> str:
    value = sanitise_text(text, max_chars, collapse=collapse)
    return value.replace(CASE_DATA_BEGIN, "[marker]").replace(CASE_DATA_END, "[marker]")


def _fallback(result: CheckResult, reason: str) -> Advisory:
    evidence = next(
        (f"{rule.rule} {rule.status}: {_safe_text(rule.evidence, 300)}"
         for rule in result.rules if rule.status in {"FAIL", "HUMAN"}),
        "no failed or human-review rule",
    )
    gates = ", ".join(f"{gate}={status}" for gate, status in result.gates.items())
    return Advisory(
        submission_id=result.submission_id,
        provider="template",
        model="deterministic-template",
        prompt_version=PROMPT_VERSION,
        summary=(
            f"Rule-based verdict: {result.verdict}. Gates: {gates}. "
            f"Main evidence: {_safe_text(evidence, 500)}. "
            "Deterministic template used; the advisory was not allowed to change the gates."
        ),
        feedback=_safe_text(result.draft, 1200, collapse=False),
        citations=[],
        uncertainties=[reason, "Deterministic template used; advisory only."],
        policy_support=False,
        fallback_used=True,
        error=reason,
    )


def fallback_advisory(result: CheckResult, reason: str) -> Advisory:
    return _fallback(result, reason)


class AdvisoryBuilder:
    def __init__(self, retriever: PolicyRetriever | None, llm: LLMClient):
        self.retriever = retriever
        self.llm = llm

    def _payload(self, result: CheckResult, citations: list[dict[str, str]]) -> dict:
        return {
            "submission_id": _safe_text(result.submission_id, 100),
            "reference_code": _safe_text(result.reference_code, 50),
            "verdict": result.verdict,
            "gates": result.gates,
            "rules": [
                {
                    "rule": rule.rule,
                    "gate": rule.gate,
                    "status": rule.status,
                    "evidence": _safe_text(rule.evidence, 300),
                }
                for rule in result.rules
            ],
            "citations": citations,
            "citation_ids": [citation["chunk_id"] for citation in citations],
            "deterministic_draft": _safe_text(result.draft, 1200, collapse=False),
            "prompt_version": PROMPT_VERSION,
            "policy_manifest_version": self.retriever.manifest_version if self.retriever else "unknown",
        }

    def _prompt(self, payload: dict) -> str:
        return (
            "Use the deterministic case evidence and the retrieved policy passages below to write "
            "an advisory summary and a feedback draft for a human reviewer. Do not decide or change "
            "any gate or verdict. Cite policy passages by chunk_id. If the passages do not support a "
            "policy claim, set policy_support to false and say that no supporting passage was found. "
            "Return JSON only.\n\n"
            f"{CASE_DATA_BEGIN}\n{json.dumps(payload, indent=2, sort_keys=True)}\n{CASE_DATA_END}\n"
        )

    def build(self, result: CheckResult) -> Advisory:
        citations: list[dict[str, str]] = []
        if self.retriever is not None:
            try:
                hits = self.retriever.search(build_policy_query(result), top_k=5)
                citations = [hit.chunk.citation() for hit in hits]
            except Exception as exc:
                return _fallback(result, f"{type(exc).__name__}: policy retrieval failed; deterministic fallback used")
        if not citations:
            return _fallback(result, "No supporting policy passage found; deterministic fallback used")

        citation_ids = {citation["chunk_id"] for citation in citations}
        payload = self._payload(result, citations)
        prompt = self._prompt(payload)
        try:
            raw = self.llm.generate(prompt)
            data = parse_json_object(raw)
            validated = validate_advisory(data, citation_ids)
        except Exception as exc:
            return _fallback(result, f"{type(exc).__name__}: advisory discarded; deterministic fallback used")

        used_citations = [citation for citation in citations if citation["chunk_id"] in validated["citations"]]
        feedback = validated["feedback"]
        uncertainties = list(validated["uncertainties"])
        fallback_used = False
        if not feedback and result.draft:
            feedback = sanitise_text(result.draft, 1200, collapse=False)
            uncertainties.append("Model returned no feedback draft; deterministic template used.")
            fallback_used = True
        return Advisory(
            submission_id=result.submission_id,
            provider=getattr(self.llm, "provider", "unknown"),
            model=getattr(self.llm, "model", "unknown"),
            prompt_version=PROMPT_VERSION,
            summary=validated["summary"],
            feedback=feedback,
            citations=used_citations,
            uncertainties=uncertainties,
            policy_support=validated["policy_support"],
            fallback_used=fallback_used,
            policy_manifest_version=payload["policy_manifest_version"],
        )
