"""API v1 (ADR 0003). Contract: ``docs/openapi.json`` (checked in CI by ``scripts/export_openapi.py --check``).

    POST   /v1/search            app key: search as one of the key's (property, role) pairs
    POST   /v1/documents         admin key: ingest one document with its catalogue entry
    GET    /v1/documents/{id}    admin key: indexed / quarantined / forgotten, ids and counts only
    DELETE /v1/documents/{id}    admin key: forget (whole family by default; ``scope=version`` for one)
    GET    /v1/lineage/{id}      admin key: the document's lineage events
    GET    /v1/health            no key

Run: ``uvicorn kplatform.api:app_from_env --factory`` (docker-compose does this).
"""

from __future__ import annotations

import base64
import binascii
import logging
import os
from pathlib import PurePosixPath
from typing import Any, Literal

from fastapi import Depends, FastAPI, Header, Request
from fastapi.responses import JSONResponse
from pydantic import BaseModel, ConfigDict, Field

from kplatform import config, keys, models
from kplatform.keys import AppKey, AuthError, KeyDirectory, RateLimiter
from kplatform.search import MAX_QUERY_CHARS, Searcher
from kplatform.service import Platform
from kplatform.telemetry import Telemetry

API_VERSION = "1.0.0"
LOG = logging.getLogger("kplatform.api")
MAX_DOCUMENT_BYTES = 20 * 1024 * 1024


class SearchRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    query: str = Field(min_length=1, max_length=MAX_QUERY_CHARS)
    property: str = Field(min_length=1, max_length=64)
    role: str = Field(min_length=1, max_length=32)
    k: int = Field(default=5, ge=1, le=20)
    mode: Literal["hybrid", "no_rerank", "bm25", "vector"] = "hybrid"


class SearchHit(BaseModel):
    rank: int
    chunk_id: int
    doc_id: str
    family: str
    version_id: str
    effective: str
    source: str
    classification: str
    trust: str
    section: list[str]
    text: str
    untrusted_instructions: bool
    bm25_rank: int | None
    vector_rank: int | None
    rerank_score: float | None


class SearchResponse(BaseModel):
    mode: str
    count: int
    cached: bool
    results: list[SearchHit]


class IngestRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entry: dict[str, Any]
    filename: str = Field(min_length=1, max_length=200)
    content_base64: str = Field(min_length=1)


class IngestResponse(BaseModel):
    doc_id: str
    status: str
    version_id: str | None
    reasons: list[str]
    warnings: list[str]
    chunks: int
    embedded: int
    redactions: dict[str, int]


class ForgetResponse(BaseModel):
    forgotten: list[str]
    now_current: list[str]


class ErrorBody(BaseModel):
    error: str
    message: str


def error(status: int, code: str, message: str) -> JSONResponse:
    return JSONResponse(status_code=status, content={"error": code, "message": message})


