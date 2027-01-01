"""Synthetic PDF / DOCX fixtures, independent of the owner's documents."""

import pytest
from docx import Document
from pypdf import PdfWriter
from pypdf.generic import DecodedStreamObject, DictionaryObject, NameObject

from career_assistant import personal_cli
from career_assistant.cli import main
from career_assistant.personal_documents import PersonalError, extract, job_description


def write_pdf(path, pages, *, encrypted=False):
    writer = PdfWriter()
    font = DictionaryObject({
        NameObject("/Type"): NameObject("/Font"), NameObject("/Subtype"): NameObject("/Type1"),
        NameObject("/BaseFont"): NameObject("/Helvetica"),
    })
    for commands in pages:
        page = writer.add_blank_page(width=612, height=792)
        page["/Resources"][NameObject("/Font")] = DictionaryObject({NameObject("/F1"): font})
        stream = DecodedStreamObject()
        stream.set_data(b"BT /F1 12 Tf 40 720 Td " + commands + b" ET")
        page[NameObject("/Contents")] = writer._add_object(stream)
    if encrypted:
        writer.encrypt("synthetic")
    writer.write(path)


def test_pdf_identity_order_and_spacing(tmp_path):
    path = tmp_path / "Example.PDF"
    write_pdf(path, [b"(  First line.) Tj 0 -20 Td (Second.) Tj", b"(Last.) Tj"])
    source = extract(path, "E2")
    assert [(p.id, p.text) for p in source.passages] == [
        ("E2-P1-1", "  First line."), ("E2-P1-2", "Second."), ("E2-P2-1", "Last.")
    ]
    source.verify()
    path.write_bytes(b"changed")
    with pytest.raises(PersonalError, match="changed"):
        source.verify()


def test_right_aligned_resume_fields(tmp_path):
    path = tmp_path / "resume.pdf"
    write_pdf(path, [
        b"(Software Engineer) Tj 390 0 Td (Jan 2020 - Present) Tj "
        b"-390 -20 Td (Acme) Tj 390 0 Td [(Boston, ) 10 (MA)] TJ "
        b"-390 -20 Td (Built tools.) Tj"
    ])
    source = extract(path, "R1")
    assert [(p.id, p.text) for p in source.passages] == [
        ("R1-P1-1", "Software Engineer Jan 2020 - Present"),
        ("R1-P1-2", "Acme Boston, MA"),
        ("R1-P1-3", "Built tools."),
    ]
    source.verify()


def test_pagination_before_and_after_body(tmp_path):
    path = tmp_path / "experience.pdf"
    write_pdf(path, [
        b"1 0 0 1 280 30 Tm (Page 1 of 2) Tj 1 0 0 1 40 720 Tm (Notes) Tj 0 -20 Td (Details) Tj",
        b"(More notes) Tj 1 0 0 1 280 30 Tm (2) Tj",
    ])
    source = extract(path, "E1")
    assert [(p.id, p.text) for p in source.passages] == [
        ("E1-P1-1", "Notes"), ("E1-P1-2", "Details"), ("E1-P1-3", "Page 1 of 2"),
        ("E1-P2-1", "More notes"), ("E1-P2-2", "2"),
    ]
    source.verify()


def test_right_aligned_pagination_in_footer(tmp_path):
    path = tmp_path / "notes.pdf"
    write_pdf(path, [b"(Details) Tj 1 0 0 1 40 30 Tm (Notes) Tj 430 0 Td (1 / 1) Tj"])
    assert [p.text for p in extract(path, "E1").passages] == ["Details", "Notes 1 / 1"]


@pytest.mark.parametrize("commands", [
    b"(Role) Tj 390 0 Td (2020 - 2023) Tj -390 0 Td (Other column) Tj",
    b"(Role) Tj 390 0 Td (2020 - 2023) Tj 20 0 Td (More text) Tj",
    b"(Role) Tj 390 0 Td (Projects) Tj",
    b"(Role) Tj 390 0 Td (Page 1 of 1) Tj",
    b"1 0 0 1 280 30 Tm (1) Tj",
    b"1 0 0 1 280 30 Tm (Project 1) Tj 1 0 0 1 40 720 Tm (Notes) Tj",
    b"1 0 0 1 280 30 Tm (Page 2 of 3) Tj 1 0 0 1 40 720 Tm (Notes) Tj",
    b"1 0 0 1 280 300 Tm (1) Tj 1 0 0 1 40 720 Tm (Notes) Tj",
    b"1 0 0 1 280 30 Tm (1) Tj 1 0 0 1 40 700 Tm (Left) Tj 390 0 Td (Right) Tj",
])
def test_ambiguous_layout_still_stops(tmp_path, commands):
    path = tmp_path / "layout.pdf"
    write_pdf(path, [commands])
    with pytest.raises(PersonalError, match="page 1"):
        extract(path, "R1")


@pytest.mark.parametrize("commands", [
    b"", b"3 Tr (Hidden) Tj", b"(Left) Tj 290 0 Td (Right) Tj",
    b"(Bottom) Tj 30 50 Td (Top) Tj", b"0 1 -1 0 20 20 Tm (Side) Tj",
])
def test_stop_unreliable_page(tmp_path, commands):
    path = tmp_path / "layout.pdf"
    write_pdf(path, [b"(OK) Tj", commands])
    with pytest.raises(PersonalError, match="page 2"):
        extract(path, "R1")


