"""Multimodal ingestion engine (PRD §8.1): document -> text -> items -> structured representation."""
from __future__ import annotations

import csv
import io
import json
import re
from dataclasses import asdict, dataclass, field
from typing import Any, Dict, List, Optional


class IngestionError(ValueError):
    """Raised when a document cannot be parsed into assessment items."""


SUPPORTED_EXTENSIONS = {"pdf", "docx", "txt", "csv", "json"}

# Common response scales; detected in the document text to populate response options.
KNOWN_SCALES: List[List[str]] = [
    ["Not at all", "Several days", "More than half the days", "Nearly every day"],
    ["Never", "Almost never", "Sometimes", "Fairly often", "Very often"],
    ["Strongly disagree", "Disagree", "Neutral", "Agree", "Strongly agree"],
    ["Strongly disagree", "Disagree", "Agree", "Strongly agree"],
    ["Never", "Sometimes", "Often", "Always"],
    ["Yes", "No"],
]
DEFAULT_RESPONSE_OPTIONS = KNOWN_SCALES[0]

CONSTRUCT_HINTS = [
    ("Depression", ["depress", "phq", "bdi", "hopeless", "sad", "interest or pleasure", "worthless", "guilt"]),
    ("Generalized Anxiety", ["anxi", "gad", "nervous", "worry", "worrying", "on edge", "panic"]),
    ("Perceived Stress", ["stress", "pss", "overwhelm", "cope", "upset because"]),
    ("Sleep Disturbance", ["sleep", "insomnia"]),
    ("Wellbeing", ["wellbeing", "well-being", "cheerful", "calm and relaxed"]),
]

ITEM_LINE = re.compile(r"^\s*(?:item\s*|q(?:uestion)?\s*)?(\d{1,3})\s*[\.\:\)\-]\s*(.+)$", re.IGNORECASE)
NOISE_PREFIXES = ("instruction", "over the last", "please", "total score", "scoring", "copyright", "name:",
                  "date:", "page ", "©")


@dataclass
class ExtractedItem:
    item_number: int
    original_text: str
    construct: Optional[str] = None
    response_type: str = "Likert"
    response_options: List[str] = field(default_factory=list)


@dataclass
class ExtractedInstrument:
    name: str
    construct: str
    response_options: List[str]
    items: List[ExtractedItem]
    warnings: List[str] = field(default_factory=list)

    def to_dict(self) -> Dict[str, Any]:
        d = asdict(self)
        d["total_items"] = len(self.items)
        return d


# ---------------------------------------------------------------- text extraction
def extract_text(data: bytes, filename: str) -> str:
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    if ext not in SUPPORTED_EXTENSIONS:
        raise IngestionError(f"Unsupported file type '.{ext}'. Supported: {', '.join(sorted(SUPPORTED_EXTENSIONS))}")
    if ext == "pdf":
        try:
            import fitz  # PyMuPDF
        except ImportError as e:  # pragma: no cover
            raise IngestionError("PDF support requires PyMuPDF (pip install pymupdf)") from e
        try:
            with fitz.open(stream=data, filetype="pdf") as doc:
                text = "\n".join(page.get_text("text") for page in doc)
        except Exception as e:
            raise IngestionError(f"Could not read PDF: {e}") from e
        if not text.strip():
            raise IngestionError("PDF contains no extractable text (scanned image?). OCR is not enabled.")
        return text
    if ext == "docx":
        try:
            import docx  # python-docx
        except ImportError as e:  # pragma: no cover
            raise IngestionError("DOCX support requires python-docx") from e
        try:
            document = docx.Document(io.BytesIO(data))
        except Exception as e:
            raise IngestionError(f"Could not read DOCX: {e}") from e
        lines = [p.text for p in document.paragraphs]
        for table in document.tables:
            for row in table.rows:
                cells = [c.text.strip() for c in row.cells if c.text.strip()]
                if cells:
                    lines.append(" ".join(dict.fromkeys(cells)))
        return "\n".join(lines)
    return _decode(data)


def _decode(data: bytes) -> str:
    for enc in ("utf-8-sig", "utf-16", "cp1252"):
        try:
            return data.decode(enc)
        except UnicodeDecodeError:
            continue
    raise IngestionError("Could not decode text file (expected UTF-8)")


# ---------------------------------------------------------------- parsing
def detect_construct(text: str, name: str = "") -> str:
    haystack = f"{name}\n{text}".lower()
    best, best_hits = "General Psychological Distress", 0
    for construct, hints in CONSTRUCT_HINTS:
        hits = sum(haystack.count(h) for h in hints)
        if hits > best_hits:
            best, best_hits = construct, hits
    return best


def detect_response_options(text: str) -> Optional[List[str]]:
    lower = text.lower()
    best: Optional[List[str]] = None
    for scale in KNOWN_SCALES:
        if all(opt.lower() in lower for opt in scale) and (best is None or len(scale) > len(best)):
            best = scale
    return list(best) if best else None


