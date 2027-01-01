from dataclasses import replace

import pytest
from pydantic import ValidationError

from career_assistant.ai_service import AnalysisError
from career_assistant.mock_ai_service import SCENARIOS, MockAIService
from career_assistant.models import AnalysisInput, AnalysisResult, RequirementStatus
from career_assistant.sample_data import DEFAULT_INPUT
from career_assistant.validation import ReviewOutcome, index_evidence, validate_references
from career_assistant.workflow import run_analysis


@pytest.mark.parametrize("scenario", ["default", "mismatch", "adequate"])
def test_workflow_preserves_sources(scenario):
    service = SCENARIOS[scenario]
    data = service.expected_input
    before = data.model_dump()
    result = run_analysis(data, service, service.review_evidence)
    assert data.model_dump() == before
    assert result == service.response
    if scenario == "default":
        assert result.suggestion is not None
        assert result.no_suggestion_reason is None
    else:
        assert result.suggestion is None
        assert result.no_suggestion_reason


def test_incomplete_sql_evidence_remains_unknown():
    fields = DEFAULT_INPUT.model_dump()
    fields["confirmed_facts"][1]["text"] = "Used SQL on a one-year project."
    data = AnalysisInput(**fields)
    response = SCENARIOS["default"].response.model_dump()
    sql = response["requirements"][1]
    sql["status"] = RequirementStatus.UNKNOWN
    sql["explanation"] = "Total professional SQL experience is unknown."
    service = MockAIService(data, AnalysisResult(**response), ReviewOutcome.SUPPORTED)
    result = run_analysis(data, service, service.review_evidence)
    assert result.requirements[1].status == RequirementStatus.UNKNOWN
    assert result.requirements[1].evidence_ids == ("F2",)


@pytest.mark.parametrize(
    ("fact", "claim", "verdict"),
    [
        ("Contributed to CSV automation.", "Led CSV automation.", ReviewOutcome.UNSUPPORTED),
        ("Developed CSV automation.", "Cut costs by 40%.", ReviewOutcome.UNSUPPORTED),
        ("Developed CSV automation.", "May have saved time.", ReviewOutcome.UNCERTAIN),
        ("Led CSV automation.", "Led CSV automation.", ReviewOutcome.SUPPORTED),
    ],
    ids=["inflated-role", "invented-metric", "uncertain-impact", "confirmed-leadership"],
)
def test_predefined_claim_reviews_with_resolvable_references(fact, claim, verdict):
    fields = DEFAULT_INPUT.model_dump()
    fields["confirmed_facts"][0]["text"] = fact
    data = AnalysisInput(**fields)
    response = SCENARIOS["default"].response.model_dump()
    response["suggestion"].update(suggested_text=claim, reason="Clarify the contribution.")
    service = MockAIService(data, AnalysisResult(**response), verdict)

    # All IDs resolve, even for a claim the synthetic review marks unsupported.
    validate_references(service.response, index_evidence(data))
    if verdict == ReviewOutcome.SUPPORTED:
        result = run_analysis(data, service, service.review_evidence)
        assert result.suggestion.suggested_text == claim
    else:
        with pytest.raises(ValueError, match=f"blocked.*{verdict}"):
            run_analysis(data, service, service.review_evidence)


@pytest.mark.parametrize(
    ("changes", "message"),
    [
        ({"match_score": True}, "match_score"),
        ({"match_score": 101}, "match_score"),
        ({"suggestion": None}, "either one suggestion"),
    ],
)
def test_revalidate_malformed_service_result(changes, message):
    service = SCENARIOS["default"]
    # model_copy(update=...) deliberately bypasses Pydantic validation.
    broken = replace(service, response=service.response.model_copy(update=changes))
    with pytest.raises(ValidationError, match=message):
        run_analysis(DEFAULT_INPUT, broken, broken.review_evidence)


def test_revalidate_nested_suggestion_before_review():
    service = SCENARIOS["default"]
    edit = service.response.suggestion.model_copy(update={"suggested_text": " "})
    broken = replace(service, response=service.response.model_copy(update={"suggestion": edit}))
    with pytest.raises(ValidationError, match="suggested_text"):
        run_analysis(DEFAULT_INPUT, broken, broken.review_evidence)


def test_positive_review_cannot_override_invalid_references():
    service = SCENARIOS["default"]
    edit = service.response.suggestion.model_copy(update={"evidence_ids": ("missing",)})
    broken = replace(service, response=service.response.model_copy(update={"suggestion": edit}))
    with pytest.raises(ValueError, match="Unresolved"):
        run_analysis(DEFAULT_INPUT, broken, broken.review_evidence)


def test_service_failure_stops_before_review_and_preserves_input():
    class UnavailableService:
        def analyze(self, data):
            raise AnalysisError("Service unavailable.")

    def unexpected_review(data, result):
        pytest.fail("A failed service must not trigger review.")

    before = DEFAULT_INPUT.model_dump()
    with pytest.raises(AnalysisError, match="Service unavailable"):
        run_analysis(DEFAULT_INPUT, UnavailableService(), unexpected_review)
    assert DEFAULT_INPUT.model_dump() == before
