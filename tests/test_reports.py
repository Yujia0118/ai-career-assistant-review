from pathlib import Path

import pytest

from career_assistant import reports
from career_assistant.mock_ai_service import SCENARIOS


def test_report_is_traceable(snapshot):
    text = reports.render_report(42, snapshot, SCENARIOS["default"].response).decode("utf-8")
    assert "Run ID: 42" in text and "OFFLINE MOCK" in text
    edit = SCENARIOS["default"].response.suggestion
    for value in (edit.original_text, edit.suggested_text, edit.reason, snapshot.resume_sha256,
                  "[R1] Resume", "[F1] Confirmed fact", snapshot.data.confirmed_facts[0].text):
        assert value in text


def test_no_report_without_suggestion(snapshot):
    with pytest.raises(ValueError):
        reports.render_report(1, snapshot, SCENARIOS["adequate"].response)


@pytest.mark.parametrize("name", [
    "../outside.txt", "resume.docx", "C:\\report.txt", "report_2_20261010_101010_aaaaaaaa.txt",
])
def test_managed_path_only(workspace, name):
    with pytest.raises(ValueError):
        reports.write_report(1, name, b"test")
    assert not Path("output").exists()


def test_exclusive_creation_preserves_files(workspace):
    name = reports.report_name(1)
    reports.write_report(1, name, b"existing")
    with pytest.raises(FileExistsError):
        reports.write_report(1, name, b"new")
    assert reports.report_path(1, name).read_bytes() == b"existing"
