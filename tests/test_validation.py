import pytest

from career_assistant.mock_ai_service import SCENARIOS
from career_assistant.models import AnalysisResult, CareerFact, RequirementStatus
from career_assistant.sample_data import DEFAULT_INPUT
from career_assistant.validation import index_evidence, validate_references


@pytest.fixture
def response():
    return SCENARIOS["default"].response.model_dump()


@pytest.mark.parametrize("duplicate_id", ["R1", "F1"])
def test_duplicate_source_ids_are_ambiguous(duplicate_id):
    duplicate = CareerFact(id=duplicate_id, text="A different fact.")
    data = DEFAULT_INPUT.model_copy(
        update={"confirmed_facts": (*DEFAULT_INPUT.confirmed_facts, duplicate)}
    )
    with pytest.raises(ValueError, match="Duplicate evidence ID"):
        index_evidence(data)


@pytest.mark.parametrize(
    ("field", "value", "message"),
    [
        ("target_id", "R99", "resume passage"),
        ("target_id", "F1", "resume passage"),
        ("original_text", "Different wording.", "original text"),
        ("evidence_ids", ("R1", "F99"), "Unresolved"),
        ("evidence_ids", ("F1", "F1"), "Duplicate"),
        ("evidence_ids", ("job_description",), "Unresolved"),
    ],
)
def test_invalid_suggestion_references(response, field, value, message):
    response["suggestion"][field] = value
    with pytest.raises(ValueError, match=message):
        validate_references(AnalysisResult(**response), index_evidence(DEFAULT_INPUT))


@pytest.mark.parametrize("status", [RequirementStatus.SUPPORTED, RequirementStatus.UNMET])
def test_conclusive_status_requires_evidence(response, status):
    response["requirements"][2]["status"] = status
    with pytest.raises(ValueError, match="must be Unknown"):
        validate_references(AnalysisResult(**response), index_evidence(DEFAULT_INPUT))


def test_invalid_reference_even_without_suggestion():
    service = SCENARIOS["adequate"]
    response = service.response.model_dump()
    response["requirements"][0]["evidence_ids"] = ("missing",)
    with pytest.raises(ValueError, match="Unresolved"):
        validate_references(AnalysisResult(**response), index_evidence(service.expected_input))
