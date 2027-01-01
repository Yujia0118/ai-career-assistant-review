"""Bounded local input parsing and exact source verification."""

import json
import posixpath
import re
from dataclasses import dataclass
from hashlib import sha256
from io import BytesIO
from pathlib import Path
from urllib.parse import unquote
from zipfile import BadZipFile, ZipFile
from zlib import error as DeflateError

from docx import Document
from docx.document import Document as WordDocument
from docx.exceptions import PythonDocxError
from docx.opc.constants import CONTENT_TYPE as CT, RELATIONSHIP_TYPE as RT
from docx.opc.exceptions import OpcError
from docx.opc.oxml import qn as package_qn
from docx.oxml.ns import qn
from lxml import etree
from pydantic import TypeAdapter, ValidationError

from .models import (
    AnalysisInput, AnalysisResult, CareerFact, InputSnapshot, JobDescription,
    PassageLocation, Resume, ResumePassage,
)
from .validation import index_evidence

DOCX_LIMIT = 5 * 1024 * 1024
EXPANDED_LIMIT = 20 * 1024 * 1024
MEMBER_LIMIT = 256
JD_LIMIT = 256 * 1024
FACTS_LIMIT = 1024 * 1024
HEADINGS = {"Work Experience", "Projects"}


@dataclass(frozen=True)
class Sources:
    resume: Path
    jd: Path
    facts: Path


def read_file(path: Path, suffix: str, limit: int) -> bytes:
    if path.suffix.lower() != suffix:
        raise ValueError(f"Expected a {suffix} file.")
    if not path.is_file():
        raise ValueError(f"Missing or unreadable {suffix} file.")
    with path.open("rb") as stream:
        content = stream.read(limit + 1)
    if not content or len(content) > limit:
        raise ValueError(f"Empty or oversized {suffix} file (limit {limit} bytes).")
    return content


def _check_part(name: str, root: etree._Element, has_styles: bool) -> None:
    """Check the structures python-docx needs to select its typed XML elements."""
    invalid = f"Invalid DOCX structure in {name}."
    if name == "word/document.xml":
        if root.tag != qn("w:document") or len(root.findall(qn("w:body"))) != 1:
            raise ValueError(invalid)
    elif name == "word/styles.xml":
        allowed = {qn("w:docDefaults"), qn("w:latentStyles"), qn("w:style")}
        if root.tag != qn("w:styles") or any(child.tag not in allowed for child in root.iterchildren("*")):
            raise ValueError(invalid)
    elif name.endswith(".rels"):
        if root.tag != package_qn("pr:Relationships"):
            raise ValueError(invalid)
        ids = set()
        main_targets = []
        style_targets = []
        for rel in root.iterchildren("*"):
            if rel.tag != package_qn("pr:Relationship") or not all(
                rel.get(key, "").strip() for key in ("Id", "Type", "Target")
            ):
                raise ValueError(invalid)
            if rel.get("Id") in ids:
                raise ValueError(invalid)
            ids.add(rel.get("Id"))
            if rel.get("Type") == RT.OFFICE_DOCUMENT:
                main_targets.append(posixpath.normpath(posixpath.join("/", rel.get("Target"))))
            if name == "word/_rels/document.xml.rels" and rel.get("Type") == RT.STYLES:
                style_targets.append(posixpath.normpath(posixpath.join("/word", rel.get("Target"))))
        if name == "_rels/.rels" and main_targets != ["/word/document.xml"]:
            raise ValueError(invalid)
        if name == "word/_rels/document.xml.rels" and style_targets != (
            ["/word/styles.xml"] if has_styles else []
        ):
            raise ValueError(invalid)
    elif name == "[content_types].xml":
        if root.tag != package_qn("ct:Types"):
            raise ValueError(invalid)
        keys = {package_qn("ct:Default"): "Extension", package_qn("ct:Override"): "PartName"}
        mappings = {}
        for entry in root.iterchildren("*"):
            key = keys.get(entry.tag)
            if not key or not entry.get(key, "").strip() or not entry.get("ContentType", "").strip():
                raise ValueError(invalid)
            part = entry.get(key).casefold()
            if part in mappings:
                raise ValueError(invalid)
            mappings[part] = entry.get("ContentType")
        if mappings.get("/word/document.xml") != CT.WML_DOCUMENT_MAIN:
            raise ValueError(invalid)
        if has_styles and mappings.get("/word/styles.xml") != CT.WML_STYLES:
            raise ValueError(invalid)


