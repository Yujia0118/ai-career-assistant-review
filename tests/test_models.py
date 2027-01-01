import pytest
from pydantic import ValidationError

from career_assistant.mock_ai_service import SCENARIOS
from career_assistant.models import AnalysisResult, JobDescription, Resume, ResumePassage


@pytest.fixture
def response():
    return SCENARIOS["default"].response.model_dump()


@pytest.mark.parametrize("score", [0, 50, 85.5, 100, 0.0, 100.0])
def test_score_preserves_value_and_type(response, score):
    response["match_score"] = score
    result = AnalysisResult.model_validate(response)
    assert result.match_score == score
    assert type(result.match_score) is type(score)


@pytest.mark.parametrize(
    "score",
    [-1, -0.1, 100.1, 101, "85", True, False, None, float("nan"), float("inf"), -float("inf")],
)
def test_invalid_score(response, score):
    response["match_score"] = score
    with pytest.raises(ValidationError, match="match_score"):
        AnalysisResult.model_validate(response)


@pytest.mark.parametrize("field", ["match_score", "requirements"])
def test_required_response_fields(response, field):
    del response[field]
    with pytest.raises(ValidationError, match=field):
        AnalysisResult.model_validate(response)


@pytest.mark.parametrize(
    "changes",
    [
        {"suggestion": None},
        {"no_suggestion_reason": "Already clear."},
        {"suggestion": None, "no_suggestion_reason": "   "},
        {"requirements": ()},
        {"accept": True},
    ],
)
def test_invalid_outcome_or_response(response, changes):
    with pytest.raises(ValidationError):
        AnalysisResult.model_validate(response | changes)


def test_multiple_suggestions_rejected(response):
    response["suggestion"] = [response["suggestion"]] * 2
    with pytest.raises(ValidationError, match="suggestion"):
        AnalysisResult.model_validate(response)


@pytest.mark.parametrize("field", ["original_text", "suggested_text", "reason", "evidence_ids"])
def test_suggestion_requires_all_review_elements(response, field):
    response["suggestion"][field] = () if field == "evidence_ids" else " "
    with pytest.raises(ValidationError, match=field):
        AnalysisResult.model_validate(response)


def test_invalid_status(response):
    response["requirements"][0]["status"] = "Probably"
    with pytest.raises(ValidationError, match="status"):
        AnalysisResult.model_validate(response)


def test_empty_sources_rejected_and_original_spacing_preserved():
    with pytest.raises(ValidationError):
        JobDescription(text=" \t\n")
    with pytest.raises(ValidationError):
        Resume(passages=())
    passage = ResumePassage(id="R1", text="  Original wording. ")
    assert passage.text == "  Original wording. "
