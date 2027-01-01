"""Only synthetic input files and separately approved exports may survive a session."""

from pathlib import Path
from types import SimpleNamespace

import pytest
from docx import Document

from career_assistant import personal_workflow as workflow, pricing, reports
from career_assistant.cli import main

MARKER = "SYNTHETIC_PRIVATE_MARKER_009"


@pytest.fixture
def session(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("socket.socket.connect", lambda *args: pytest.fail("network"))
    monkeypatch.setattr("sqlite3.connect", lambda *args: pytest.fail("sqlite"))
    monkeypatch.setattr(workflow, "date", SimpleNamespace(today=lambda: pricing.VERIFIED))
    for name in ("TMP", "TEMP", "TMPDIR"):
        monkeypatch.setenv(name, str(tmp_path))
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    sample = workflow.sample_materials()
    for doc in sample.sources[:-1]:
        f = Document()
        for p in doc.passages:
            f.add_paragraph(p.text)
        f.add_paragraph(MARKER)
        f.save(f"{doc.id}.docx")
    Path("role.txt").write_text("Python Developer\nRequires CSV and SQL\n" + MARKER, encoding="utf-8")
    original = {f: f.read_bytes() for f in tmp_path.iterdir()}

    def run(answers, *flags):
        inputs = iter(["R1.docx", "E1.docx", "Y", "E2.docx", "N", "F", "role.txt", *answers])

        def reply(prompt=""):
            answer = next(inputs)
            if isinstance(answer, type):
                raise answer
            if callable(answer):
                return answer()
            return answer

        monkeypatch.setattr("builtins.input", reply)
        return main(["personal", *flags])

    return original, run


@pytest.mark.parametrize(("replies", "exit_code"), [
    (["N"], 1),
    (["Y", "N"], 130),
    (["Y", EOFError], 130),
    (["Y", "SIMULATE", KeyboardInterrupt], 130),
    (["Y", "SIMULATE", "Y", "A", "C"], 130),
    (["Y", "SIMULATE", "Y", "A", "Y", "R", "no"], 0),
    (["Y", "SIMULATE", "Y", "A", "U", EOFError], 130),
])
def test_no_persistence(session, tmp_path, capsys, caplog, replies, exit_code):
    original, run = session
    assert run(replies) == exit_code
    transcript = capsys.readouterr()
    assert MARKER in transcript.out  # Explicit local preview only.
    assert MARKER not in transcript.err + caplog.text
    assert {p: p.read_bytes() for p in tmp_path.rglob("*")} == original


@pytest.mark.parametrize("reply", ["C", "SEND", "SIMULATE", ""])
def test_denied_before_key_lookup(session, monkeypatch, reply, tmp_path):
    original, run = session
    monkeypatch.setattr("career_assistant.openai_service.OpenAIService.analyze",
                        lambda *a: pytest.fail("called without consent"))
    assert run(["Y", reply], "--live") == 130
    assert set(tmp_path.iterdir()) == set(original)


def test_sdk_failure_redacted(session, monkeypatch, tmp_path, capsys, caplog):
    original, run = session

    def fail(*args):
        raise RuntimeError(MARKER)

    monkeypatch.setattr(workflow.SimulatedService, "analyze", fail)
    assert run(["Y", "SIMULATE"]) == 1
    assert MARKER not in capsys.readouterr().err + caplog.text
    assert {p: p.read_bytes() for p in tmp_path.rglob("*")} == original


def test_only_export_accepted_text(session, tmp_path):
    original, run = session
    assert run(["Y", "SIMULATE", "Y", "A", "Y", "R", "SAVE"]) == 0
    exported, = (tmp_path / "output").glob("approved_*.txt")
    text = exported.read_text(encoding="utf-8")
    assert "CSV processing" in text and "weekly" not in text and MARKER not in text
    assert all(f.read_bytes() == raw for f, raw in original.items())
    assert not (tmp_path / "data").exists()


@pytest.mark.parametrize("name", ["R1.docx", "E1.docx", "E2.docx", "role.txt"])
@pytest.mark.parametrize("stage", ["authorize", "review", "export"])
def test_stale_inputs_abort(session, name, stage, tmp_path, capsys):
    original, run = session
    answers = ["Y", "SIMULATE", "Y", "A", "S", "SAVE"]
    index = {"authorize": 1, "review": 4, "export": 5}[stage]
    answer = answers[index]

    def change():
        Path(name).write_bytes(b"external change")
        return answer

    answers[index] = change
    assert run(answers) == 1
    assert "fresh analysis" in capsys.readouterr().err
    assert Path(name).read_bytes() == b"external change"
    assert set(tmp_path.iterdir()) == set(original)


def test_failed_write_does_not_revoke_decision(session, tmp_path, capsys):
    _, run = session
    (tmp_path / "output").write_bytes(b"existing")
    assert run(["Y", "SIMULATE", "Y", "A", "S", "SAVE"]) == 1
    assert "accepted, export failed" in capsys.readouterr().err
    assert (tmp_path / "output").read_bytes() == b"existing"


def test_existing_export_preserved(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    names = iter([SimpleNamespace(hex=s) for s in ("first", "first", "second")])
    monkeypatch.setattr(reports, "uuid4", lambda: next(names))
    old = reports.write_approved_text("old")
    new = reports.write_approved_text("new")
    assert new != old
    assert (tmp_path / "output" / old).read_bytes() == b"old\n"


def test_source_changed_during_export(session, monkeypatch, capsys):
    _, run = session
    write = reports.write_approved_text

    def change_after_write(text):
        name = write(text)
        Path("E1.docx").write_bytes(b"external change")
        return name

    monkeypatch.setattr(reports, "write_approved_text", change_after_write)
    assert run(["Y", "SIMULATE", "Y", "A", "S", "SAVE"]) == 1
    captured = capsys.readouterr()
    assert "may be stale" in captured.err and "Saved output/" not in captured.out
    assert Path("E1.docx").read_bytes() == b"external change"
