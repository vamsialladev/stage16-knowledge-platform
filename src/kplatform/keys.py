"""API keys bound to one tenant, a fixed set of roles and a fixed set of properties (ADR 0003).

Pattern reused from Stage 12's gateway (``aiplatform/tenants.py``): only SHA-256 hashes of keys are held; the key
itself comes from the environment (``KP_KEY_<ID>``), never from a file; every authentication failure gives the same
401; each comparison is constant-time and none stops early. New here: a key names the properties and roles it may act
for, and a request cannot widen them. Admin keys (ingest, forget, status, lineage) are separate from app keys.
"""

from __future__ import annotations

import hashlib
import hmac
import time
import tomllib
from collections import deque
from collections.abc import Callable, Iterable, Mapping
from dataclasses import dataclass
from pathlib import Path

from kplatform.access import ROLES, Principal

KEYS = Path(__file__).resolve().parents[2] / "config" / "keys.toml"
BEARER = "Bearer "


class AuthError(Exception):
    def __init__(self, status: int, code: str, message: str) -> None:
        super().__init__(message)
        self.status = status
        self.code = code
        self.message = message


def unauthenticated() -> AuthError:
    return AuthError(401, "unauthenticated", "A valid API key is required.")


def hash_key(key: str) -> str:
    return hashlib.sha256(key.encode("utf-8")).hexdigest()


def env_name(key_id: str) -> str:
    return "KP_KEY_" + key_id.upper().replace("-", "_")


@dataclass(frozen=True)
class AppKey:
    id: str
    tenant: str
    roles: frozenset[str]
    properties: frozenset[str]
    admin: bool
    key_hashes: tuple[str, ...]
    requests_per_minute: int

    def principal(self, property_: str, role: str) -> Principal:
        """The principal this key may act as, or a 403. The caller cannot widen its own access."""
        if self.admin:
            raise AuthError(403, "admin_key", "Admin keys ingest and forget; they do not search.")
        if role not in self.roles:
            raise AuthError(403, "role_not_bound", "This key is not bound to that role.")
        if property_ not in self.properties:
            raise AuthError(403, "property_not_bound", "This key is not bound to that property.")
        return Principal(self.tenant, property_, role)


class KeyDirectory:
    def __init__(self, keys: Iterable[AppKey]) -> None:
        self.keys: dict[str, AppKey] = {}
        for key in keys:
            if key.id in self.keys:
                raise ValueError(f"duplicate key id {key.id}")
            self.keys[key.id] = key

    def authenticate(self, authorization: str | None) -> AppKey:
        if authorization is None or not authorization.startswith(BEARER):
            raise unauthenticated()
        presented = authorization[len(BEARER) :].strip()
        if not presented:
            raise unauthenticated()
        digest = hash_key(presented)
        found: AppKey | None = None
        for key in self.keys.values():
            for stored in key.key_hashes:
                if hmac.compare_digest(stored, digest):
                    found = key
        if found is None:
            raise unauthenticated()
        return found


def load_keys(env: Mapping[str, str], path: Path = KEYS) -> KeyDirectory:
    """Key records from TOML; secrets from the environment. A record whose key is not set cannot authenticate."""
    raw = tomllib.loads(path.read_text(encoding="utf-8"))
    keys: list[AppKey] = []
    for key_id, item in raw.get("keys", {}).items():
        admin = bool(item.get("admin", False))
        roles = frozenset(str(role) for role in item.get("roles", ()))
        properties = frozenset(str(prop) for prop in item.get("properties", ()))
        if not admin and (not roles or not properties or not roles <= ROLES or "*" in properties):
            raise ValueError(f"key {key_id}: an app key names its roles and its properties (no '*')")
        secret = env.get(env_name(key_id), "")
        keys.append(
            AppKey(
                id=key_id,
                tenant=str(item["tenant"]),
                roles=roles,
                properties=properties,
                admin=admin,
                key_hashes=(hash_key(secret),) if secret else (),
                requests_per_minute=int(item.get("requests_per_minute", 60)),
            )
        )
    return KeyDirectory(keys)


class RateLimiter:
    """Requests per key in a sliding 60-second window (in memory; one process)."""

    def __init__(self, clock: Callable[[], float] = time.monotonic) -> None:
        self.clock = clock
        self.seen: dict[str, deque[float]] = {}

    def allow(self, key: AppKey) -> bool:
        now = self.clock()
        window = self.seen.setdefault(key.id, deque())
        while window and now - window[0] >= 60.0:
            window.popleft()
        if len(window) >= key.requests_per_minute:
            return False
        window.append(now)
        return True
