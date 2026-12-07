"""Reading an RFP and cutting it into citable segments.

Real RFPs are not uniform: some number every clause, some use markdown headings, some are plain
paragraphs. We cut the text into segments and give each one an id:
- a line that starts with a number ("3.2 ...", "## 1.0 Background") keeps that number as its id
- everything else gets "S1", "S2", ...
The model must cite these ids, and we check that every cited id exists.
"""
from __future__ import annotations

import hashlib
import html
import re
from dataclasses import dataclass
from pathlib import Path

# Only simple names are allowed as an RFP id. This blocks "../config" style path tricks.
SAFE_ID = re.compile(r"^[a-z0-9_-]{1,40}$")
NUMBERED = re.compile(r"^\s*(?:#{1,6}\s*)?(?:\*\*)?(\d{1,2}(?:\.\d{1,2})*)(?:\*\*)?[.)]?\s+(?=\S)")
NUMBER = re.compile(r"\d{1,2}(?:\.\d{1,2})*")
SEGMENT_ID = re.compile(r"\bS\d+\b", re.IGNORECASE)


TABLE = re.compile(r"<table\b.*?</table>", re.IGNORECASE | re.DOTALL)
BLOCK_END = re.compile(r"</(?:p|div|li|tr|h[1-6]|ul|ol)>|<br\s*/?>", re.IGNORECASE)
TAG = re.compile(r"</?[a-zA-Z][^<>]*>")
QUOTE_AFTER_NUMBER = re.compile(r"^(\s*\d{1,2}(?:\.\d{1,2})*\.?)\s*>\s*")
QUOTE_START = re.compile(r"^\s*>\s*")


class RfpNotFound(Exception):
    pass


@dataclass(frozen=True)
class Segment:
    id: str
    text: str


def load_rfp(rfp_id: str, data_dir: Path) -> str:
    if not SAFE_ID.match(rfp_id):
        raise RfpNotFound(rfp_id)
    path = data_dir / f"{rfp_id}.txt"
    if not path.is_file():
        raise RfpNotFound(rfp_id)
    return path.read_text(encoding="utf-8")


def strip_html(text: str) -> str:
    """Real RFPs converted from other formats contain HTML. Tables are replaced by a one-line marker,
    because compliance tables (control lists) are noise for scoping. Other tags are removed."""
    if "<" not in text:
        return text

    def table_marker(match: re.Match) -> str:
        rows = len(re.findall(r"<tr\b", match.group(0), re.IGNORECASE))
        return f"\n\n[Table omitted: {rows} rows]\n\n"

    text = TABLE.sub(table_marker, text)
    text = BLOCK_END.sub("\n", text)
    text = TAG.sub("", text)
    return html.unescape(text)


def _tidy_line(line: str) -> str:
    """Remove markdown blockquote markers such as '17. > Requires...' or '> continued text'."""
    line = QUOTE_AFTER_NUMBER.sub(r"\1 ", line)
    return QUOTE_START.sub("", line)


def segmentation_fingerprint(segments: list[Segment]) -> str:
    """Identifies exactly how an RFP was cut. A saved scope is only valid for the same fingerprint."""
    digest = hashlib.sha1("\n".join(f"{s.id}:{s.text}" for s in segments).encode("utf-8"))
    return digest.hexdigest()[:12]


def segment_rfp(text: str) -> list[Segment]:
    text = strip_html(text)
    segments: list[Segment] = []
    used: set[str] = set()
    counter = 0
    current_id: str | None = None
    lines: list[str] = []

    def flush() -> None:
        nonlocal current_id, lines
        if current_id is not None and lines:
            segments.append(Segment(current_id, " ".join(lines)))
        current_id, lines = None, []

    for raw in (_tidy_line(l) for l in text.splitlines()):
        line = raw.strip()
        if not line:
            flush()
            continue
        match = NUMBERED.match(raw)
        if match:
            flush()
            number = match.group(1)
            if number in used:  # numbering restarted in another section: do not reuse the id
                counter += 1
                number = f"S{counter}"
            used.add(number)
            current_id, lines = number, [line]
            continue
        if current_id is None:
            counter += 1
            current_id = f"S{counter}"
            used.add(current_id)
        lines.append(line)
    flush()
    return segments


def extract_clauses(text: str) -> set[str]:
    """All segment ids of an RFP."""
    return {s.id for s in segment_rfp(text)}


def resolve_ref(ref: str, ids: set[str]) -> str | None:
    """Map what the model wrote ('[3.2]', 'clause 3.2', 's5') to a real segment id, or None."""
    cleaned = ref.strip().strip("[]()")
    if cleaned in ids:
        return cleaned
    found = SEGMENT_ID.search(ref)
    if found and found.group(0).upper() in ids:
        return found.group(0).upper()
    number = NUMBER.search(ref)
    if number and number.group(0) in ids:
        return number.group(0)
    return None


def render_segments(segments: list[Segment]) -> str:
    return "\n".join(f"[{s.id}] {s.text}" for s in segments)
