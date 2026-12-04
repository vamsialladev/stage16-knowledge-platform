"""Check (and, when missing, download) the real public documents listed in data/public/manifest.toml.

    python scripts/fetch_corpus.py            # verify every pinned hash; download only files that are missing
    python scripts/fetch_corpus.py --pin      # first fetch only: write the hashes of files whose hash is empty
    python scripts/fetch_corpus.py --raw DIR  # re-download into an empty folder: did a publisher change a file?

The six documents are public domain and committed in data/public/raw/, so CI only verifies them: the agencies'
servers turned CI runners away intermittently (FDA answered 401 in run 47415106141 after serving the same file in
the run before).

A file whose hash differs from the pinned one is moved aside and the run fails: the publisher changed the
document, so the evaluation would no longer be about the registered text. Re-pinning is a reviewed commit.

What is stored and hashed: a PDF's bytes; for an HTML page, only the text of its ``<main>`` element (scripts and
styles removed, tags stripped, entities decoded, whitespace collapsed), saved as ``<id>.txt``. The raw page is not
kept: the FTC page embeds per-render Drupal view ids, so its bytes differ between fetches (CI run 47413810430), and
its page settings carry a public per-render "theme_token" that secret scanners flag (pre-push hook, 2026-12-04).

The network is used here and nowhere else; tests never reach it (tests/conftest.py blocks sockets).
"""

from __future__ import annotations

import argparse
import hashlib
import html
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
SUFFIX = {"pdf": ".pdf", "html": ".txt"}  # an HTML page is stored as its main text


def load_manifest(path: Path = MANIFEST) -> list[dict[str, str]]:
    with path.open("rb") as handle:
        return list(tomllib.load(handle)["document"])


def local_path(doc: dict[str, str], raw: Path = RAW) -> Path:
    return raw / f"{doc['id']}{SUFFIX[doc['format']]}"


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def html_main_text(source: str) -> str:
    """The visible text of the page's ``<main>`` element (the whole page if it has none), whitespace collapsed."""
    found = re.search(r"<main\b.*?</main>", source, re.S | re.I)
    body = found.group(0) if found else source
    body = re.sub(r"<(script|style)\b[^>]*>.*?</\1>", " ", body, flags=re.S | re.I)
    body = re.sub(r"<[^>]+>", " ", body)
    return re.sub(r"\s+", " ", html.unescape(body)).strip()


def stored_bytes(fmt: str, data: bytes) -> bytes:
    """What is kept for a downloaded file: a PDF as is, an HTML page as its main text (UTF-8, no trailing newline)."""
    if fmt == "html":
        return html_main_text(data.decode("utf-8", errors="replace")).encode("utf-8")
    return data


def download(url: str, target: Path, fmt: str = "pdf") -> None:
    if not url.startswith("https://"):
        raise ValueError(f"only https URLs are fetched: {url}")
    request = urllib.request.Request(url, headers={"User-Agent": USER_AGENT})  # noqa: S310 - https checked above
    with urllib.request.urlopen(request, timeout=120) as response:  # noqa: S310 - https checked above
        data = response.read()
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(stored_bytes(fmt, data))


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
            download(doc["url"], target, doc["format"])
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
            problems.append(f"{doc['id']}: hash changed ({digest}, {size:,} bytes); moved to {aside.name}")
        else:
            print(f"ok    {doc['id']} ({size:,} bytes)")
    if new_pins:
        text = pin_hashes(MANIFEST.read_text(encoding="utf-8"), new_pins)
        MANIFEST.write_text(text, encoding="utf-8", newline="\n")
    for problem in problems:
        print(f"FAIL  {problem}", file=sys.stderr)
    return 1 if problems else 0


if __name__ == "__main__":
    raise SystemExit(main())