def _check_archive(content: bytes) -> None:
    # Inspect the package in memory before handing it to python-docx.
    seen = set()
    remaining = EXPANDED_LIMIT
    with ZipFile(BytesIO(content)) as archive:
        if len(archive.infolist()) > MEMBER_LIMIT:
            raise ValueError("Too many DOCX archive entries.")
        has_styles = "word/styles.xml" in archive.namelist()
        for item in archive.infolist():
            name = unquote(item.orig_filename).casefold()
            parts = name.removesuffix("/").split("/")
            if (name in seen or "\\" in name or ":" in name or "\0" in name
                    or any(not part or part.endswith((" ", ".")) for part in parts)
                    or (item.external_attr >> 16) & 0o170000 == 0o120000):
                raise ValueError("Unsafe or ambiguous DOCX archive path.")
            seen.add(name)
            if item.flag_bits & 1 or item.file_size > remaining:
                raise ValueError("Encrypted or oversized DOCX archive.")
            with archive.open(item) as stream:
                raw = stream.read(remaining + 1)
            remaining -= len(raw)
            if remaining < 0 or len(raw) != item.file_size:
                raise ValueError("Invalid expanded DOCX size.")
            if "vbaproject" in name or name.endswith(".bin"):
                raise ValueError("Unsupported macro or binary DOCX content.")
            if name.endswith((".xml", ".rels")):
                root = etree.fromstring(raw, etree.XMLParser(resolve_entities=False, no_network=True))
                if root.getroottree().docinfo.doctype:
                    raise ValueError("Unsupported DOCX document type declaration.")
                if name == "[content_types].xml" or name.endswith(".rels"):
                    for element in root:
                        values = " ".join(element.attrib.values()).lower()
                        if "macroenabled" in values or "vbaproject" in values:
                            raise ValueError("Macro-enabled DOCX content.")
                        if element.get("TargetMode", "").lower() == "external":
                            raise ValueError("External DOCX relationships are unsupported.")
                _check_part(name, root, has_styles)
        if has_styles and "word/_rels/document.xml.rels" not in seen:
            raise ValueError("Missing DOCX style relationship.")
        if not {"[content_types].xml", "_rels/.rels", "word/document.xml"} <= seen:
            raise ValueError("Incomplete DOCX package.")


def _check_visibility(element) -> None:
    # Even an apparent override is unsafe when a base style hides the text.
    for flag in element.iter(qn("w:vanish"), qn("w:webHidden"), qn("w:specVanish")):
        if flag.get(qn("w:val")) not in {"0", "false", "off"}:
            raise ValueError("Hidden DOCX content is unsupported.")


def _style_index(document: WordDocument) -> tuple[dict, dict]:
    styles = {}
    defaults = {}
    for default in document.styles.element.xpath("./w:docDefaults"):
        _check_visibility(default)
    for style in document.styles:
        key = style.style_id
        if not key or key in styles:
            raise ValueError("Missing or ambiguous DOCX style ID.")
        styles[key] = style
        if style.element.get(qn("w:default")) in {"1", "true", "on"}:
            kind = style.element.get(qn("w:type"), "paragraph")
            if kind in defaults:
                raise ValueError("Ambiguous default DOCX style.")
            defaults[kind] = key
    return styles, defaults


