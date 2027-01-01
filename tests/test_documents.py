from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest
from docx import Document
from docx.enum.style import WD_STYLE_TYPE
from docx.oxml import OxmlElement
from docx.shared import Pt
from lxml import etree

from career_assistant import documents as docs
from career_assistant.ai_service import AnalysisError
from career_assistant.mock_ai_service import SCENARIOS, match_scenario
from scripts.generate_demo_data import generate


def load(sources):
    return docs.load_snapshot(sources, docs.read_file(sources.resume, ".docx", docs.DOCX_LIMIT))


@pytest.mark.parametrize("name", SCENARIOS)
def test_reconstruct_fixtures(workspace, name):
    folder = workspace / "input/demo" / name
    paths = docs.Sources(folder / "resume.docx", folder / "job.txt", folder / "confirmed.json")
    snapshot = load(paths)
    assert snapshot == load(paths)
    assert snapshot.data == SCENARIOS[name].expected_input
    assert match_scenario(snapshot) == (name, SCENARIOS[name])
    assert snapshot.locations[0].paragraph_index == 1
    assert snapshot.original_jd.endswith("\n")


def test_generator_preserves_existing_files(workspace, input_hashes):
    before = input_hashes()
    with pytest.raises(FileExistsError):
        generate()
    assert input_hashes() == before


@pytest.mark.parametrize("ending", ["", "\n", "\r", "\r\n\r\n"])
def test_jd_line_endings_and_utf8_bom(sources, ending):
    expected = SCENARIOS["default"].expected_input
    text = expected.job_description.text.replace("\n", "\r\n") + ending
    sources.jd.write_bytes(text.encode("utf-8-sig"))
    snapshot = load(sources)
    assert snapshot.original_jd == text
    assert snapshot.data == expected


@pytest.mark.parametrize("field", ["resume", "jd", "facts"])
def test_missing_empty_wrong_suffix(sources, field):
    path = getattr(sources, field)
    for bad in (path.with_name("missing" + path.suffix), path.with_suffix(".pdf")):
        with pytest.raises(ValueError):
            docs.read_file(bad, path.suffix, 100)
    path.write_bytes(b"")
    with pytest.raises(ValueError):
        load(sources)


@pytest.mark.parametrize("content", [b"  \n", b"\xff", b"\x00role", b"Banana bread recipe."])
def test_invalid_job(sources, content):
    sources.jd.write_bytes(content)
    with pytest.raises(ValueError, match="[Jj]ob description"):
        load(sources)


@pytest.mark.parametrize("content", [
    b"\xff", b"broken", b"{}", b'[{"id":"F1","text":" "}]',
    b'[{"id":"F1","text":"a","text":"b"}]', b'[{"id":"F1","text":"a","extra":1}]',
    b'[{"id":"R1","text":"x"}]', b'[{"id":"F1","text":"a"},{"id":"F1","text":"b"}]',
])
def test_invalid_facts(sources, content):
    sources.facts.write_bytes(content)
    with pytest.raises(ValueError):
        load(sources)


@pytest.mark.parametrize("limit", ["DOCX_LIMIT", "JD_LIMIT", "FACTS_LIMIT", "EXPANDED_LIMIT", "MEMBER_LIMIT"])
def test_enforced_resource_limits(monkeypatch, sources, limit):
    monkeypatch.setattr(docs, limit, 1)
    with pytest.raises(ValueError):
        load(sources)


@pytest.mark.parametrize("name,raw", [
    ("../evil.xml", b""), ("/absolute", b""), ("C:/absolute", b""),
    ("..\\file", b""), ("%2e%2e/evil", b""), ("WORD/document.xml", b""),
    ("word/vbaProject.bin", b"macro"),
    ("custom.xml", b'<!DOCTYPE x><x/>'),
    ("extra.rels", b'<Relationships><Relationship TargetMode="External"/></Relationships>'),
])
def test_unsafe_archive_entries(sources, name, raw):
    with ZipFile(sources.resume, "a") as package:
        package.writestr(name, raw)
    with pytest.raises(ValueError):
        load(sources)


def test_macro_content_type_even_without_vba_filename():
    stream = BytesIO()
    with ZipFile(stream, "w") as archive:
        archive.writestr("[Content_Types].xml", '<Types><Override ContentType="macroEnabled"/></Types>')
    with pytest.raises(ValueError, match="Macro"):
        docs.parse_resume(stream.getvalue())


def test_corrupt_docx():
    with pytest.raises(ValueError, match="corrupted"):
        docs.parse_resume(b"not a zip")


