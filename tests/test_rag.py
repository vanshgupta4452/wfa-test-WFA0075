import json
from pathlib import Path

import pytest

from b3.models import CheckResult, RuleResult
from b3.rag import PolicyError, PolicyRetriever, build_policy_query, load_policy

ROOT = Path(__file__).resolve().parents[1]


def retriever():
    return PolicyRetriever.from_directory(ROOT / "docs/policy")


def gates(failed):
    values = {gate: "PASS" for gate in ("G1", "G2", "G3", "G4", "G5")}
    values[failed] = "FAIL"
    return values


def test_policy_manifest_and_chunks_load():
    policy = retriever()
    assert policy.manifest_version == "2026-12-06"
    assert len(policy.chunks) >= 10
    assert len({chunk.chunk_id for chunk in policy.chunks}) == len(policy.chunks)


def test_g2_query_retrieves_placement_precedence():
    result = CheckResult("S001", "WFA0001", "INCOMPLETE", gates=gates("G2"))
    hits = retriever().search(build_policy_query(result), top_k=5)
    documents = {hit.chunk.document_id for hit in hits}
    assert "placement-policy" in documents
    assert any("task PDF" in hit.chunk.text or "PDF" in hit.chunk.text for hit in hits)


@pytest.mark.parametrize("gate", ["G1", "G2", "G3", "G4", "G5"])
def test_each_failed_gate_retrieves_its_policy(gate):
    result = CheckResult("S001", "WFA0001", "INCOMPLETE", gates=gates(gate))
    hits = retriever().search(build_policy_query(result), top_k=5)
    assert hits
    assert any(gate + ":" in hit.chunk.section for hit in hits)


def test_nonsense_query_returns_no_hits():
    assert retriever().search("zzzzzz qqqqqq") == []


def test_citations_are_stable_verbatim_and_unique():
    policy = retriever()
    first = policy.search("G2 reference code README line 1", top_k=3)
    second = policy.search("G2 reference code README line 1", top_k=3)
    assert [hit.chunk.chunk_id for hit in first] == [hit.chunk.chunk_id for hit in second]
    citations = [hit.chunk.citation() for hit in first]
    assert all(citation["exact_quote"] for citation in citations)
    assert len({citation["chunk_id"] for citation in citations}) == len(citations)
    assert all(citation["version"] == "2026-12-06" for citation in citations)


def test_query_does_not_use_candidate_controlled_evidence():
    result = CheckResult("S001", "WFA0001", "INCOMPLETE", gates=gates("G5"))
    result.rules.append(RuleResult("R10", "G5", "FAIL", "AKIA" + "ABCDEFGHIJKLMNOP"))
    query = build_policy_query(result)
    assert "AKIA" not in query
    assert "@" not in query


def test_manifest_path_traversal_is_rejected(tmp_path):
    (tmp_path / "manifest.json").write_text(json.dumps({
        "documents": [{"id": "x", "title": "x", "path": "../outside.md", "version": "1"}],
    }), encoding="utf-8")
    with pytest.raises(PolicyError):
        load_policy(tmp_path)


def test_manifest_symlink_escape_is_rejected(tmp_path):
    outside = tmp_path.parent / f"{tmp_path.name}-outside.md"
    outside.write_text("# Outside\n\nMust not be indexed.", encoding="utf-8")
    policy_dir = tmp_path / "policy"
    policy_dir.mkdir()
    (policy_dir / "linked.md").symlink_to(outside)
    (policy_dir / "manifest.json").write_text(json.dumps({
        "documents": [{"id": "x", "title": "x", "path": "linked.md", "version": "1"}],
    }), encoding="utf-8")
    with pytest.raises(PolicyError):
        load_policy(policy_dir)


def test_missing_manifest_is_rejected(tmp_path):
    with pytest.raises(PolicyError):
        load_policy(tmp_path)