@pytest.mark.parametrize("problem", ["broken", "encrypted", "many", "oversize"])
def test_pdf_limits(tmp_path, problem):
    path = tmp_path / "x.pdf"
    if problem in ("broken", "oversize"):
        path.write_bytes(b"not pdf" if problem == "broken" else bytes(8 * 1024 * 1024 + 1))
    else:
        write_pdf(path, [b"(X) Tj"] * (31 if problem == "many" else 1), encrypted=problem == "encrypted")
    with pytest.raises(PersonalError):
        extract(path, "E1")


def test_personal_docx_requires_no_mock_heading(tmp_path):
    path = tmp_path / "experience.docx"
    doc = Document()
    doc.add_heading("Education", 1)
    doc.add_paragraph("  Actual spacing.  ")
    doc.save(path)
    source = extract(path, "E1")
    assert source.passages[1].text == "  Actual spacing.  "
    assert source.passages[1].location == "paragraph 2"
    assert source.passages[0].text == "Education"
    doc.add_table(1, 2)
    doc.save(path)
    with pytest.raises(PersonalError):
        extract(path, "E1")


@pytest.mark.parametrize("browse", ["manual", "dialog", "fallback"])
def test_preview_without_history_or_network(tmp_path, monkeypatch, capsys, browse):
    path = tmp_path / "sample.pdf"
    write_pdf(path, [b"(Hello.) Tj"])
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("socket.socket.connect", lambda *a: pytest.fail("network"))
    monkeypatch.setattr("sqlite3.connect", lambda *a: pytest.fail("database"))
    monkeypatch.setattr(personal_cli, "_browse", lambda _: str(path) if browse == "dialog" else "")
    answers = iter(["R"] + ([] if browse == "manual" else ["B"]) + [f'"{path}"'])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    assert main(["preview"]) == 0
    assert "[R1-P1-1] page 1, line 1 | Hello." in capsys.readouterr().out
    assert list(tmp_path.iterdir()) == [path]


def test_job_file_and_paste(tmp_path):
    path = tmp_path / "job.txt"
    path.write_bytes(b"Developer\r\nRequired: Python")
    assert job_description(path).passages == job_description("Developer\nRequired: Python").passages
    for text in ("", "Cake", "Developer\nRequired: \x1bPython"):
        with pytest.raises(PersonalError):
            job_description(text)


@pytest.mark.parametrize("layout", [False, True])
def test_native_independent_of_local_preview(tmp_path, layout):
    from career_assistant.personal_requests import extraction
    from career_assistant import pricing

    path = tmp_path / "sample.pdf"
    write_pdf(path, [b"(Left) Tj 310 0 Td (Right) Tj" if layout else b"(Body.) Tj"])
    if layout:
        with pytest.raises(PersonalError, match="layout"):
            extract(path, "R1")
    else:
        assert extract(path, "R1").passages[0].text == "Body."
    native = extract(path, "R1", native=True)
    assert native.raw == path.read_bytes() and native.pages == 1
    assert not native.passages and native.native
    request = extraction((native,), pricing.MODEL)
    assert "input_file" in request.shared and "sample.pdf" not in request.shared


@pytest.mark.parametrize("case", ["malformed", "encrypted", "oversize", "pages", "script", "attachment"])
def test_native_blocks_unsafe(tmp_path, case):
    path = tmp_path / "unsafe.pdf"
    if case in ("malformed", "oversize"):
        path.write_bytes(b"not PDF" if case == "malformed" else bytes(8 * 1024 * 1024 + 1))
    elif case in ("script", "attachment"):
        writer = PdfWriter()
        writer.add_blank_page(width=612, height=792)
        if case == "script":
            writer.root_object[NameObject("/OpenAction")] = DictionaryObject({
                NameObject("/S"): NameObject("/JavaScript"),
            })
        else:
            writer.add_attachment("extra.txt", b"hidden")
        writer.write(path)
    else:
        write_pdf(path, [b"(Body) Tj"] * (31 if case == "pages" else 1), encrypted=case == "encrypted")
    with pytest.raises(PersonalError):
        extract(path, "R1", native=True)


def test_total_page_limit(tmp_path):
    from career_assistant.personal_requests import extraction
    from career_assistant import pricing

    paths = [tmp_path / f"{key}.pdf" for key in ("R1", "E1")]
    write_pdf(paths[0], [b"(First.) Tj"] * 30)
    write_pdf(paths[1], [b"(Second.) Tj"] * 11)
    sources = tuple(extract(path, path.stem, native=True) for path in paths)
    with pytest.raises(PersonalError, match="40 PDF"):
        extraction(sources, pricing.MODEL)


def test_story_utf8_lines_and_unsafe_content(tmp_path):
    path = tmp_path / "story.txt"
    path.write_bytes(b"Line one\r\n\r\nLine three")
    source = extract(path, "E1")
    assert source.passages[1].location == "line 3"
    for raw in (b"\xff", b"\x1b", bytes(256 * 1024 + 1)):
        path.write_bytes(raw)
        with pytest.raises(PersonalError):
            extract(path, "E1")