@pytest.mark.parametrize("part,problem", [
    ("word/document.xml", "namespace"),
    ("word/document.xml", "no_body"),
    ("word/document.xml", "extra_body"),
    ("word/styles.xml", "namespace"),
    ("word/styles.xml", "wrong_child"),
    ("_rels/.rels", "namespace"),
    ("_rels/.rels", "no_target"),
    ("_rels/.rels", "no_main"),
    ("word/_rels/document.xml.rels", "wrong_styles"),
    ("[Content_Types].xml", "namespace"),
    ("[Content_Types].xml", "no_attribute"),
    ("[Content_Types].xml", "no_styles_mapping"),
    ("[Content_Types].xml", "wrong_main_type"),
])
def test_well_formed_but_invalid_docx_structure(sources, part, problem):
    stream = BytesIO()
    with ZipFile(sources.resume) as original, ZipFile(stream, "w") as modified:
        root = etree.fromstring(original.read(part))
        if problem == "namespace":
            root.tag = "{urn:wrong}" + etree.QName(root).localname
        elif problem == "no_body":
            root.remove(root.find(docs.qn("w:body")))
        elif problem == "extra_body":
            etree.SubElement(root, docs.qn("w:body"))
        elif problem == "wrong_child":
            etree.SubElement(root, docs.qn("w:body"))
        elif problem == "no_target":
            del root[0].attrib["Target"]
        elif problem == "no_main":
            root.remove(next(rel for rel in root if rel.get("Target") == "word/document.xml"))
        elif problem == "wrong_styles":
            next(rel for rel in root if rel.get("Target") == "styles.xml").set("Target", "settings.xml")
        elif problem == "no_attribute":
            del root[0].attrib["Extension"]
        elif problem == "no_styles_mapping":
            root.remove(next(item for item in root if item.get("PartName") == "/word/styles.xml"))
        elif problem == "wrong_main_type":
            main = next(item for item in root if item.get("PartName") == "/word/document.xml")
            main.set("ContentType", "application/xml")
        for name in original.namelist():
            modified.writestr(name, etree.tostring(root) if name == part else original.read(name))
    with pytest.raises(ValueError, match="Invalid DOCX structure"):
        docs.parse_resume(stream.getvalue())


def test_unrelated_attribute_error_remains_visible(sources, monkeypatch):
    def broken_extractor(document):
        raise AttributeError("internal defect")

    monkeypatch.setattr(docs, "_extract", broken_extractor)
    with pytest.raises(AttributeError, match="internal defect"):
        load(sources)


@pytest.mark.parametrize("layout", [
    "empty", "table", "columns", "mixed", "hidden", "textbox", "unknown", "repeated",
])
def test_unsupported_layout(sources, layout):
    document = Document()
    if layout != "empty":
        document.add_heading("Other" if layout == "unknown" else "Projects", 1)
        p = document.add_paragraph("Some text")
        if layout == "table":
            document.add_table(rows=1, cols=1)
        elif layout == "columns":
            document.element.body.xpath(".//w:cols")[0].set(docs.qn("w:num"), "2")
        elif layout == "mixed":
            p.add_run("bold").bold = True
        elif layout == "hidden":
            p.runs[0].font.hidden = True
        elif layout == "textbox":
            p.runs[0]._r.append(OxmlElement("w:txbxContent"))
        elif layout == "repeated":
            document.add_heading("Projects", 1)
    document.save(sources.resume)
    with pytest.raises(ValueError):
        load(sources)


def test_location_and_exact_spacing(sources):
    doc = Document()
    doc.add_paragraph("Work Experience")
    doc.add_paragraph()
    doc.add_paragraph("  Original wording. ")
    doc.add_heading("Projects", 1)
    doc.add_paragraph("Project", style="List Bullet")
    doc.save(sources.resume)
    snapshot = load(sources)
    assert [(p.id, p.text) for p in snapshot.data.resume.passages] == [
        ("R1", "  Original wording. "), ("R2", "Project"),
    ]
    assert [(p.heading_index, p.paragraph_index) for p in snapshot.locations] == [(0, 2), (3, 4)]


def test_ambiguous_target(sources):
    doc = Document(sources.resume)
    doc.add_paragraph(doc.paragraphs[1].text)
    doc.save(sources.resume)
    with pytest.raises(ValueError, match="Ambiguous"):
        docs.check_target(load(sources), SCENARIOS["default"].response)


def test_wrong_section_cannot_reuse_review(sources):
    doc = Document(sources.resume)
    doc.paragraphs[0].text = "Projects"
    doc.save(sources.resume)
    with pytest.raises(AnalysisError):
        match_scenario(load(sources))


def test_ambiguous_fixture(snapshot, monkeypatch):
    monkeypatch.setitem(SCENARIOS, "duplicate", SCENARIOS["default"])
    with pytest.raises(AnalysisError, match="Ambiguous"):
        match_scenario(snapshot)


