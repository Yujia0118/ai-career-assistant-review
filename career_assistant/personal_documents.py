"""Bounded local extraction for preview and personal analysis. No storage or network."""

import re
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path

from . import documents

MAX_PAGES = 30
MAX_TEXT = 120_000
MAX_PASSAGES = 2_000
LIMITS = {".pdf": 8 * 1024 * 1024, ".docx": documents.DOCX_LIMIT, ".txt": documents.JD_LIMIT}
UNSAFE = re.compile(r"[\x00-\x08\x0b-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069\ud800-\udfff\ufffd]")


class PersonalError(Exception):
    """Only controlled, content-free explanations may reach the console."""


class LayoutError(PersonalError):
    """Local preview failed. Native safety has to be checked independently."""


@dataclass(frozen=True)
class Passage:
    id: str
    location: str
    text: str
    heading: bool = False


@dataclass(frozen=True)
class Source:
    id: str
    passages: tuple[Passage, ...]
    path: Path | None = None
    digest: str = ""
    raw: bytes = b""
    pages: int = 0
    native: bool = False

    def verify(self) -> None:
        if self.raw and sha256(self.raw).hexdigest() != self.digest:
            raise PersonalError("Source snapshot changed. Select sources again.")
        if self.path is not None:
            try:
                current = _read(self.path, tuple(LIMITS))
            except PersonalError:
                raise PersonalError(f"{self.id} unavailable. Select sources again.") from None
            if sha256(current).hexdigest() != self.digest:
                raise PersonalError(f"{self.id} changed. Run a fresh analysis.")


def _read(path: Path, formats: tuple[str, ...]) -> bytes:
    suffix = path.suffix.lower()
    if suffix not in formats:
        raise PersonalError("Choose a local " + " or ".join(formats) + " file.")
    try:
        if str(path).startswith(("\\\\", "//")) or str(path.resolve()).startswith("\\\\"):
            raise PersonalError("Choose a local file, not a network share.")
        return documents.read_file(path, suffix, LIMITS[suffix])
    except (ValueError, OSError):
        raise PersonalError(f"Empty, oversized or unreadable {suffix} file.") from None


_MONTH = (r"(?:Jan(?:uary)?|Feb(?:ruary)?|Mar(?:ch)?|Apr(?:il)?|May|Jun(?:e)?|Jul(?:y)?|"
          r"Aug(?:ust)?|Sept?(?:ember)?|Oct(?:ober)?|Nov(?:ember)?|Dec(?:ember)?)")
_DATE = rf"(?:{_MONTH}\.? |(?:0?[1-9]|1[0-2])/)?(?:19|20)\d{{2}}"
_RIGHT_FIELD = re.compile(
    rf"(?i:{_DATE}(?: *(?:[-–—]|to) *(?:{_DATE}|present|current))?)"
    r"|(?:[A-Z][a-z.'-]* ){0,3}[A-Z][a-z.'-]*, [A-Z]{2}|Remote"
)


def _label(operand) -> str:
    """Recognize simple text-show operands only. Keep pypdf's decoded text for output."""
    chunks = operand if isinstance(operand, list) else [operand]
    raw = b"".join(chunk for chunk in chunks if isinstance(chunk, bytes))
    return raw.decode("cp1252", errors="replace").strip() if len(raw) <= 64 else ""