def create_app(
    platform: Platform,
    directory: KeyDirectory,
    telemetry: Telemetry | None = None,
    limiter: RateLimiter | None = None,
) -> FastAPI:
    telemetry = telemetry or Telemetry()
    limiter = limiter or RateLimiter()
    if telemetry.tracer is not None:
        platform.searcher.stage = telemetry.stage
    app = FastAPI(
        # FastAPI's own OpenTelemetry stays off: its server spans carry the URL query string (a forget reason) and
        # other attributes outside telemetry.ALLOWED, and with OpenTelemetry 1.46 it fails on every request.
        telemetry={
            "tracing": False,
            "metrics": False,
            "logs": False,
            "operation_spans": False,
            "auto_configure": False,
        },
        title="Stage 16 knowledge platform",
        version=API_VERSION,
        description="Permission-aware search over a simulated hotel group's documents (synthetic personal data).",
        responses={401: {"model": ErrorBody}, 403: {"model": ErrorBody}, 429: {"model": ErrorBody}},
    )

    @app.exception_handler(AuthError)
    async def _auth_error(_: Request, exc: AuthError) -> JSONResponse:
        return error(exc.status, exc.code, exc.message)

    def caller(authorization: str | None = Header(default=None)) -> AppKey:
        key = directory.authenticate(authorization)
        if not limiter.allow(key):
            raise AuthError(429, "rate_limited", "Too many requests for this key; try again in a minute.")
        return key

    def admin(key: AppKey = Depends(caller)) -> AppKey:
        if not key.admin:
            raise AuthError(403, "admin_only", "This endpoint needs an admin key.")
        return key

    @app.get("/v1/health")
    def health() -> dict[str, str]:
        return {"status": "ok", "api": API_VERSION}

    @app.post("/v1/search", response_model=SearchResponse)
    def search(body: SearchRequest, key: AppKey = Depends(caller)) -> SearchResponse:
        who = key.principal(body.property, body.role)
        with telemetry.span(
            "search",
            {
                "kp.key_id": key.id,
                "kp.tenant": who.tenant,
                "kp.property": who.property,
                "kp.role": who.role,
                "kp.mode": body.mode,
                "kp.k": body.k,
                "kp.query.sha256": telemetry.query_hash(body.query),
                "kp.query.length": len(body.query),
            },
        ) as span:
            result = platform.search(body.query, who, mode=body.mode, k=body.k)
            span.set(
                {
                    "kp.results": len(result.hits),
                    "kp.post_check.removed": result.removed_by_post_check,
                    "kp.cached": result.cached,
                }
            )
        cites = platform.citations(sorted(set(result.doc_ids)))
        hits = []
        for hit in result.hits:
            cite = cites.get(hit.chunk.doc_id)
            if cite is None:  # forgotten between search and citation: never return it
                continue
            hits.append(
                SearchHit(
                    rank=len(hits) + 1,
                    chunk_id=hit.chunk.chunk_id,
                    doc_id=hit.chunk.doc_id,
                    section=list(hit.chunk.section),
                    text=hit.chunk.text,
                    untrusted_instructions=hit.chunk.untrusted_instructions,
                    bm25_rank=hit.bm25_rank,
                    vector_rank=hit.vector_rank,
                    rerank_score=hit.rerank_score,
                    **cite,
                )
            )
        return SearchResponse(mode=result.mode, count=len(hits), cached=result.cached, results=hits)

    @app.post("/v1/documents", response_model=IngestResponse, responses={400: {"model": ErrorBody}})
    def add_document(body: IngestRequest, key: AppKey = Depends(admin)) -> Any:
        try:
            data = base64.b64decode(body.content_base64, validate=True)
        except (binascii.Error, ValueError):
            return error(400, "bad_content", "content_base64 is not valid base64.")
        if len(data) > MAX_DOCUMENT_BYTES:
            return error(400, "too_large", "Documents are limited to 20 MB.")
        suffix = PurePosixPath(body.filename).suffix.lower()
        with telemetry.span("ingest", {"kp.key_id": key.id, "kp.doc_id": str(body.entry.get("id", ""))}) as span:
            result, embedded = platform.ingest(body.entry, data, suffix, source_uri=f"upload:{body.filename}")
            span.set(
                {
                    "kp.status": result.status,
                    "kp.reasons": list(result.reasons),
                    "kp.chunks": len(result.chunks),
                    "kp.embedded": embedded,
                }
            )
        return IngestResponse(
            doc_id=result.doc_id,
            status=result.status,
            version_id=result.version_id,
            reasons=list(result.reasons),
            warnings=[w.code for w in result.warnings],
            chunks=len(result.chunks),
            embedded=embedded,
            redactions=dict(result.redactions),
        )

    @app.get("/v1/documents/{doc_id}", responses={404: {"model": ErrorBody}})
    def document_status(doc_id: str, key: AppKey = Depends(admin)) -> Any:
        found = platform.status(doc_id)
        return found if found is not None else error(404, "not_found", "No such document.")

    @app.delete("/v1/documents/{doc_id}", response_model=ForgetResponse, responses={404: {"model": ErrorBody}})
    def forget(
        doc_id: str, reason: str, scope: Literal["family", "version"] = "family", key: AppKey = Depends(admin)
    ) -> Any:
        if not reason.strip():
            return error(400, "reason_required", "A reason is required to forget a document.")
        with telemetry.span("forget", {"kp.key_id": key.id, "kp.doc_id": doc_id, "kp.scope": scope}) as span:
            done = platform.forget(doc_id, reason, scope)
            span.set({"kp.forgotten": len(done.doc_ids) if done else 0})
        if done is None:
            return error(404, "not_found", "No such document.")
        LOG.info("forgot %s (scope %s, %d version(s))", doc_id, scope, len(done.doc_ids))
        return ForgetResponse(forgotten=done.doc_ids, now_current=done.now_current)

    @app.get("/v1/lineage/{doc_id}", responses={404: {"model": ErrorBody}})
    def lineage(doc_id: str, key: AppKey = Depends(admin)) -> Any:
        events = platform.lineage(doc_id)
        return {"doc_id": doc_id, "events": events} if events else error(404, "not_found", "No lineage events.")

    return app


def app_from_env() -> FastAPI:  # pragma: no cover - wiring only; exercised by docker-compose
    from kplatform.store import PgStore, is_local_dsn

    dsn = os.environ["KP_DATABASE_URL"]
    if not is_local_dsn(dsn) and os.environ.get("KP_ALLOW_REMOTE_DB") != "1":
        raise RuntimeError("KP_DATABASE_URL is not local; set KP_ALLOW_REMOTE_DB=1 to allow it")
    cfg = config.load()
    store = PgStore(dsn)
    store.init_schema()
    embedder = models.FastEmbedder(cfg.embedding, cfg.embedding_dim, cfg.query_instruction)
    searcher = Searcher(store, embedder, models.FastReranker(cfg.reranker), cfg.search)
    name_finder = None
    if os.environ.get("KP_NER", "1") == "1":
        from kplatform import ner

        name_finder = ner.find_names if ner.available() else None
    platform = Platform(store, searcher, embedder, name_finder=name_finder)
    return create_app(platform, keys.load_keys(os.environ), Telemetry.from_env())
