"""Guard for the sealed held-out set and the pre-registered files (ADR 0010, pre-registration 001).

Adapted from Stage 14's ``scripts/check_sealed.py``. It fails when:

* any tracked file sits under ``sealed/`` or looks like a held-out file,
* ``eval/sealed.sha256`` is not exactly one valid hash line for ``heldout_queries.jsonl``, or
* a pre-registered file no longer matches ``eval/pins.sha256``.

With ``--verify DIR`` it also hashes the real sealed file (the private store's clone; never in this repository's CI).
With ``--write-pins`` it (re)writes ``eval/pins.sha256`` from the registered list: only for a new registration.

Hashes are taken over the file with CRLF line endings turned into LF, so a Windows checkout and a Linux runner agree.
"""

from __future__ import annotations

import argparse
import hashlib
import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SEALED_NAMES = frozenset({"heldout_queries.jsonl"})
LINE = re.compile(r"^(?P<sha>[0-9a-f]{64})  (?P<name>[A-Za-z0-9._/-]+)$")
FORBIDDEN = re.compile(r"(^|/)sealed/|heldout.*\.jsonl$|held_out.*\.jsonl$", re.IGNORECASE)

# Registration 001: every file the evaluation's meaning depends on.
REGISTERED = (
    "data/catalog.toml",
    "data/public/manifest.toml",
    "eval/marks.toml",
    "eval/oracle.py",
    "eval/planted_injections.toml",
    "eval/planted_pii.toml",
    "eval/preregistration.md",
    "eval/queries_dev.jsonl",
    "eval/sealed.sha256",
    "eval/spans.py",
)
PIN_HEADER = (
    "# Registration 001 (2026-12-04): SHA-256 (LF line endings) of every pre-registered file.\n"
    "# CI fails if one changes. A change is a new registration, committed before the run it applies to.\n"
)


def tracked_files(root: Path = ROOT) -> list[str]:
    out = subprocess.run(["git", "ls-files"], cwd=root, check=True, capture_output=True, text=True)
    return [line for line in out.stdout.splitlines() if line]


def forbidden_paths(paths: list[str]) -> list[str]:
    return [path for path in paths if FORBIDDEN.search(path)]


def parse_hash_file(text: str) -> dict[str, str]:
    hashes: dict[str, str] = {}
    for raw in text.splitlines():
        line = raw.rstrip()
        if not line or line.startswith("#"):
            continue
        match = LINE.match(line)
        if match is None:
            raise ValueError(f"bad hash line: {line!r}")
        if match["name"] in hashes:
            raise ValueError(f"name listed twice: {match['name']}")
        hashes[match["name"]] = match["sha"]
    return hashes


def sha256_of(path: Path) -> str:
    return hashlib.sha256(path.read_bytes().replace(b"\r\n", b"\n")).hexdigest()


def verify(directory: Path, hashes: dict[str, str]) -> list[str]:
    problems: list[str] = []
    for name, expected in hashes.items():
        target = directory / name
        if not target.is_file():
            problems.append(f"missing file: {name}")
        elif sha256_of(target) != expected:
            problems.append(f"hash mismatch: {name}")
    return problems


def pins_text(root: Path = ROOT) -> str:
    return PIN_HEADER + "".join(f"{sha256_of(root / name)}  {name}\n" for name in REGISTERED)


def check(root: Path = ROOT, sealed_dir: Path | None = None, paths: list[str] | None = None) -> list[str]:
    listed = tracked_files(root) if paths is None else paths
    problems = [f"held-out file is tracked by git: {p}" for p in forbidden_paths(listed)]

    hashes: dict[str, str] = {}
    hash_file = root / "eval" / "sealed.sha256"
    if not hash_file.exists():
        problems.append("eval/sealed.sha256 is missing")
    else:
        try:
            hashes = parse_hash_file(hash_file.read_text(encoding="utf-8"))
        except ValueError as exc:
            problems.append(str(exc))
        if set(hashes) != SEALED_NAMES:
            problems.append(f"eval/sealed.sha256 must list exactly {sorted(SEALED_NAMES)}")
    if sealed_dir is not None:
        problems.extend(verify(sealed_dir, hashes))

    pin_file = root / "eval" / "pins.sha256"
    if not pin_file.exists():
        problems.append("eval/pins.sha256 is missing")
        return problems
    try:
        pins = parse_hash_file(pin_file.read_text(encoding="utf-8"))
    except ValueError as exc:
        problems.append(str(exc))
        pins = {}
    missing = sorted(set(REGISTERED) - set(pins))
    if missing:
        problems.append(f"eval/pins.sha256 does not pin: {', '.join(missing)}")
    problems.extend(f"pre-registered file changed or missing: {p}" for p in verify(root, pins))
    return problems


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--verify", type=Path, help="folder holding the sealed file (owner's clone, never CI)")
    parser.add_argument("--write-pins", action="store_true", help="rewrite eval/pins.sha256 (new registration only)")
    args = parser.parse_args(argv)
    if args.write_pins:
        (ROOT / "eval" / "pins.sha256").write_text(pins_text(), encoding="utf-8", newline="\n")
        print(f"wrote eval/pins.sha256 ({len(REGISTERED)} files)")
    problems = check(sealed_dir=args.verify)
    for problem in problems:
        print(f"FAIL: {problem}")
    if problems:
        return 1
    extra = " and the sealed file matches its hash" if args.verify else ""
    print(f"OK: no held-out file in the tree; sealed hash well formed; pre-registered files match their pins{extra}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
