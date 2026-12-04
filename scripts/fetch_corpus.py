"""Download the real public documents listed in data/public/manifest.toml and check their SHA-256.

    python scripts/fetch_corpus.py            # download what is missing, verify every pinned hash
    python scripts/fetch_corpus.py --pin      # first fetch only: write the hashes of files whose hash is empty

A file whose hash differs from the pinned one is moved aside and the run fails: the publisher changed the
document, so the evaluation would no longer be about the registered text. Re-pinning is a reviewed commit.

The network is used here and in nowhere else that tests touch. Tests read only the manifest.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import sys
import time
import tomllib
import urllib.request
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MANIFEST = ROOT / "data" / "public" / "manifest.toml"
RAW = ROOT / "data" / "public" / "raw"
USER_AGENT = "stage16-knowledge-platform corpus fetcher (research; public-domain documents)"
SUFFIX = {"pdf": ".pdf", "html": ".html"}


def load_manifest(path: Path = MANIFEST) -> list[dict[str, str]]:
    with path.open("rb") as handle:
        return list(tomllib.load(handle)["document"])


def local_path(doc: dict[str, str], raw: Path = RAW) -> Path:
    return raw / f"{doc['id']}{SUFFIX[doc['format']]}"


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def download(url: str, target: Path) -> None:
    if not url.startswith("https://"):
        raise ValueError(f"only https URLs are fetched: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 - https checked above
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 - https checked above
        data = response.read()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(data)


def pin_hashes(text: str, hashes: dict[str, str]) -> str:
    """The manifest text with ``sha256 = ""`` filled in for each id in ``hashes`` (only empty ones)."""
    for doc_id, digest in hashes.items():
        pattern = re.compile(rf'(id = "{re.escape(doc_id)}"(?:\n(?!\[\[)[^\n]*)*?\nsha256 = )""')
        text, count = pattern.subn(rf'\g<1>"{digest}"', text)
        if count != 1:
            raise ValueError(f"could not pin {doc_id}")
    return text


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--pin", action="store_true", help="write hashes for entries whose sha256 is empty")
    parser.add_argument("--raw", type=Path, default=RAW)
    args = parser.parse_args(argv)

    problems: list[str] = []
    new_pins: dict[str, str] = {}
    for doc in load_manifest():
        target = local_path(doc, args.raw)
        if not target.exists():
            print(f"fetch {doc['id']} <- {doc['url']}")
            download(doc["url"], target)
            time.sleep(1)
        digest = sha256_of(target)
        size = target.stat().st_size
        if not doc["sha256"]:
            if args.pin:
                new_pins[doc["id"]] = digest
                print(f"pin   {doc['id']} {digest} ({size:,} bytes)")
            else:
                problems.append(f"{doc['id']}: no pinned hash (run with --pin once, then commit the manifest)")
        elif digest != doc["sha256"]:
            aside = target.with_suffix(target.suffix + ".mismatch")
            target.replace(aside)
            problems.append(f"{doc['id']}: hash changed ({digest}); moved to {aside.name}")
        else:
            print(f"ok    {doc['id']} ({size:,} bytes)")
    if new_pins:
        MANIFEST.write_text(pin_hashes(MANIFEST.read_text(encoding="utf-8"), new_pins), encoding="utf-8")
    for problem in problems:
        print(f"FAIL  {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