def _clean_item_text(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip()
    # strip trailing response-grid digits like "0 1 2 3"
    text = re.sub(r"(\s+\d){2,}\s*$", "", text).strip()
    return text.strip(" .;:-") if len(text) > 3 else text


NUMBER_ONLY = re.compile(r"^\s*(\d{1,3})\s*[\.\)]\s*$")  # item header "1." (punctuation required)
SCORE_ONLY = re.compile(r"^\s*(\d)\s*$")  # bare score digit preceding a statement
SCORING_NOISE = re.compile(r"_{3,}|^\s*\d+\s*[-–]\s*\d+\b|^\s*over\s+\d+", re.IGNORECASE)


def _parse_statement_sets(lines: List[str], construct: str) -> List[ExtractedItem]:
    """Beck-style instruments: a bare item number, then graded statements each preceded by its score.

    1.
    0  I do not feel sad.
    1  I feel sad
    ...
    Each item's original_text lists the statements ("0: ... | 1: ..."); response options are the statements.
    """
    items: List[ExtractedItem] = []
    current: Optional[ExtractedItem] = None
    pending_score: Optional[str] = None
    expected = 1
    for ln in lines:
        if not ln:
            continue
        m_num = NUMBER_ONLY.match(ln)
        if m_num and int(m_num.group(1)) == expected and pending_score is None:
            current = ExtractedItem(expected, "", construct, "Statement set", [])
            items.append(current)
            expected += 1
            continue
        if current is None:
            continue
        m_score = SCORE_ONLY.match(ln)
        if m_score and pending_score is None:
            pending_score = m_score.group(1)
            continue
        if pending_score is not None:
            current.response_options.append(f"{pending_score}: {ln}")
            pending_score = None
        elif current.response_options and ln[:1].islower() and not current.response_options[-1].rstrip().endswith(
                (".", "?", "!")):
            current.response_options[-1] += " " + ln  # wrapped statement
        else:
            current = None  # prose/headings after the last item end the stream
    items = [it for it in items if len(it.response_options) >= 2]
    for it in items:
        it.original_text = " | ".join(it.response_options)
    return items


def parse_items_from_text(raw_text: str, name: str = "Imported Instrument",
                          construct: Optional[str] = None) -> ExtractedInstrument:
    if not raw_text or not raw_text.strip():
        raise IngestionError("Document is empty")
    construct = construct or detect_construct(raw_text, name)
    stripped = [ln.strip() for ln in raw_text.splitlines()]
    if sum(1 for ln in stripped if NUMBER_ONLY.match(ln)) >= 3:
        sets = _parse_statement_sets(stripped, construct)
        if len(sets) >= 3:
            return ExtractedInstrument(name=name, construct=construct, response_options=[], items=sets,
                                       warnings=["Detected a statement-set format (e.g. BDI): each item's graded "
                                                 "statements are adapted together."])
    options = detect_response_options(raw_text) or list(DEFAULT_RESPONSE_OPTIONS)
    warnings: List[str] = []

    lines = [ln.strip() for ln in raw_text.splitlines()]
    items: List[ExtractedItem] = []
    current: Optional[ExtractedItem] = None
    seen_numbers = set()
    for ln in lines:
        if not ln:
            current = None
            continue
        if SCORING_NOISE.search(ln):  # scoring tables like "1-10____ normal"
            current = None
            continue
        m = ITEM_LINE.match(ln)
        if m and int(m.group(1)) not in seen_numbers and len(m.group(2).strip()) >= 3:
            num = int(m.group(1))
            seen_numbers.add(num)
            current = ExtractedItem(num, m.group(2).strip(), construct, "Likert", list(options))
            items.append(current)
        elif current is not None and not ln.lower().startswith(NOISE_PREFIXES) and not _is_option_line(ln, options):
            # continuation of a wrapped item line (common in PDFs)
            if len(current.original_text) < 300 and not re.match(r"^[\d\s]+$", ln):
                current.original_text += " " + ln
        else:
            current = None

    if not items:
        warnings.append("No numbered items detected; treated each substantive line as an item.")
        n = 0
        for ln in lines:
            if len(ln) > 10 and not ln.lower().startswith(NOISE_PREFIXES) and not _is_option_line(ln, options):
                n += 1
                items.append(ExtractedItem(n, ln, construct, "Likert", list(options)))
            if n >= 100:
                break

    for it in items:
        it.original_text = _clean_item_text(it.original_text)
    items = [it for it in items if it.original_text]
    if not items:
        raise IngestionError("No assessment items could be extracted from the document")
    items.sort(key=lambda i: i.item_number)
    return ExtractedInstrument(name=name, construct=construct, response_options=options, items=items,
                               warnings=warnings)


def _is_option_line(line: str, options: List[str]) -> bool:
    low = line.lower().strip(" ()0123456789=")
    return any(low == o.lower() for o in options)


def parse_csv(text: str, name: str, construct: Optional[str] = None) -> ExtractedInstrument:
    reader = csv.DictReader(io.StringIO(text))
    if not reader.fieldnames:
        raise IngestionError("CSV has no header row")
    fields = {f.lower().strip(): f for f in reader.fieldnames}
    text_col = next((fields[k] for k in ("item_text", "original_text", "text", "item", "question") if k in fields), None)
    if text_col is None:
        raise IngestionError("CSV must have a column named item_text, text, item or question")
    num_col = next((fields[k] for k in ("item_number", "number", "id", "item_id") if k in fields), None)
    con_col = fields.get("construct")
    opt_col = next((fields[k] for k in ("response_options", "options") if k in fields), None)
    rows = list(reader)
    joined = " ".join(r.get(text_col) or "" for r in rows)
    default_construct = construct or detect_construct(joined, name)
    items = []
    for idx, row in enumerate(rows, start=1):
        txt = (row.get(text_col) or "").strip()
        if not txt:
            continue
        try:
            num = int(re.sub(r"\D", "", row.get(num_col) or "") or idx) if num_col else idx
        except ValueError:
            num = idx
        opts = [o.strip() for o in (row.get(opt_col) or "").split("|") if o.strip()] if opt_col else []
        items.append(ExtractedItem(num, _clean_item_text(txt), (row.get(con_col) or "").strip() or default_construct
                                   if con_col else default_construct, "Likert", opts or list(DEFAULT_RESPONSE_OPTIONS)))
    if not items:
        raise IngestionError("CSV contains no items")
    return ExtractedInstrument(name, default_construct, items[0].response_options, items)


def parse_json(text: str, name: str, construct: Optional[str] = None) -> ExtractedInstrument:
    try:
        payload = json.loads(text)
    except json.JSONDecodeError as e:
        raise IngestionError(f"Invalid JSON: {e}") from e
    if isinstance(payload, dict):
        name = payload.get("instrument") or payload.get("name") or name
        construct = construct or payload.get("construct")
        options = payload.get("response_options")
        raw_items = payload.get("items")
    else:
        options, raw_items = None, payload
    if not isinstance(raw_items, list) or not raw_items:
        raise IngestionError("JSON must be a list of items or an object with an 'items' list")
    texts = [(i.get("item_text") or i.get("original_text") or i.get("text") or "") if isinstance(i, dict) else str(i)
             for i in raw_items]
    construct = construct or detect_construct(" ".join(texts), name)
    options = options or list(DEFAULT_RESPONSE_OPTIONS)
    items = []
    for idx, (raw, txt) in enumerate(zip(raw_items, texts), start=1):
        if not txt.strip():
            continue
        d = raw if isinstance(raw, dict) else {}
        num = d.get("item_number") or idx
        if isinstance(num, str):
            num = int(re.sub(r"\D", "", num) or idx)
        items.append(ExtractedItem(int(num), _clean_item_text(txt), d.get("construct") or construct,
                                   d.get("response_type", "Likert"), d.get("response_options") or list(options)))
    if not items:
        raise IngestionError("JSON contains no items")
    return ExtractedInstrument(name, construct, list(options), items)


def ingest_document(data: bytes, filename: str, name: Optional[str] = None,
                    construct: Optional[str] = None) -> ExtractedInstrument:
    name = (name or filename.rsplit(".", 1)[0]).strip() or "Imported Instrument"
    ext = filename.rsplit(".", 1)[-1].lower() if "." in filename else ""
    text = extract_text(data, filename)
    if ext == "csv":
        return parse_csv(text, name, construct)
    if ext == "json":
        return parse_json(text, name, construct)
    return parse_items_from_text(text, name, construct)


# ---------------------------------------------------------------- reference instruments
# GAD-7 and PHQ-9 are in the public domain (Pfizer; no permission required to reproduce/translate).
GAD7 = {
    "name": "GAD-7 (Generalized Anxiety Disorder Scale)",
    "construct": "Generalized Anxiety",
    "license": "Public domain (Spitzer et al., 2006)",
    "items": [
        ("Feeling nervous, anxious, or on edge", "Anxiety / Hyperarousal"),
        ("Not being able to stop or control worrying", "Uncontrollable Worry"),
        ("Worrying too much about different things", "Pervasive Worry"),
        ("Trouble relaxing", "Tension"),
        ("Being so restless that it is hard to sit still", "Motor Restlessness"),
        ("Becoming easily annoyed or irritable", "Irritability"),
        ("Feeling afraid, as if something awful might happen", "Apprehensive Dread"),
    ],
}


def sample_gad7() -> ExtractedInstrument:
    items = [ExtractedItem(i, t, c, "Likert", list(DEFAULT_RESPONSE_OPTIONS))
             for i, (t, c) in enumerate(GAD7["items"], start=1)]
    return ExtractedInstrument(GAD7["name"], GAD7["construct"], list(DEFAULT_RESPONSE_OPTIONS), items)
