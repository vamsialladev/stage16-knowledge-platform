"""Stored results for the Knowledge Platform Explorer (`explorer/streamlit_app.py`). Reads committed files only.

Every figure in `explorer/figures.toml` names its source: a verification-log row, a quote that must appear word for
word in that row, and the GitHub Actions run the row records. A figure may also name a stored results file of that
run and a field in it; the figure's value must then match the stored value. `problems()` proves that every number a
figure shows is in its source, that every mark matches the registered marks in `eval/marks.toml`, and that every
PASS or FAIL follows from the value and the mark. `snapshot_problems()` proves that no sealed held-out item is in the
app's data. Nothing here calls a model, reads a key, opens a network connection or writes a file.

Simulated client engagement for a fictional hotel group; synthetic personal data.
"""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass
from functools import cache
from pathlib import Path
from typing import Any

ROOT = Path(__file__).resolve().parents[2]
FIGURES = ROOT / "explorer" / "figures.toml"
APP = ROOT / "explorer" / "streamlit_app.py"
LOG = "docs/verification-log.md"
MARKS = "eval/marks.toml"
HELDOUT_RESULTS = "results/heldout"

GROUPS = ("dev", "o1", "heldout", "answers", "ops")
# PASS and FAIL are judged against a registered mark. The others are stated by the log row itself.
VERDICTS = ("PASS", "FAIL", "CHECK PASS", "VALID RUNNER", "INVALID-RUNNER", "REPORTED", "INFO")
JUDGED = ("PASS", "FAIL")

NUMBER = re.compile(r"(?<![\w.])\d[\d,]*(?:\.\d+)?%?")
FRACTION = re.compile(r"(?<![\w.])(\d+)\s*(?:/|of)\s*(\d+)")
# A GitHub Actions run, or a live model run the owner started (named by its date; its files are under results/live/).
RUN_ID = re.compile(r"\d{11}|l1-\d{4}-\d{2}-\d{2}")
DATE = re.compile(r"\d{4}-\d{2}-\d{2}")
# Sources a figure may never cite: the sealed store, the held-out query file, per-query held-out data, secrets.
FORBIDDEN_SOURCE = re.compile(
    r"stage16-knowledge-platform-sealed|heldout_queries|(^|/)sealed(/|$)|results/heldout/.*per_query|\.env"
)
# A held-out query id (h01 to h40): never in the app's data, which holds aggregates only.
HELDOUT_ID = re.compile(r"(?<![\w-])h\d{2}(?![\w-])", re.IGNORECASE)
# The only keys a held-out summary may hold (aggregates and hashes; no query text, spans, principals or ids).
SUMMARY_KEYS = {
    "registration", "commit", "sealed_store_commit", "actions_run", "config_sha256", "sealed_sha256", "runs",
    "queries", "answerable", "systems", "comparisons", "marks", "B0", "P", "recall_at_5", "mrr_at_10",
    "ndcg_at_10", "estimate", "low", "high", "safety", "permission_leak_queries", "stale_served_queries",
    "cross_tenant_chunks", "raw_pii_values", "injection_unflagged", "removed_by_post_check", "count", "rate",
    "upper_95", "latency_ms_per_run", "p50", "p95", "mean", "P_minus_B0_recall_at_5",
    "P_minus_B0_recall_at_5_property", "mark", "value", "target", "result", "kind",
}  # fmt: skip


@dataclass(frozen=True)
class Figure:
    id: str
    group: str
    section: str
    label: str
    value: str
    verdict: str
    row: int | None = None
    run: str = ""
    quote: str = ""
    file: str = ""
    field: str = ""
    mark: str = ""
    mark_field: str = ""
    note: str = ""


def load(path: Path = FIGURES) -> list[Figure]:
    data = tomllib.loads(path.read_text(encoding="utf-8"))
    return [Figure(**entry) for entry in data["figure"]]


def tokens(text: str) -> set[str]:
    """The numbers in a text, without commas or a percent sign: "1,868.5 ms" and "40%" give {"1868.5"} and {"40"}."""
    return {token.rstrip("%").replace(",", "") for token in NUMBER.findall(text)}


def current_text(path: Path) -> str:
    """A file's text, cached only while the file is unchanged: a server that stays up across a redeploy (Streamlit
    Cloud updates in place) must not check new figures against an old log."""
    stat = path.stat()
    return _read(str(path), stat.st_mtime_ns, stat.st_size)


@cache
def _read(path: str, mtime_ns: int, size: int) -> str:
    return Path(path).read_text(encoding="utf-8")


def _text(source: str) -> str:
    return current_text(ROOT / source)


def plain(text: str) -> str:
    """Markdown emphasis removed, so a quote reads as the row reads on screen."""
    return text.replace("**", "")


def log_row(number: int, text: str | None = None) -> str:
    """One row of the verification log, by its number, without emphasis marks."""
    for line in (text if text is not None else _text(LOG)).splitlines():
        if line.startswith(f"| {number} |"):
            return plain(line)
    raise KeyError(f"verification log has no row {number}")