def _visible_style_name(refs, kind: str, styles: dict, defaults: dict) -> str:
    # Resolve explicit IDs ourselves: python-docx can substitute a default for
    # a missing style or silently stop at a broken basedOn reference.
    if len(refs) > 1:
        raise ValueError("Ambiguous DOCX style reference.")
    key = refs[0].get(qn("w:val")) if refs else defaults.get(kind)
    if not refs and key is None and kind == "character":
        return ""
    seen = set()
    while True:
        style = styles.get(key)
        if key in seen or style is None or style.element.get(qn("w:type"), "paragraph") != kind:
            raise ValueError("Invalid or cyclic DOCX style inheritance.")
        if not seen:
            name = style.name or ""
        seen.add(key)
        _check_visibility(style.element)
        parents = style.element.findall(qn("w:basedOn"))
        if not parents:
            return name
        if len(parents) != 1:
            raise ValueError("Ambiguous DOCX style inheritance.")
        key = parents[0].get(qn("w:val"))


def _extract(document: WordDocument, *, personal: bool = False) -> tuple[Resume, tuple[PassageLocation, ...]]:
    body = document.element.body
    if body is None:
        raise ValueError("Missing DOCX document body.")
    if any(child.tag not in {qn("w:p"), qn("w:sectPr")} for child in body):
        raise ValueError("Unsupported DOCX layout, including tables.")
    if len(document.sections) != 1 or body.xpath(
        ".//w:cols[@w:num and @w:num!='1'] | .//w:cols/w:col[2] | "
        ".//w:headerReference | .//w:footerReference | "
        ".//w:ins | .//w:del | .//w:pPrChange | .//w:rPrChange"
    ):
        raise ValueError("Unsupported DOCX layout or revisions.")
    _check_visibility(body)
    styles, defaults = _style_index(document)
    passages = []
    locations = []
    section = None
    headings = set()
    for index, paragraph in enumerate(document.paragraphs):
        # Reject structures that paragraph.text could silently omit.
        if paragraph._p.xpath(
            "./*[not(self::w:pPr or self::w:r)] | "
            "./w:r/*[not(self::w:rPr or self::w:t or self::w:tab or self::w:br or self::w:cr)]"
        ):
            raise ValueError("Unsupported DOCX paragraph structure.")
        text = paragraph.text
        if not text.strip():
            continue
        style_name = _visible_style_name(
            paragraph._p.xpath("./w:pPr/w:pStyle"), "paragraph", styles, defaults
        )
        runs = paragraph.runs
        for run in runs:
            _visible_style_name(run._r.xpath("./w:rPr/w:rStyle"), "character", styles, defaults)
        if personal and (style_name.startswith("Heading ") or style_name in {"Title", "Subtitle"}
                         or text in HEADINGS):
            # Personal documents retain visible headings and need no fixture-specific section.
            section, heading_index = text, index
        elif text in HEADINGS and (style_name.startswith("Heading ") or style_name == "Normal"):
            if text in headings:
                raise ValueError("Ambiguous repeated section heading.")
            headings.add(text)
            section, heading_index = text, index
            continue
        elif (not personal and not section) or style_name not in {"Normal", "List Bullet", "List Paragraph"}:
            raise ValueError("Unsupported paragraph style or unrecognized section heading.")
        if personal and not section:
            section, heading_index = "Document", index
        # Canonical XML bytes are hashable and independent of attribute ordering.
        formats = {
            etree.tostring(r._r.rPr, method="c14n", exclusive=True, with_comments=False)
            if r._r.rPr is not None else b""
            for r in runs if r.text
        }
        if len(formats) != 1:
            raise ValueError("Unsupported mixed paragraph formatting.")
        key = f"R{len(passages) + 1}"
        passages.append(ResumePassage(id=key, text=text))
        locations.append(PassageLocation(
            passage_id=key, section=section, heading_index=heading_index, paragraph_index=index,
        ))
    if not passages:
        raise ValueError("No resume passages found.")
    return Resume(passages=tuple(passages)), tuple(locations)


def parse_resume(content: bytes, *, personal: bool = False) -> tuple[Resume, tuple[PassageLocation, ...]]:
    if not content or len(content) > DOCX_LIMIT:
        raise ValueError("Empty or oversized DOCX file.")
    try:
        _check_archive(content)
        document = Document(BytesIO(content))
    except (BadZipFile, DeflateError, etree.XMLSyntaxError, OpcError, KeyError,
            PythonDocxError, NotImplementedError, EOFError) as exc:
        raise ValueError("Invalid or corrupted DOCX file.") from exc
    try:
        return _extract(document, personal=True) if personal else _extract(document)
    except (PythonDocxError, etree.C14NError) as exc:
        raise ValueError("Invalid DOCX document structure.") from exc