@pytest.mark.parametrize("formatting", ["bold", "11pt", "identical_runs"])
def test_uniform_explicit_format_preserves_text(sources, formatting):
    doc = Document(sources.resume)
    paragraph = doc.paragraphs[1].clear()
    parts = ["  Original ", "wording.  "] if formatting == "identical_runs" else ["  Original wording.  "]
    for part in parts:
        run = paragraph.add_run(part)
        if formatting != "11pt":
            run.bold = True
        if formatting != "bold":
            run.font.size = Pt(11)
    doc.save(sources.resume)
    assert load(sources).data.resume.passages[0].text == "  Original wording.  "


def test_mixed_explicit_format_is_a_layout_error(sources):
    doc = Document(sources.resume)
    paragraph = doc.paragraphs[1]
    paragraph.runs[0].font.size = Pt(11)
    paragraph.add_run("Another size").font.size = Pt(12)
    doc.save(sources.resume)
    with pytest.raises(ValueError, match="mixed paragraph formatting"):
        load(sources)


def test_extraction_programming_error_is_not_reported_as_corruption(monkeypatch, sources):
    def broken_extractor(document):
        raise TypeError("internal error")

    monkeypatch.setattr(docs, "_extract", broken_extractor)
    with pytest.raises(TypeError, match="internal error"):
        load(sources)


@pytest.mark.parametrize("index", [0, 1], ids=["heading", "passage"])
@pytest.mark.parametrize("kind", ["direct", "paragraph", "character", "base_paragraph", "base_character"])
def test_hidden_content_cannot_authorize_output(sources, run_cli, capsys, index, kind):
    doc = Document(sources.resume)
    paragraph = doc.paragraphs[index]
    run = paragraph.runs[0]
    if kind == "direct":
        run.font.hidden = True
    else:
        style = paragraph.style
        if kind.endswith("character"):
            style = doc.styles.add_style("Custom character", WD_STYLE_TYPE.CHARACTER)
            run.style = style
        if kind.startswith("base_"):
            style.base_style = doc.styles.add_style("Middle", style.type)
            style.base_style.base_style = doc.styles.add_style("Ancestor", style.type)
            style = style.base_style.base_style
        style.font.hidden = True
    doc.save(sources.resume)
    assert run_cli("V", "A", "YES") == 1
    out, err = capsys.readouterr()
    assert "Hidden DOCX content" in err and "Suggested:" not in out
    assert not Path("output").exists()


@pytest.mark.parametrize("problem", ["cycle", "self", "missing", "empty", "duplicate", "wrong_kind"])
def test_malformed_style_chains_are_rejected(sources, run_cli, capsys, problem):
    doc = Document(sources.resume)
    style = doc.styles.add_style("Character", WD_STYLE_TYPE.CHARACTER)
    doc.paragraphs[0].runs[0].style = style
    parent = doc.styles.add_style("Parent", WD_STYLE_TYPE.CHARACTER)
    style.base_style = parent
    if problem == "cycle":
        parent.base_style = style
    elif problem == "self":
        parent.base_style = parent
    elif problem == "missing":
        parent.element.basedOn_val = "MissingStyle"
    elif problem == "empty":
        parent.element.append(OxmlElement("w:basedOn"))
    elif problem == "duplicate":
        style.element.append(OxmlElement("w:basedOn"))
    elif problem == "wrong_kind":
        parent.base_style = doc.styles["Normal"]
    doc.save(sources.resume)
    assert run_cli("V", "A", "YES") == 1
    assert "style inheritance" in capsys.readouterr().err
    assert not Path("output").exists()


@pytest.mark.parametrize("case", ["document_default", "character_default", "missing_style", "duplicate_id"])
def test_hidden_defaults_and_unreliable_style_references(sources, run_cli, case):
    doc = Document(sources.resume)
    if case == "document_default":
        props, = doc.styles.element.xpath("./w:docDefaults/w:rPrDefault/w:rPr")
        props.append(OxmlElement("w:webHidden"))
    elif case == "character_default":
        doc.styles["Default Paragraph Font"].font.hidden = True
    elif case == "missing_style":
        doc.paragraphs[0].runs[0]._r.style = "UnknownCharacterStyle"
    else:
        duplicate = doc.styles.add_style("Duplicate", WD_STYLE_TYPE.CHARACTER)
        duplicate.style_id = "DefaultParagraphFont"
    doc.save(sources.resume)
    assert run_cli("V", "A", "YES") == 1
    assert not Path("output").exists()


def test_visible_character_style_chain_remains_supported(sources):
    doc = Document(sources.resume)
    style = doc.styles.add_style("Visible", WD_STYLE_TYPE.CHARACTER)
    style.base_style = doc.styles.add_style("Visible parent", WD_STYLE_TYPE.CHARACTER)
    style.base_style.font.hidden = False
    for paragraph in doc.paragraphs:
        paragraph.runs[0].style = style
    doc.save(sources.resume)
    assert load(sources).data == SCENARIOS["default"].expected_input
