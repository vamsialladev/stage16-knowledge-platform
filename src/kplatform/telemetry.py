"""OpenTelemetry traces with no document text and no query text (ADR 0005).

Only the attributes in ``ALLOWED`` can be set; anything else is dropped and counted. The query is recorded as a
salted SHA-256 (``KP_TRACE_SALT``, or a random salt per process) and its length. Exporters: in-memory in tests, OTLP
to the local Jaeger in docker-compose (``OTEL_EXPORTER_OTLP_ENDPOINT``), none otherwise.
"""

from __future__ import annotations

import hashlib
import os
import secrets
from collections.abc import Iterator, Mapping
from contextlib import contextmanager
from typing import Any

ALLOWED = frozenset(
    {
        "kp.key_id",
        "kp.tenant",
        "kp.property",
        "kp.role",
        "kp.mode",
        "kp.k",
        "kp.query.sha256",
        "kp.query.length",
        "kp.results",
        "kp.post_check.removed",
        "kp.cached",
        "kp.doc_id",
        "kp.status",
        "kp.reasons",
        "kp.chunks",
        "kp.embedded",
        "kp.forgotten",
        "kp.scope",
        "kp.duration_ms",
        "kp.http.status",
    }
)


class Telemetry:
    def __init__(self, exporter: Any | None = None, salt: str | None = None) -> None:
        self.salt = salt or os.environ.get("KP_TRACE_SALT") or secrets.token_hex(16)
        self.dropped = 0
        self.tracer: Any = None
        if exporter is not None:
            from opentelemetry.sdk.resources import Resource
            from opentelemetry.sdk.trace import TracerProvider
            from opentelemetry.sdk.trace.export import SimpleSpanProcessor

            provider = TracerProvider(resource=Resource.create({"service.name": "kplatform"}))
            provider.add_span_processor(SimpleSpanProcessor(exporter))
            self.provider = provider
            self.tracer = provider.get_tracer("kplatform")

    @classmethod
    def from_env(cls) -> Telemetry:
        endpoint = os.environ.get("OTEL_EXPORTER_OTLP_ENDPOINT", "")
        if not endpoint:
            return cls()
        from opentelemetry.exporter.otlp.proto.http.trace_exporter import OTLPSpanExporter

        return cls(OTLPSpanExporter(endpoint=endpoint.rstrip("/") + "/v1/traces"))

    def query_hash(self, query: str) -> str:
        return hashlib.sha256((self.salt + query).encode("utf-8")).hexdigest()

    def clean(self, attributes: Mapping[str, Any]) -> dict[str, Any]:
        kept = {}
        for name, value in attributes.items():
            if name in ALLOWED and value is not None:
                kept[name] = value
            else:
                self.dropped += 1
        return kept

    @contextmanager
    def span(self, name: str, attributes: Mapping[str, Any] | None = None) -> Iterator[SpanHandle]:
        if self.tracer is None:
            yield SpanHandle(None, self)
            return
        with self.tracer.start_as_current_span(name, attributes=self.clean(attributes or {})) as span:
            yield SpanHandle(span, self)

    def stage(self, name: str) -> Any:
        """A child span for one search stage (``Searcher(stage=...)``): its name and duration only."""
        return self.span(f"search.{name}")


class SpanHandle:
    def __init__(self, span: Any, telemetry: Telemetry) -> None:
        self.span = span
        self.telemetry = telemetry

    def set(self, attributes: Mapping[str, Any]) -> None:
        if self.span is not None:
            self.span.set_attributes(self.telemetry.clean(attributes))