def _decode(raw: bytes, label: str) -> str:
    try:
        text = raw.decode("utf-8-sig")
    except UnicodeDecodeError as exc:
        raise ValueError(f"{label} must be UTF-8.") from exc
    if any(ord(c) < 32 and c not in "\t\r\n" for c in text):
        raise ValueError(f"Invalid control character in {label}.")
    return text


def _unique_fields(pairs: list[tuple[str, object]]) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("Duplicate JSON field.")
        result[key] = value
    return result


def looks_like_job(text: str) -> bool:
    """Screen for combined English job signals without selecting a mock response."""
    role = re.search(
        r"\b(developer|engineer|manager|assistant|analyst|architect|designer|specialist|"
        r"technician|consultant|scientist|coordinator|role|position|job)\b", text, re.I
    )
    hiring = re.search(r"\b(hiring|seeking|looking for|join our team)\b", text, re.I)
    duties = re.search(
        r"\b(requires?|required|requirements?|must|experience|skills?|responsibilities|"
        r"qualifications?|proficient|you will|design|build|manage|develop|maintain)\b", text, re.I
    )
    if role or hiring:
        return bool(duties or (role and hiring))
    # An unfamiliar title can still introduce a recognizably structured posting.
    title, _, body = text.strip().partition("\n")
    return 1 <= len(title.split()) <= 8 and bool(re.search(
        r"\b(responsibilities|qualifications|requirements|you will|must have|must know)\b",
        body, re.I,
    ))


def load_snapshot(paths: Sources, resume_bytes: bytes) -> InputSnapshot:
    resume, locations = parse_resume(resume_bytes)
    jd = read_file(paths.jd, ".txt", JD_LIMIT)
    facts = read_file(paths.facts, ".json", FACTS_LIMIT)
    original_jd = _decode(jd, "Job description")
    text = original_jd.replace("\r\n", "\n").replace("\r", "\n").rstrip("\n")
    if not looks_like_job(text):
        raise ValueError(
            "Invalid job description for this demo. Provide a role and its requirements "
            "using a supported English example."
        )
    try:
        records = json.loads(_decode(facts, "Facts"), object_pairs_hook=_unique_fields)
        confirmed = TypeAdapter(tuple[CareerFact, ...]).validate_python(records)
    except (json.JSONDecodeError, ValidationError, RecursionError) as exc:
        raise ValueError("Invalid confirmed facts JSON. Expected an array of id/text records.") from exc
    data = AnalysisInput(
        resume=resume, job_description=JobDescription(text=text), confirmed_facts=confirmed,
    )
    index_evidence(data)
    return InputSnapshot(
        data=data, locations=locations, original_jd=original_jd,
        resume_sha256=sha256(resume_bytes).hexdigest(),
        jd_sha256=sha256(jd).hexdigest(), facts_sha256=sha256(facts).hexdigest(),
    )


def check_target(snapshot: InputSnapshot, result: AnalysisResult) -> None:
    edit = result.suggestion
    if edit is None:
        return
    matches = [p.id for p in snapshot.data.resume.passages if p.text == edit.original_text]
    locations = [loc for loc in snapshot.locations if loc.passage_id == edit.target_id]
    if matches != [edit.target_id] or len(locations) != 1:
        raise ValueError("Ambiguous or missing resume target. Review manually.")


def verify_sources(paths: Sources, snapshot: InputSnapshot, result: AnalysisResult) -> None:
    try:
        current = load_snapshot(paths, read_file(paths.resume, ".docx", DOCX_LIMIT))
    except (OSError, ValueError) as exc:
        raise ValueError("Cannot verify source files. Run a new analysis.") from exc
    if current != snapshot:
        raise ValueError("Source files changed. Run a new analysis.")
    check_target(current, result)