def row_date(number: int) -> str:
    """The date column of a log row."""
    cells = [cell.strip() for cell in log_row(number).split("|")]
    return cells[2] if len(cells) > 2 and DATE.fullmatch(cells[2]) else ""


def lookup(source: str, key: str) -> Any:
    """A value in a stored JSON or TOML file, by a dotted key."""
    text = _text(source)
    value: Any = json.loads(text) if source.endswith(".json") else tomllib.loads(text)
    for part in key.split("."):
        value = value[int(part)] if isinstance(value, list) else value[part]
    return value


def _decimals(token: str) -> int:
    return len(token.split(".")[1]) if "." in token else 0


def matches_stored(value: str, stored: Any) -> bool:
    """True if the figure shows the stored value: the same string, or a number rounded as it is shown."""
    if isinstance(stored, str):
        return stored in value
    if isinstance(stored, bool) or not isinstance(stored, int | float):
        return False
    for token in tokens(value):
        if abs(round(float(stored), _decimals(token)) - float(token)) < 1e-9:
            return True
        if "%" in value and abs(round(float(stored) * 100, _decimals(token)) - float(token)) < 1e-9:
            return True
    return False


def mark_limit(key: str) -> float:
    """The registered limit; a `true` flag ("not worse than the baseline") is a limit of 0 on the difference."""
    value = lookup(MARKS, key)
    if value is True:
        return 0.0
    if isinstance(value, bool) or not isinstance(value, int | float):
        raise ValueError(f"{key} is not a number")
    return float(value)


def first_measure(value: str) -> float | None:
    """The figure's headline number (before any interval): a fraction if it shows one, else the first number."""
    fraction = FRACTION.search(value)
    if fraction and int(fraction.group(2)) > 0:
        return int(fraction.group(1)) / int(fraction.group(2))
    numbers = NUMBER.findall(value)
    if not numbers:
        return None
    first = numbers[0]
    number = float(first.rstrip("%").replace(",", ""))
    return number / 100 if first.endswith("%") else number


def interval_low(value: str) -> float | None:
    """The lower end of an interval written as "(CI a to b)"; None without one."""
    found = re.search(r"CI\s*[+−-]?(\d[\d.]*)\s*to", value)
    if not found:
        return None
    low = float(found.group(1))
    return -low if re.search(r"CI\s*[−-]", value) else low


def judged(figure: Figure) -> str | None:
    """PASS or FAIL from the value and the registered mark; None if the figure has no mark."""
    if not figure.mark_field:
        return None
    limit = mark_limit(figure.mark_field)
    measure = first_measure(figure.value)
    if measure is None:
        return None
    if figure.mark_field.endswith("_max"):
        return "PASS" if measure <= limit + 1e-12 else "FAIL"
    ok = measure >= limit - 1e-12
    if figure.mark_field.startswith("quality.min_effect"):
        low = interval_low(figure.value)
        ok = ok and low is not None and low > 0  # H1: the paired interval lies entirely above zero
    return "PASS" if ok else "FAIL"


def problems(figures: list[Figure]) -> list[str]:
    """Everything wrong with the figures; an empty list means every figure traces to its source."""
    found: list[str] = []
    seen: set[str] = set()
    for f in figures:
        where = f"{f.id}:"
        if f.id in seen:
            found.append(f"{where} duplicate id")
        seen.add(f.id)
        if f.group not in GROUPS:
            found.append(f"{where} unknown group {f.group!r}")
        if f.verdict not in VERDICTS:
            found.append(f"{where} unknown verdict {f.verdict!r}")
        if f.row is None or not f.quote or not RUN_ID.fullmatch(f.run):
            found.append(f"{where} has no source: it needs a log row, a quote from it and the run it records")
            continue
        try:
            text = log_row(f.row)
        except KeyError as err:
            found.append(f"{where} {err.args[0]}")
            continue
        if f.quote not in text:
            found.append(f"{where} quote not found in log row {f.row}")
        if f.run not in text:
            found.append(f"{where} run {f.run} is not the run log row {f.row} records")
        if not row_date(f.row):
            found.append(f"{where} log row {f.row} has no date")
        allowed = tokens(f.quote)
        if f.file:
            if FORBIDDEN_SOURCE.search(f.file.replace("\\", "/")) or not (ROOT / f.file).is_file():
                found.append(f"{where} file {f.file!r} is missing or may not be cited")
                continue
            if str(Path(f.file).parent).replace("\\", "/") not in text and f.file not in text:
                found.append(f"{where} log row {f.row} does not name {f.file}")
        if f.field:
            if not f.file:
                found.append(f"{where} a field needs a file")
                continue
            try:
                stored = lookup(f.file, f.field)
            except (KeyError, IndexError, TypeError, ValueError):
                found.append(f"{where} key {f.field!r} is not in {f.file}")
                continue
            if not matches_stored(f.value, stored):
                found.append(f"{where} value {f.value!r} does not match {f.field} = {stored!r} in {f.file}")
            if isinstance(stored, int | float) and not isinstance(stored, bool):
                allowed |= {t for t in tokens(f.value) if matches_stored(t, stored)}
            elif isinstance(stored, str):
                allowed |= tokens(stored)
        stray = (tokens(f.value) | tokens(f.label) | tokens(f.note)) - allowed
        if stray:
            found.append(f"{where} numbers not in its source: {sorted(stray)}")
        if bool(f.mark) != bool(f.mark_field):
            found.append(f"{where} a mark needs mark_field and mark_field needs a mark")
        elif f.mark:
            try:
                limit = mark_limit(f.mark_field)
            except (KeyError, TypeError, ValueError):
                found.append(f"{where} mark key {f.mark_field!r} is not a number in {MARKS}")
                continue
            shown = limit * 100 if "%" in f.mark else limit
            if not tokens(f.mark) or not all(abs(float(t) - shown) < 1e-9 for t in tokens(f.mark)):
                found.append(f"{where} mark {f.mark!r} does not match {f.mark_field} = {limit:g}")
            verdict = judged(f)
            if f.verdict in JUDGED and verdict != f.verdict:
                found.append(f"{where} says {f.verdict} but the value and the mark give {verdict}")
        elif f.verdict in JUDGED:
            found.append(f"{where} a PASS or FAIL needs a registered mark")
    for section, members in sections(figures).items():
        allowed = set()
        for f in members:
            allowed |= tokens(f.quote) | tokens(f.value)
        stray = tokens(section) - allowed
        if stray:
            found.append(f"section {section!r}: numbers not in its figures' sources: {sorted(stray)}")
    return found


