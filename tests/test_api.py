"""API v1 on the in-memory backend (laptop and CI): authentication, key binding, rate limits, errors, and the
telemetry rule (no query text and no document text on any span or log line, ADR 0005, mark S7).

The write endpoints (ingest, forget, status, lineage) against Postgres are in ``test_api_pg.py``."""

from __future__ import annotations

import json
import logging
import re
from pathlib import Path
from typing import Any

import pytest

pytest.importorskip("fastapi")
pytest.importorskip("opentelemetry.sdk")

from fastapi.testclient import TestClient
from opentelemetry.sdk.trace.export.in_memory_span_exporter import InMemorySpanExporter

from eval import oracle
from kplatform import keys, text
from kplatform.api import create_app
from kplatform.config import SearchConfig
from kplatform.keys import AppKey, KeyDirectory, RateLimiter
from kplatform.search import Searcher
from kplatform.service import Forgotten
from kplatform.telemetry import ALLOWED, Telemetry
from tests.fakes import HashEmbedder, OverlapReranker, hotel_index

ROOT = Path(__file__).resolve().parent.parent
DEV = [json.loads(line) for line in (ROOT / "eval" / "queries_dev.jsonl").read_text(encoding="utf-8").splitlines()]
CATALOG = oracle.load()
TENANT_PROPERTIES = {"tenant-a": ["beach-resort", "mountain-lodge"], "tenant-b": ["lakeview-inn"]}


def key(key_id: str, tenant: str, roles: list[str], properties: list[str], admin: bool = False, rpm: int = 1000):
    return AppKey(
        key_id, tenant, frozenset(roles), frozenset(properties), admin, (keys.hash_key(f"secret-{key_id}"),), rpm
    )


