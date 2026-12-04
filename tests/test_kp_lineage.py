from __future__ import annotations

import jsonschema
import pytest

from kplatform import lineage


def event(**changes: object) -> dict:
    base = lineage.run_event(
        "COMPLETE",
        "ingest",
        lineage.new_run_id(),
        inputs=[lineage.dataset("file", "data/x.md", sha256="a" * 64, licence="MIT", source="stage16")],
        outputs=[lineage.dataset("stage16.index", "x", version_id="x@aaaaaaaaaaaa", chunks=3, status="indexed")],
    )
    base.update(changes)
    return base


def test_a_complete_event_matches_the_schema_and_openlineage_names() -> None:
    built = event()
    lineage.validate(built)
    assert built["job"] == {"namespace": "stage16", "name": "ingest"}
    assert built["schemaURL"].startswith("https://openlineage.io/spec/2-0-2/")
    assert built["eventTime"].endswith("Z")


@pytest.mark.parametrize(
    "changes",
    [
        {"text": "the document body"},
        {"eventType": "RUNNING"},
        {"run": {"runId": "not-a-uuid"}},
        {"outputs": [{"namespace": "x", "name": "y", "facets": {"stage16": {"snippet": "Dogs are welcome"}}}]},
        {"outputs": [{"namespace": "x", "name": "y", "facets": {"stage16": {"reasons": ["free text reason"]}}}]},
    ],
)
def test_the_schema_refuses_text_and_unknown_fields(changes: dict) -> None:
    with pytest.raises(jsonschema.ValidationError):
        lineage.validate(event(**changes))


def test_unknown_job_or_type_is_refused_before_the_schema() -> None:
    with pytest.raises(ValueError, match="job"):
        lineage.run_event("START", "train", lineage.new_run_id())
    with pytest.raises(ValueError, match="event type"):
        lineage.run_event("ABORT", "ingest", lineage.new_run_id())


def test_a_dataset_without_facets() -> None:
    assert lineage.dataset("file", "x") == {"namespace": "file", "name": "x", "facets": {}}
