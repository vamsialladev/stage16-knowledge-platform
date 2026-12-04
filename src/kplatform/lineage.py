"""OpenLineage-style run events for ingest, re-index and deletion (ADR 0016).

Field names follow the OpenLineage spec, schema revision 2-0-2 (``eventType``, ``eventTime``, ``run.runId``,
``job.namespace``/``job.name``, ``inputs``, ``outputs``, ``producer``, ``schemaURL``). Facets carry ids, hashes,
counts and model names only: never document text. Events are validated against ``schemas/lineage-event.json``.
"""

from __future__ import annotations

import json
import uuid
from datetime import UTC, datetime
from pathlib import Path

SCHEMA = Path(__file__).resolve().parents[2] / "schemas" / "lineage-event.json"
NAMESPACE = "stage16"
PRODUCER = "https://github.com/vamsialladev/stage16-knowledge-platform"
SCHEMA_URL = "https://openlineage.io/spec/2-0-2/OpenLineage.json#/$defs/RunEvent"
JOBS = frozenset({"ingest", "reindex", "forget"})
EVENT_TYPES = frozenset({"START", "COMPLETE", "FAIL"})


def new_run_id() -> str:
    return str(uuid.uuid4())


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="milliseconds").replace("+00:00", "Z")


def dataset(namespace: str, name: str, **facets: object) -> dict:
    return {"namespace": namespace, "name": name, "facets": {"stage16": dict(facets)} if facets else {}}


def run_event(
    event_type: str,
    job: str,
    run_id: str,
    inputs: list[dict] | None = None,
    outputs: list[dict] | None = None,
    event_time: str | None = None,
) -> dict:
    if event_type not in EVENT_TYPES:
        raise ValueError(f"unknown event type {event_type!r}")
    if job not in JOBS:
        raise ValueError(f"unknown job {job!r}")
    return {
        "eventType": event_type,
        "eventTime": event_time or now(),
        "run": {"runId": run_id},
        "job": {"namespace": NAMESPACE, "name": job},
        "inputs": inputs or [],
        "outputs": outputs or [],
        "producer": PRODUCER,
        "schemaURL": SCHEMA_URL,
    }


def forget_events(doc_id: str, content_hash: str, reason: str) -> list[dict]:
    """START and COMPLETE for "forget this document": the id, the content hash and a short reason; no text."""
    run_id = new_run_id()
    target = dataset("stage16.index", doc_id, sha256=content_hash, status="forgotten", reason=reason[:80])
    return [
        run_event("START", "forget", run_id, inputs=[target]),
        run_event("COMPLETE", "forget", run_id, inputs=[target]),
    ]


def load_schema(path: Path = SCHEMA) -> dict:
    return json.loads(path.read_text(encoding="utf-8"))


def validate(event: dict, schema: dict | None = None) -> None:
    """Raise ``jsonschema.ValidationError`` if the event does not match the checked-in schema."""
    import jsonschema

    jsonschema.validate(event, schema or load_schema())