def _keys(value: Any) -> set[str]:
    if isinstance(value, dict):
        out = set(value)
        for item in value.values():
            out |= _keys(item)
        return out
    if isinstance(value, list):
        out = set()
        for item in value:
            out |= _keys(item)
        return out
    return set()


def snapshot_problems(root: Path = ROOT) -> list[str]:
    """Sealed data in the app's data: a held-out query id, a cited sealed source, or per-query held-out results.

    The app's data is `explorer/figures.toml`, the app itself and every held-out results folder. The sealed items
    stay in the private store; only their hash and aggregate scores are public (owner decision 1).
    """
    found: list[str] = []
    for path in (root / "explorer" / "figures.toml", root / "explorer" / "streamlit_app.py"):
        text = path.read_text(encoding="utf-8")
        for match in sorted(set(HELDOUT_ID.findall(text))):
            found.append(f"{path.relative_to(root).as_posix()}: held-out query id {match!r}")
        if FORBIDDEN_SOURCE.search(text.replace("\\", "/")):
            found.append(f"{path.relative_to(root).as_posix()}: names a sealed source")
    heldout = root / HELDOUT_RESULTS
    for path in sorted(heldout.rglob("*")) if heldout.is_dir() else []:
        if path.is_dir():
            continue
        name = path.relative_to(root).as_posix()
        if path.name != "summary.json":
            found.append(f"{name}: only summary.json may sit under {HELDOUT_RESULTS}")
            continue
        try:
            data = json.loads(path.read_text(encoding="utf-8"))
        except ValueError:
            found.append(f"{name}: not JSON")
            continue
        extra = sorted(_keys(data) - SUMMARY_KEYS)
        if extra:
            found.append(f"{name}: keys beyond aggregates and hashes: {extra}")
        text = path.read_text(encoding="utf-8")
        for match in sorted(set(HELDOUT_ID.findall(text))):
            found.append(f"{name}: held-out query id {match!r}")
    return found


def sections(figures: list[Figure], group: str | None = None) -> dict[str, list[Figure]]:
    """Figures by section, in file order."""
    out: dict[str, list[Figure]] = {}
    for f in figures:
        if group is None or f.group == group:
            out.setdefault(f.section, []).append(f)
    return out


def by_id(figures: list[Figure]) -> dict[str, Figure]:
    return {f.id: f for f in figures}


def runs(figures: list[Figure]) -> list[tuple[str, str]]:
    """Every (run, date) the figures come from, oldest first."""
    pairs = {(f.run, row_date(f.row)) for f in figures if f.row is not None}
    return sorted(pairs, key=lambda pair: (pair[1], pair[0]))


def where(figure: Figure) -> str:
    """Where a figure comes from, in words: the log row and its date, the run, and the stored file."""
    kind = "GitHub Actions run" if figure.run.isdigit() else "live model run"
    place = f"`{LOG}`, row {figure.row} ({row_date(figure.row)}); {kind} {figure.run}"
    if figure.file:
        place += f"; stored file `{figure.file}`" + (f", key `{figure.field}`" if figure.field else "")
    return place


def search(figures: list[Figure], text: str, groups: list[str]) -> list[Figure]:
    words = text.lower().split()
    out = []
    for f in figures:
        if groups and f.group not in groups:
            continue
        haystack = " ".join([f.id, f.section, f.label, f.value, f.verdict, f.file, f.run, str(f.row)]).lower()
        if all(word in haystack for word in words):
            out.append(f)
    return out
