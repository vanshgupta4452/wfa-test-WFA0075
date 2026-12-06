import json
import math
import re
from collections import Counter
from dataclasses import dataclass
from pathlib import Path

from .models import CheckResult

TOKEN_RE = re.compile(r"[a-z0-9]+")
HEADING_RE = re.compile(r"^#{1,6}\s+(.+?)\s*$")
STOPWORDS = {
    "a", "an", "and", "are", "as", "at", "be", "because", "by", "for",
    "from", "has", "have", "if", "in", "into", "is", "it", "its", "must",
    "no", "not", "of", "on", "or", "that", "the", "their", "then", "there",
    "these", "this", "to", "use", "was", "were", "will", "with",
}
MAX_CHUNK_CHARS = 700


class PolicyError(ValueError):
    pass


@dataclass(frozen=True)
class PolicyChunk:
    chunk_id: str
    document_id: str
    title: str
    version: str
    section: str
    text: str

    def citation(self) -> dict[str, str]:
        return {
            "chunk_id": self.chunk_id,
            "document_id": self.document_id,
            "title": self.title,
            "version": self.version,
            "section": self.section,
            "exact_quote": self.text,
        }


@dataclass(frozen=True)
class RetrievalHit:
    chunk: PolicyChunk
    score: float


def _tokens(text: str) -> list[str]:
    return [t for t in TOKEN_RE.findall(text.lower()) if t not in STOPWORDS]


def _slug(text: str) -> str:
    value = re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")
    return value[:40] or "section"


def _split_sentences(text: str) -> list[str]:
    return [part.strip() for part in re.split(r"(?<=[.!?])\s+", text) if part.strip()]


def _split_long(text: str, max_chars: int = MAX_CHUNK_CHARS) -> list[str]:
    if len(text) <= max_chars:
        return [text]
    chunks: list[str] = []
    current: list[str] = []
    for sentence in _split_sentences(text):
        if len(sentence) > max_chars:
            if current:
                chunks.append(" ".join(current))
                current = []
            words = sentence.split()
            piece: list[str] = []
            for word in words:
                if piece and len(" ".join(piece + [word])) > max_chars:
                    chunks.append(" ".join(piece))
                    piece = []
                piece.append(word)
            if piece:
                chunks.append(" ".join(piece))
            continue
        if current and len(" ".join(current + [sentence])) > max_chars:
            chunks.append(" ".join(current))
            current = []
        current.append(sentence)
    if current:
        chunks.append(" ".join(current))
    return chunks


def _sections(text: str) -> list[tuple[str, str]]:
    sections: list[tuple[str, list[str]]] = []
    title = "Overview"
    lines: list[str] = []
    for line in text.splitlines():
        match = HEADING_RE.match(line)
        if match:
            if lines:
                sections.append((title, lines))
            title = match.group(1).strip()
            lines = []
        else:
            lines.append(line)
    if lines:
        sections.append((title, lines))
    return [(name, "\n".join(body)) for name, body in sections]


def _chunks_for_document(document: dict, text: str) -> list[PolicyChunk]:
    chunks: list[PolicyChunk] = []
    for section_index, (section, body) in enumerate(_sections(text), start=1):
        for paragraph_index, paragraph in enumerate(re.split(r"\n\s*\n", body), start=1):
            normalised = " ".join(paragraph.split())
            if not normalised:
                continue
            for piece_index, piece in enumerate(_split_long(normalised), start=1):
                chunk_id = (
                    f"{document['id']}#s{section_index:02d}-{_slug(section)}"
                    f"#p{paragraph_index:02d}-{piece_index:02d}"
                )
                chunks.append(PolicyChunk(
                    chunk_id=chunk_id,
                    document_id=str(document["id"]),
                    title=str(document["title"]),
                    version=str(document["version"]),
                    section=section,
                    text=piece,
                ))
    return chunks


def load_manifest(policy_dir: Path) -> dict:
    policy_dir = Path(policy_dir)
    manifest_path = policy_dir / "manifest.json"
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
    except OSError as exc:
        raise PolicyError(f"could not read policy manifest: {manifest_path}") from exc
    except ValueError as exc:
        raise PolicyError(f"policy manifest is not valid JSON: {manifest_path}") from exc
    if not isinstance(manifest, dict):
        raise PolicyError("policy manifest must be a JSON object")
    return manifest


