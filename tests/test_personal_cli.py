import json

import pytest
from docx import Document

from career_assistant.cli import main
from career_assistant import personal_workflow as workflow
from career_assistant.personal_models import Response


@pytest.fixture(autouse=True)
def no_storage_or_network(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sqlite3.connect", lambda *a: pytest.fail("database"))
    monkeypatch.setattr("socket.socket.connect", lambda *a: pytest.fail("network"))


def run(monkeypatch, answers, flags=("--demo",)):
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda prompt="": next(replies))
    return main(["personal", *flags])


def test_demo(monkeypatch, capsys, tmp_path):
    assert run(monkeypatch, ["SIMULATE", "Y", "A", "Y", "R", "N"]) == 0
    text = capsys.readouterr().out
    assert text.index("1/2 | HIGH") < text.index("2/2 | MEDIUM")
    final = text.split("APPROVED REPLACEMENTS (1)")[1]
    assert "CSV processing" in final and "weekly" not in final
    assert not list(tmp_path.iterdir())


@pytest.mark.parametrize("answer", ["U", "N", "S"])
def test_facts_independent_of_accept(monkeypatch, capsys, answer):
    assert run(monkeypatch, ["SIMULATE", "A", answer, "S"]) == 0
    assert "APPROVED REPLACEMENTS (0)" in capsys.readouterr().out


@pytest.mark.parametrize("answers", [[""], ["SEND"], ["SIMULATE", "C"], ["SIMULATE", "Y", "C"]])
def test_cancel(monkeypatch, tmp_path, answers):
    assert run(monkeypatch, answers) == 130
    assert not list(tmp_path.iterdir())


def test_no_suggestion(monkeypatch, capsys):
    monkeypatch.setattr(workflow.SimulatedService, "analyze", lambda *_: Response(
        '{"recommendations": [], "no_change_reason":"Already adequate."}', "Simulated"))
    assert run(monkeypatch, ["SIMULATE"]) == 0
    assert "NO SUGGESTION | Already adequate." in capsys.readouterr().out


@pytest.mark.parametrize("paste", [True, False])
def test_interactive_documents(monkeypatch, tmp_path, capsys, paste):
    sample = workflow.sample_materials()
    paths = []
    for source in sample.sources[:-1]:
        doc = Document()
        for passage in source.passages:
            doc.add_paragraph(passage.text)
        path = tmp_path / (source.id + ".docx")
        doc.save(path)
        paths.append(str(path))
    job = tmp_path / "role.txt"
    lines = [p.text for p in sample.job.passages]
    job.write_text("\n".join(lines), encoding="utf-8")
    answers = [paths[0], paths[1], "Y", paths[2], "N"]
    answers += ["P", *lines, "."] if paste else ["F", str(job)]
    answers += ["Y", "SIMULATE", "Y", "A", "S", "N"]
    assert run(monkeypatch, answers, ()) == 0
    text = capsys.readouterr().out
    assert "APPROVED REPLACEMENTS (1)" in text and "E2-D1" in text
    assert str(tmp_path) not in text
    assert len(list(tmp_path.iterdir())) == 4


@pytest.mark.parametrize("save", [False, True])
def test_mixed_recommendations_review_and_export(monkeypatch, tmp_path, capsys, caplog, save):
    originals = ["Built Python scripts.", "Cut latency.", "Reported profit.", "Created reports."]
    good = "Built Python scripts for CSV processing."
    conflict = "• Cut latency by 20\u00a0%."
    for name, lines in [
        ("resume.docx", originals),
        ("experience.docx", [good, "Cut latency by 25%.", conflict,
                             "Reported an increase in profit.", "Reported a 5% decrease in cancellations."]),
    ]:
        doc = Document()
        for line in lines:
            doc.add_paragraph(line)
        doc.save(name)
    (tmp_path / "job.txt").write_text("Data Analyst\nRequires Python for CSV processing.", encoding="utf-8")
    sources = {p: p.read_bytes() for p in tmp_path.iterdir()}
    items = []
    for index, (replacement, refs) in enumerate([
        (good, ["E1-D1"]), ("Cut latency by 25%.", ["E1-D2"]),
        ("Reported a decrease in profit.", ["E1-D4", "E1-D5"]), ("and", []),
    ], 1):
        target = f"R1-D{index}"
        items.append(dict(target_id=target, original=originals[index - 1], replacement=replacement,
                          rationale="Synthetic review.", requirement_id="J-2",
                          evidence_ids=[target, *refs], priority="high"))
    response = Response(json.dumps({"recommendations": items, "no_change_reason": None}), "Simulation")
    monkeypatch.setattr(workflow.SimulatedService, "analyze", lambda *_: response)
    answers = iter(["resume.docx", "experience.docx", "N", "F", "job.txt", "Y", "SIMULATE"])
    prompts = []

    def reply(prompt):
        prompts.append(prompt)
        # Try to accept every offered edit. Only the supported one may be offered.
        if "every claim" in prompt:
            return "Y"
        if "[A] Accept" in prompt:
            return "A"
        if "Type SAVE" in prompt:
            assert set(tmp_path.iterdir()) == set(sources)
            return "SAVE" if save else ""
        return next(answers)

    monkeypatch.setattr("builtins.input", reply)
    assert main(["personal"]) == 0
    assert sum("every claim" in p for p in prompts) == 1
    assert sum("[A] Accept" in p for p in prompts) == 1
    assert sum("Type SAVE" in p for p in prompts) == 1
    captured = capsys.readouterr()
    assert not captured.err and conflict not in caplog.text
    assert f"[E1-D3] paragraph 3 | {conflict}" in captured.out
    assert [s for s in captured.out.splitlines() if s.startswith("Proposed:")] == [f"Proposed: {good}"]
    reasons = [s for s in captured.out.splitlines() if s.startswith("Blocked:")]
    assert len(reasons) == 3
    for category, reason in zip(["metric attribution", "direction", "substantive"], reasons, strict=True):
        assert category in reason
    expected = f"[R1-D1] paragraph 1\nOriginal: {originals[0]}\nReplacement: {good}\n"
    final = captured.out.split("APPROVED REPLACEMENTS (1)\n")[1]
    assert final.startswith(expected) and final.count("Replacement:") == 1
    allowed = set(sources)
    if save:
        output, = (tmp_path / "output").glob("approved_*.txt")
        assert output.read_bytes() == expected.encode("utf-8")
        allowed.update([output.parent, output])
    assert set(tmp_path.rglob("*")) == allowed
    assert all(p.read_bytes() == raw for p, raw in sources.items())