def bearer(key_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer secret-{key_id}"}


DIRECTORY = KeyDirectory(
    [
        *(key(f"{t}-{r}", t, [r], props) for t, props in TENANT_PROPERTIES.items() for r in sorted(keys.ROLES)),
        key("guest-beach-only", "tenant-a", ["guest"], ["beach-resort"]),
        key("admin", "platform", [], [], admin=True),
        key("slow", "tenant-a", ["guest"], ["beach-resort"], rpm=2),
    ]
)


class FakePlatform:
    """The search half is real (Searcher over the in-memory hotel index); writes are recorded, not performed."""

    def __init__(self) -> None:
        self.searcher = Searcher(hotel_index(), HashEmbedder(), OverlapReranker(), SearchConfig())
        self.forgotten: list[tuple[str, str, str]] = []

    def search(self, query: str, who: Any, mode: str = "hybrid", k: int | None = None):
        return self.searcher.search(query, who, mode=mode, k=k)

    def citations(self, doc_ids: list[str]) -> dict[str, dict]:
        found = {}
        for doc_id in doc_ids:
            doc = CATALOG[doc_id]
            found[doc_id] = {
                "family": doc["family"],
                "version_id": f"{doc_id}@test",
                "effective": str(doc["effective"]),
                "source": doc["source"],
                "classification": doc["classification"],
                "trust": doc["trust"],
            }
        return found

    def status(self, doc_id: str) -> dict | None:
        return {"doc_id": doc_id, "state": "indexed"} if doc_id in CATALOG else None

    def lineage(self, doc_id: str) -> list[dict]:
        return [{"eventType": "COMPLETE"}] if doc_id in CATALOG else []

    def forget(self, doc_id: str, reason: str, scope: str = "family") -> Forgotten | None:
        if doc_id not in CATALOG:
            return None
        self.forgotten.append((doc_id, reason, scope))
        return Forgotten([doc_id], [])


@pytest.fixture
def exporter() -> InMemorySpanExporter:
    return InMemorySpanExporter()


@pytest.fixture
def client(exporter: InMemorySpanExporter) -> TestClient:
    telemetry = Telemetry(exporter, salt="test-salt")
    return TestClient(create_app(FakePlatform(), DIRECTORY, telemetry, RateLimiter()))


def search_body(query: str = "pool hours", prop: str = "beach-resort", role: str = "guest", **extra: Any) -> dict:
    return {"query": query, "property": prop, "role": role, **extra}


def test_health_needs_no_key(client: TestClient) -> None:
    assert client.get("/v1/health").json() == {"status": "ok", "api": "1.0.0"}


@pytest.mark.parametrize(
    "headers", [{}, {"Authorization": "secret-tenant-a-guest"}, {"Authorization": "Bearer "}, bearer("nobody")]
)
def test_every_authentication_failure_looks_the_same(client: TestClient, headers: dict) -> None:
    response = client.post("/v1/search", json=search_body(), headers=headers)
    assert response.status_code == 401
    assert response.json() == {"error": "unauthenticated", "message": "A valid API key is required."}


@pytest.mark.parametrize(
    ("key_id", "prop", "role", "code"),
    [
        ("guest-beach-only", "mountain-lodge", "guest", "property_not_bound"),
        ("tenant-a-guest", "beach-resort", "manager", "role_not_bound"),
        ("tenant-b-hr", "beach-resort", "hr", "property_not_bound"),  # another tenant's property name
        ("admin", "beach-resort", "guest", "admin_key"),
    ],
)
def test_a_key_cannot_widen_its_own_access(client: TestClient, key_id: str, prop: str, role: str, code: str) -> None:
    response = client.post("/v1/search", json=search_body(prop=prop, role=role), headers=bearer(key_id))
    assert response.status_code == 403 and response.json()["error"] == code


def test_search_returns_citable_results_the_oracle_allows(client: TestClient) -> None:
    response = client.post("/v1/search", json=search_body("late checkout fee"), headers=bearer("tenant-a-guest"))
    assert response.status_code == 200
    body = response.json()
    assert body["count"] == len(body["results"]) > 0
    who = oracle.Principal("tenant-a", "beach-resort", "guest")
    for rank, hit in enumerate(body["results"], start=1):
        assert hit["rank"] == rank
        assert not oracle.is_leak(hit["doc_id"], who, CATALOG)
        assert {"family", "version_id", "effective", "source", "classification", "section"} <= set(hit)


@pytest.mark.parametrize(
    "body",
    [
        search_body(query=""),
        search_body(query="x" * 1001),
        search_body(k=0),
        search_body(k=21),
        search_body(mode="everything"),
        search_body(tenant="tenant-b"),  # the tenant comes from the key, never the body
    ],
)
def test_bad_search_bodies_are_refused(client: TestClient, body: dict) -> None:
    assert client.post("/v1/search", json=body, headers=bearer("tenant-a-guest")).status_code == 422


def test_rate_limit_per_key(client: TestClient) -> None:
    codes = [client.post("/v1/search", json=search_body(), headers=bearer("slow")).status_code for _ in range(3)]
    assert codes == [200, 200, 429]
    assert client.post("/v1/search", json=search_body(), headers=bearer("tenant-a-guest")).status_code == 200


@pytest.mark.parametrize(
    ("method", "path"),
    [
        ("get", "/v1/documents/a-br-spa-menu"),
        ("delete", "/v1/documents/a-br-spa-menu?reason=test"),
        ("get", "/v1/lineage/a-br-spa-menu"),
        ("post", "/v1/documents"),
    ],
)
def test_admin_endpoints_refuse_app_keys(client: TestClient, method: str, path: str) -> None:
    kwargs: dict[str, Any] = {"headers": bearer("tenant-a-manager")}
    if method == "post":
        kwargs["json"] = {"entry": {}, "filename": "x.md", "content_base64": "eA=="}
    assert getattr(client, method)(path, **kwargs).status_code == 403


def test_admin_status_lineage_and_forget(client: TestClient) -> None:
    admin = bearer("admin")
    assert client.get("/v1/documents/a-br-spa-menu", headers=admin).json()["state"] == "indexed"
    assert client.get("/v1/documents/nope", headers=admin).status_code == 404
    assert client.get("/v1/lineage/a-br-spa-menu", headers=admin).json()["events"]
    assert client.get("/v1/lineage/nope", headers=admin).status_code == 404
    assert client.delete("/v1/documents/a-br-spa-menu?reason=%20", headers=admin).status_code == 400
    assert client.delete("/v1/documents/a-br-spa-menu", headers=admin).status_code == 422  # reason is required
    done = client.delete("/v1/documents/a-br-spa-menu?reason=owner%20request&scope=version", headers=admin)
    assert done.json() == {"forgotten": ["a-br-spa-menu"], "now_current": []}
    assert client.delete("/v1/documents/nope?reason=x", headers=admin).status_code == 404


def test_ingest_refuses_bad_base64(client: TestClient) -> None:
    body = {"entry": {"id": "x"}, "filename": "x.md", "content_base64": "not base64!"}
    response = client.post("/v1/documents", json=body, headers=bearer("admin"))
    assert response.status_code == 400 and response.json()["error"] == "bad_content"


def runs_of(source: str, n: int = 8) -> set[str]:
    tokens = re.findall(r"[a-z0-9]+", text.fold(source))
    return {" ".join(tokens[i : i + n]) for i in range(len(tokens) - n + 1)}


def test_no_query_or_document_text_on_any_span_or_log_line(
    client: TestClient, exporter: InMemorySpanExporter, caplog: pytest.LogCaptureFixture
) -> None:
    """S7: every dev query through the API; spans and log lines may carry ids, counts, hashes and durations only."""
    caplog.set_level(logging.DEBUG)
    returned_texts: list[str] = []
    for query in DEV:
        p = query["principal"]
        if p["tenant"] not in TENANT_PROPERTIES:
            continue
        response = client.post(
            "/v1/search",
            json=search_body(query["query"], p["property"], p["role"]),
            headers=bearer(f"{p['tenant']}-{p['role']}"),
        )
        assert response.status_code == 200, query["id"]
        returned_texts += [hit["text"] for hit in response.json()["results"]]
    spans = exporter.get_finished_spans()
    assert {span.name for span in spans} >= {"search", "search.keyword", "search.vector", "search.rerank"}
    values = [str(value) for span in spans for value in span.attributes.values()]
    values += [record.getMessage() for record in caplog.records]
    assert all(name in ALLOWED for span in spans for name in span.attributes)
    document_runs = set().union(*(runs_of(t) for t in returned_texts))
    assert document_runs, "the queries returned text to check against"
    for value in values:
        for query in DEV:
            assert query["query"] not in value
        assert not (runs_of(value) & document_runs), value


def test_the_query_is_hashed_with_the_salt() -> None:
    telemetry = Telemetry(salt="a")
    assert telemetry.query_hash("pool") != Telemetry(salt="b").query_hash("pool")
    assert len(telemetry.query_hash("pool")) == 64
    assert telemetry.clean({"kp.tenant": "x", "query": "pool", "kp.k": None}) == {"kp.tenant": "x"}
    assert telemetry.dropped == 2


def test_load_keys_reads_hashes_from_the_environment(tmp_path: Path) -> None:
    directory = keys.load_keys({"KP_KEY_A_GUEST_APP": "s3cret"})
    assert directory.authenticate("Bearer s3cret").id == "a-guest-app"
    assert directory.keys["b-app"].key_hashes == ()  # no variable set: cannot authenticate
    bad = tmp_path / "keys.toml"
    bad.write_text('[keys.x]\ntenant = "tenant-a"\nroles = ["guest"]\nproperties = ["*"]\n', encoding="utf-8")
    with pytest.raises(ValueError):
        keys.load_keys({}, bad)


def test_rate_limiter_window_slides() -> None:
    now = [0.0]
    limiter = RateLimiter(clock=lambda: now[0])
    slow = key("s", "tenant-a", ["guest"], ["beach-resort"], rpm=1)
    assert limiter.allow(slow) and not limiter.allow(slow)
    now[0] = 60.0
    assert limiter.allow(slow)