def load_policy(policy_dir: Path) -> list[PolicyChunk]:
    policy_dir = Path(policy_dir)
    manifest = load_manifest(policy_dir)
    documents = manifest.get("documents")
    if not isinstance(documents, list) or not documents:
        raise PolicyError("policy manifest must contain a non-empty documents list")
    chunks: list[PolicyChunk] = []
    seen_ids: set[str] = set()
    for document in documents:
        if not isinstance(document, dict):
            raise PolicyError("each policy document entry must be an object")
        for key in ("id", "title", "path", "version"):
            if not isinstance(document.get(key), str) or not document[key].strip():
                raise PolicyError(f"policy document is missing {key!r}")
        if document["id"] in seen_ids:
            raise PolicyError(f"duplicate policy document id: {document['id']}")
        seen_ids.add(document["id"])
        relative = Path(document["path"])
        if relative.is_absolute() or ".." in relative.parts:
            raise PolicyError(f"policy path must stay inside the policy directory: {relative}")
        policy_root = policy_dir.resolve()
        document_path = (policy_root / relative).resolve()
        if not document_path.is_relative_to(policy_root):
            raise PolicyError(f"policy path must stay inside the policy directory: {relative}")
        try:
            text = document_path.read_text(encoding="utf-8")
        except OSError as exc:
            raise PolicyError(f"could not read policy document: {relative}") from exc
        chunks.extend(_chunks_for_document(document, text))
    if not chunks:
        raise PolicyError("policy documents produced no text chunks")
    return chunks


class PolicyRetriever:
    def __init__(self, chunks: list[PolicyChunk], manifest_version: str = "unknown"):
        self.chunks = list(chunks)
        self.manifest_version = str(manifest_version)
        self._token_counts = [Counter(_tokens(chunk.text + " " + chunk.section)) for chunk in self.chunks]
        self._lengths = [sum(counts.values()) for counts in self._token_counts]
        self._avg_length = (sum(self._lengths) / len(self._lengths)) if self._lengths else 0.0
        self._document_frequency: Counter[str] = Counter()
        for counts in self._token_counts:
            self._document_frequency.update(counts.keys())

    @classmethod
    def from_directory(cls, policy_dir: Path) -> "PolicyRetriever":
        manifest = load_manifest(policy_dir)
        return cls(load_policy(policy_dir), manifest_version=str(manifest.get("manifest_version", "unknown")))

    def search(self, query: str, top_k: int = 5) -> list[RetrievalHit]:
        terms = _tokens(query)
        if not terms or not self.chunks:
            return []
        query_counts = Counter(terms)
        normalised_query = " ".join(terms)
        hits: list[RetrievalHit] = []
        total = len(self.chunks)
        for chunk, counts, length in zip(self.chunks, self._token_counts, self._lengths):
            score = 0.0
            for term, query_tf in query_counts.items():
                term_tf = counts.get(term, 0)
                if not term_tf:
                    continue
                df = self._document_frequency.get(term, 0)
                idf = math.log(1 + (total - df + 0.5) / (df + 0.5))
                denominator = term_tf + 1.5 * (1 - 0.75 + 0.75 * length / (self._avg_length or 1))
                score += query_tf * idf * (term_tf * 2.5) / denominator
            if normalised_query and normalised_query in " ".join(_tokens(chunk.text + " " + chunk.section)):
                score += 2.0
            if score > 0:
                hits.append(RetrievalHit(chunk=chunk, score=round(score, 6)))
        hits.sort(key=lambda hit: (-hit.score, hit.chunk.chunk_id))
        return hits[:top_k]

    def citations(self, query: str, top_k: int = 5) -> list[dict[str, str]]:
        return [hit.chunk.citation() for hit in self.search(query, top_k=top_k)]


def build_policy_query(result: CheckResult) -> str:
    parts = [f"verdict {result.verdict}"]
    gate_queries = {
        "G1": "G1 repository opens without login private missing 404",
        "G2": "G2 reference code repository name README line 1 placement precedence",
        "G3": "G3 video opens without login HTTPS supported host sign-in",
        "G4": "G4 synthetic data personal information email phone human judgment",
        "G5": "G5 secret repository environment variables redacted human review",
    }
    for gate, status in result.gates.items():
        if status in {"FAIL", "HUMAN", "WARN"} and gate in gate_queries:
            parts.append(gate_queries[gate])
    if result.verdict == "LATE":
        parts.append("deadline late submission timestamp")
    if result.verdict == "SUPERSEDED":
        parts.append("superseded latest submission counting")
    if result.verdict == "NEEDS_HUMAN":
        parts.append("human review missing evidence conflict")
    parts.append("feedback draft human approval rejection")
    parts.append("advisory model citations fallback boundaries")
    return " ".join(parts)
