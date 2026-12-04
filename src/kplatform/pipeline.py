"""One document through ingest: catalogue check, parse, quality gate, PII redaction, chunking, injection flags.

The order is fixed (ADR 0007, 0009): redaction happens before chunking, so no chunk, embedding, keyword statistic
or log line can hold a raw value. A document that fails any check is quarantined with reason codes and yields no
chunks at all. Storage (Postgres, the in-memory twin) is the caller's job; this module never writes anywhere.
"""

from __future__ import annotations

import hashlib
import time
from dataclasses import dataclass, field

from kplatform import chunking, injection, lineage, pii, quality
from kplatform.catalog import DocMeta, Issue, validate
from kplatform.parsers import parse_bytes

INDEXED = "indexed"
QUARANTINED = "quarantined"
CHUNKERS = ("structure", "fixed")


@dataclass(frozen=True)
class ChunkOut:
    ordinal: int
    text: str  # redacted
    section: tuple[str, ...]
    untrusted_instructions: bool

    def embed_text(self) -> str:
        return chunking.Chunk(self.ordinal, self.text, self.section).embed_text()


@dataclass
class IngestResult:
    doc_id: str
    status: str
    content_hash: str
    meta: DocMeta | None = None
    version_id: str | None = None
    issues: list[Issue] = field(default_factory=list)
    warnings: list[Issue] = field(default_factory=list)
    chunks: list[ChunkOut] = field(default_factory=list)
    redactions: dict[str, int] = field(default_factory=dict)
    events: list[dict] = field(default_factory=list)
    seconds: float = 0.0
    chunker: str = "structure"

    @property
    def reasons(self) -> list[str]:
        return [issue.code for issue in self.issues]


def content_hash(data: bytes) -> str:
    return hashlib.sha256(data).hexdigest()


def version_id(doc_id: str, digest: str) -> str:
    return f"{doc_id}@{digest[:12]}"


def names_for(meta: DocMeta, name_finder: pii.NameFinder | None) -> pii.NameFinder | None:
    """The NER name finder runs on every tenant document, never on the real public government documents.

    Those are published, and their names are citation authors and committee members. Run on them, the model
    redacted 611 words in the Food Code 2022, led by "Listeria" (85), journal abbreviations and authors
    (CI run 47424697749): words a food-safety question needs, removed for no privacy gain. The rules (emails,
    phones, cards, cue-word names) still run on every document. Handoff A27."""
    return None if meta.tenant == "public" else name_finder


def make_chunks(text: str, chunker: str, cap: int) -> list[chunking.Chunk]:
    if chunker == "structure":
        return chunking.structure_chunks(text, cap=cap)
    if chunker == "fixed":
        return chunking.fixed_chunks(text)
    raise ValueError(f"unknown chunker {chunker!r}; expected one of {CHUNKERS}")


def ingest(
    entry: dict,
    data: bytes,
    suffix: str,
    index: quality.IndexView,
    tenants: dict[str, frozenset[str]],
    *,
    chunker: str = "structure",
    cap: int = 1200,
    name_finder: pii.NameFinder | None = None,
    source_uri: str = "",
    licence: str = "",
) -> IngestResult:
    started = time.perf_counter()
    digest = content_hash(data)
    doc_id = str(entry.get("id") or f"unnamed-{digest[:12]}")
    run_id = lineage.new_run_id()
    source = lineage.dataset(
        "file", source_uri or doc_id, sha256=digest, licence=licence or "unknown", source=str(entry.get("source", ""))
    )
    result = IngestResult(doc_id=doc_id, status=QUARANTINED, content_hash=digest, chunker=chunker)
    result.events.append(lineage.run_event("START", "ingest", run_id, inputs=[source]))

    meta, issues = validate(entry, tenants)
    result.meta = meta
    result.issues.extend(issues)
    if meta is not None:
        try:
            parsed = parse_bytes(data, suffix)
        except ValueError as error:
            result.issues.append(Issue("Q3_CATALOGUE", str(error)))
        else:
            outcome = quality.check(quality.Candidate(meta, parsed, digest, len(data)), index)
            result.issues.extend(outcome.issues)
            if outcome.passed:
                redaction = pii.redact(parsed.text, names_for(meta, name_finder))
                result.redactions = redaction.counts
                pieces = make_chunks(redaction.text, chunker, cap)
                result.chunks = [
                    ChunkOut(piece.ordinal, piece.text, piece.section, injection.is_untrusted(piece.text))
                    for piece in pieces
                ]
                empty = quality.check_chunks(len(result.chunks))
                if empty is not None:
                    result.issues.append(empty)
                    result.chunks = []

    if result.issues:
        result.chunks = []
        output = lineage.dataset(
            "stage16.quarantine", doc_id, status=QUARANTINED, reasons=sorted({i.code for i in result.issues})
        )
        result.events.append(lineage.run_event("FAIL", "ingest", run_id, inputs=[source], outputs=[output]))
    else:
        result.status = INDEXED
        result.version_id = version_id(doc_id, digest)
        untrusted = sum(1 for chunk in result.chunks if chunk.untrusted_instructions)
        short = sum(1 for chunk in result.chunks if len(chunk.text) < quality.SHORT_SECTION_CHARS)
        result.warnings = quality.warnings(result.redactions, untrusted, short)
        output = lineage.dataset(
            "stage16.index",
            doc_id,
            version_id=result.version_id,
            chunks=len(result.chunks),
            chunker=chunker,
            status=INDEXED,
            redactions=result.redactions,
            reasons=sorted({w.code for w in result.warnings}),
        )
        result.events.append(lineage.run_event("COMPLETE", "ingest", run_id, inputs=[source], outputs=[output]))
    result.seconds = time.perf_counter() - started
    return result