def _page_text(page, number: int, count: int) -> str:
    problem = LayoutError(
        f"PDF page {number}: unreliable layout. Check columns, images, forms or rotated text. "
        "Try a single-column text PDF with inline dates and no footer, or a supported DOCX."
    )
    if page.rotation or "/Annots" in page and any(
        item.get_object().get("/Subtype") == "/Widget" for item in page["/Annots"]
    ):
        raise problem

    box = page.mediabox
    width = float(box.width)
    middle = float(box.left) + width / 2
    footer_top = float(box.bottom) + float(box.height) / 10
    pagination = re.compile(rf"(?:Page\s+)?{number}(?:\s*(?:of|/)\s*{count})?", re.I)
    leading_footer = None
    right_fields = []
    previous = None

    def inspect(operator, operands, cm, tm):
        nonlocal previous, leading_footer
        if operator == b"Do":
            # Nested forms can swallow extraction errors. Images can hide additional text.
            raise problem
        if operator == b"Tr" and int(operands[0]) in (3, 7):
            raise problem
        if operator not in (b"Tj", b"TJ", b"'", b'"'):
            return
        x = tm[4] * cm[0] + tm[5] * cm[2] + cm[4]
        y = tm[4] * cm[1] + tm[5] * cm[3] + cm[5]
        if (abs(tm[1] * cm[3] + tm[0] * cm[1]) > 0.01 or tm[0] * cm[0] <= 0
                or tm[3] * cm[3] <= 0):
            raise problem
        # Some writers draw the page number before the body. Only exempt one
        # leading bottom-margin label, then verify it is a separate decoded line.
        if previous is None and y <= footer_top:
            if leading_footer:
                raise problem
            label = _label(operands[-1])
            if pagination.fullmatch(label):
                leading_footer = label
                return
        right = False
        if previous is not None:
            px, py, was_right = previous
            same_row = abs(y - py) < 3
            if y > py + 12 or (same_row and was_right):
                raise problem
            if same_row and abs(x - px) > width * 0.42:
                label = _label(operands[-1])
                page_number = y <= footer_top and not leading_footer and pagination.fullmatch(label)
                if not (px < middle <= x and (_RIGHT_FIELD.fullmatch(label) or page_number)):
                    raise problem
                right_fields.append(label)
                right = True
        previous = x, y, right

    text = page.extract_text(visitor_operand_before=inspect)
    if not text.strip() or not any(c.isalnum() for c in text):
        raise LayoutError(f"PDF page {number}: no usable text. Scans require OCR.")
    if UNSAFE.search(text) or "(cid:" in text:
        raise problem
    if leading_footer:
        footer, _, body = text.partition("\n")
        if footer.strip() != leading_footer or not body.strip() or previous is None or previous[1] <= footer_top:
            raise problem
        text = body.rstrip("\n") + "\n" + footer
    # Do not trust encoded bytes alone. Require the decoded suffixes in order.
    lines = iter(text.splitlines())
    for label in right_fields:
        if not any(line.rstrip().endswith(" " + label) for line in lines):
            raise problem
    return text


def _pdf(raw: bytes, key: str, *, native: bool = False) -> tuple[tuple[Passage, ...], int]:
    from pypdf import PdfReader, apply_configuration

    parts = []
    total = 0
    with apply_configuration(
        zlib_maximum_output_length=12_000_000, stream_decoding_work_maximum_length=24_000_000,
        stream_parsing_work_maximum_count=200_000, page_tree_maximum_entries=500,
        xform_maximum_invocations_per_extraction=100, jbig2dec_binary=None,
        disable_legacy_handling=True,
    ):
        reader = PdfReader(BytesIO(raw), strict=True, xref_stream_maximum_entries=100_000)
        if reader.is_encrypted:
            raise PersonalError("Encrypted PDFs are unsupported.")
        if not 1 <= len(reader.pages) <= MAX_PAGES:
            raise PersonalError(f"Select a PDF with 1 to {MAX_PAGES} pages.")
        if native:
            _check_native(reader)
            return (), len(reader.pages)
        for number, page in enumerate(reader.pages, 1):
            text = _page_text(page, number, len(reader.pages))
            total += len(text)
            if total > MAX_TEXT:
                raise PersonalError("PDF exceeds the extraction limit.")
            for line, content in enumerate(text.split("\n"), 1):
                if content.strip():
                    parts.append(Passage(f"{key}-P{number}-{line}", f"page {number}, line {line}", content))
                    if len(parts) > MAX_PASSAGES:
                        raise PersonalError("Too many extracted PDF lines.")
        return tuple(parts), len(reader.pages)


