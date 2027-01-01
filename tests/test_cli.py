import subprocess
import sys
from dataclasses import replace
from pathlib import Path

import pytest

from career_assistant.ai_service import AnalysisError
from career_assistant.cli import main
from career_assistant.mock_ai_service import SCENARIOS, MockAIService
from career_assistant.validation import ReviewOutcome


def test_module_entry_point():
    completed = subprocess.run(
        [sys.executable, "-m", "career_assistant"],
        cwd=Path(__file__).resolve().parents[1],
        capture_output=True,
        text=True,
        timeout=15,
    )
    assert completed.returncode == 0, completed.stderr
    assert "OFFLINE MOCK DEMO" in completed.stdout
    assert "Estimated match: 75 / 100" in completed.stdout
    assert "RESUME SUGGESTION" in completed.stdout
    assert "Supporting evidence:" in completed.stdout


def test_default_analysis_and_readable_evidence(capsys):
    assert main([]) == 0
    output = capsys.readouterr().out
    assert "not a hiring probability" in output
    hard = output.split("HARD REQUIREMENTS")[1].split("OTHER REQUIREMENTS")[0]
    assert "[Supported] Python programming" in hard
    assert "[Unmet] At least 3 years of professional SQL experience" in hard
    assert "[Unknown] AWS experience" in hard
    assert "[Supported] CSV processing" in output.split("OTHER REQUIREMENTS")[1]
    warnings = output.split("HARD REQUIREMENT WARNINGS")[1]
    assert "Known gap: SQL experience totals one year" in warnings
    assert "Missing evidence: AWS experience is unconfirmed." in warnings
    suggestion = output.split("RESUME SUGGESTION")[1]
    service = SCENARIOS["default"]
    edit = service.response.suggestion
    assert f"Original:  {edit.original_text}" in suggestion
    assert f"Suggested: {edit.suggested_text}" in suggestion
    assert f"Reason: {edit.reason}" in suggestion
    evidence = suggestion.split("Supporting evidence:")[1]
    assert "[R1] Resume | Built Python scripts for data processing." in evidence
    fact = service.expected_input.confirmed_facts[0]
    assert f"[F1] Confirmed fact | {fact.text}" in evidence


@pytest.mark.parametrize(
    ("name", "reason"),
    [("mismatch", "does not establish"), ("adequate", "already describes")],
)
def test_no_suggestion_success(capsys, name, reason):
    assert main(["--scenario", name]) == 0
    output = capsys.readouterr().out
    assert "OFFLINE MOCK DEMO" in output
    assert reason in output.split("NO SUGGESTION")[1]
    assert "Suggested:" not in output
    assert "No resume changes applied." in output
    if name == "mismatch":
        assert "Known gap" not in output
        assert output.count("Missing evidence") == 2


@pytest.mark.parametrize("score", [0, 85.5, 100])
def test_cli_displays_fixture_score_without_rounding(monkeypatch, capsys, score):
    service = SCENARIOS["default"]
    response = service.response.model_copy(update={"match_score": score})
    monkeypatch.setitem(SCENARIOS, "default", replace(service, response=response))
    assert main([]) == 0
    assert f"Estimated match: {score} / 100" in capsys.readouterr().out


@pytest.mark.parametrize(
    ("failure", "message"),
    [
        ("invalid-score", "match_score"),
        ("service", "Service unavailable"),
        ("unsupported", "Evidence review blocked"),
    ],
)
def test_failure_is_distinct_from_no_suggestion(monkeypatch, capsys, failure, message):
    service = SCENARIOS["default"]
    if failure == "invalid-score":
        broken = service.response.model_copy(update={"match_score": -1})
        monkeypatch.setitem(SCENARIOS, "default", replace(service, response=broken))
    elif failure == "service":
        def unavailable(self, data):
            raise AnalysisError("Service unavailable.")

        monkeypatch.setattr(MockAIService, "analyze", unavailable)
    else:
        blocked = replace(service, review_outcome=ReviewOutcome.UNSUPPORTED)
        monkeypatch.setitem(SCENARIOS, "default", blocked)

    assert main([]) == 1
    captured = capsys.readouterr()
    assert "Mock" in captured.err and "failed" in captured.err
    assert message in captured.err
    assert not captured.out


def test_unknown_scenario_does_not_fall_back_to_default(capsys):
    with pytest.raises(SystemExit) as error:
        main(["--scenario", "unrecognized"])
    assert error.value.code == 2
    captured = capsys.readouterr()
    assert "invalid choice" in captured.err
    assert not captured.out