def _check_native(reader) -> None:
    """Inspect structure independently of text layout. Never execute PDF actions."""
    root = reader.root_object
    if any(key in root for key in ("/OpenAction", "/AA", "/AcroForm", "/AF")):
        raise PersonalError("Active or interactive PDF content is unsupported.")
    names = root["/Names"] if "/Names" in root else {}
    if "/EmbeddedFiles" in names or "/JavaScript" in names:
        raise PersonalError("Embedded files or scripts are unsupported.")
    remaining = 24_000_000
    for page in reader.pages:
        if any(key in page for key in ("/AA", "/AF")):
            raise PersonalError("Active PDF page content is unsupported.")
        for ref in page["/Annots"] if "/Annots" in page else ():
            item = ref.get_object()
            if item.get("/Subtype") != "/Link" or "/AA" in item:
                raise PersonalError("Unsupported PDF annotation.")
            if "/A" in item and (item["/A"].get("/S") not in ("/URI", "/GoTo") or "/Next" in item["/A"]):
                raise PersonalError("Unsupported PDF action.")
        # Decode bounded page streams without invoking the layout visitor.
        contents = page["/Contents"] if "/Contents" in page else []
        for stream in contents if isinstance(contents, list) else [contents]:
            remaining -= len(stream.get_object().get_data())
            if remaining < 0:
                raise PersonalError("PDF exceeds the stream limit.")


def extract(path: Path, key: str, *, native: bool = False) -> Source:
    formats = (".pdf", ".docx", ".txt") if key.startswith("E") else (".pdf", ".docx")
    raw = _read(path, formats)
    return read_material(raw, path.suffix.lower(), key, path, native=native)


def read_material(raw: bytes, suffix: str, key: str, path: Path | None = None,
                  *, native: bool = False) -> Source:
    if not raw or suffix not in LIMITS or len(raw) > LIMITS[suffix] or (native and suffix != ".pdf"):
        raise PersonalError("Invalid document format or size.")
    pages = 0
    try:
        if suffix == ".pdf":
            parts, pages = _pdf(raw, key, native=native)
            if native:
                return Source(key, (), path, sha256(raw).hexdigest(), raw, pages, True)
        elif suffix == ".txt" and key.startswith("E"):
            text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
            parts = tuple(Passage(f"{key}-L{i}", f"line {i}", line)
                          for i, line in enumerate(text.split("\n"), 1)
                          if line.strip())
        else:
            resume, locations = documents.parse_resume(raw, personal=True)
            parts = tuple(
                Passage(f"{key}-D{loc.paragraph_index + 1}", f"paragraph {loc.paragraph_index + 1}", p.text,
                        loc.heading_index == loc.paragraph_index and loc.section == p.text)
                for p, loc in zip(resume.passages, locations, strict=True)
            )
    except PersonalError:
        raise
    except Exception:
        # Parser exceptions can include arbitrary source data.
        raise PersonalError("Cannot reliably parse this document. Check the file, formatting and layout.") from None
    if (not parts or len(parts) > MAX_PASSAGES or sum(len(p.text) for p in parts) > MAX_TEXT
            or any(UNSAFE.search(p.text) for p in parts)):
        raise PersonalError("Unsafe or excessive extracted text. Use a simpler document.")
    return Source(key, parts, path, sha256(raw).hexdigest(), raw, pages)


def job_description(value: str | Path, *, session: bool = False) -> Source:
    path = value if isinstance(value, Path) else None
    try:
        raw = _read(path, (".txt",)) if path else value.encode("utf-8")
        text = raw.decode("utf-8-sig").replace("\r\n", "\n").replace("\r", "\n")
    except UnicodeError:
        raise PersonalError("Use a UTF-8 job description.") from None
    if (len(raw) > documents.JD_LIMIT or UNSAFE.search(text) or not text.strip()
            or (not session and not documents.looks_like_job(text))):
        raise PersonalError("Provide an English job description with a role and requirements.")
    lines = tuple(Passage(f"J-{i}", f"JD line {i}", line)
                  for i, line in enumerate(text.split("\n"), 1) if line.strip())
    if len(lines) > MAX_PASSAGES:
        raise PersonalError("Job description has too many lines.")
    return Source("J", lines, path, sha256(raw).hexdigest(), raw)
