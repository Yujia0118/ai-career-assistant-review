"""Predefined analyses and evidence reviews for exact synthetic inputs only."""

from dataclasses import dataclass

from .ai_service import AnalysisError
from .models import (
    AnalysisInput,
    AnalysisResult,
    InputSnapshot,
    ReplacementSuggestion,
    RequirementAssessment,
    RequirementStatus,
)
from .sample_data import ADEQUATE_INPUT, DEFAULT_INPUT, MISMATCH_INPUT
from .validation import ReviewOutcome


@dataclass(frozen=True)
class MockAIService:
    expected_input: AnalysisInput
    response: AnalysisResult
    review_outcome: ReviewOutcome

    def analyze(self, data: AnalysisInput) -> AnalysisResult:
        if data != self.expected_input:
            raise AnalysisError("Unsupported input for this mock scenario.")
        return self.response

    def review_evidence(self, data: AnalysisInput, result: AnalysisResult) -> ReviewOutcome:
        """Replay a separate fixture verdict. No meaning is inferred from the text."""
        if data != self.expected_input or result != self.response:
            return ReviewOutcome.UNCERTAIN
        return self.review_outcome


DEMO_SECTION = "Work Experience"


def match_scenario(snapshot: InputSnapshot) -> tuple[str, MockAIService]:
    """Bind a fixture to both its exact input and the demonstrated context."""
    matches = [
        (name, service) for name, service in SCENARIOS.items()
        if snapshot.data == service.expected_input
    ]
    if not matches or any(loc.section != DEMO_SECTION for loc in snapshot.locations):
        raise AnalysisError("Unsupported mock input. Use an exact synthetic demo dataset.")
    if len(matches) != 1:
        raise AnalysisError("Ambiguous mock configuration.")
    return matches[0]


SCENARIOS = {
    "default": MockAIService(
        expected_input=DEFAULT_INPUT,
        response=AnalysisResult(
            match_score=75,
            requirements=(
                RequirementAssessment(
                    requirement="Python programming",
                    status=RequirementStatus.SUPPORTED,
                    is_hard_requirement=True,
                    evidence_ids=("R1",),
                    explanation="The resume describes writing Python scripts.",
                ),
                RequirementAssessment(
                    requirement="At least 3 years of professional SQL experience",
                    status=RequirementStatus.UNMET,
                    is_hard_requirement=True,
                    evidence_ids=("F2",),
                    explanation="SQL experience totals one year. The role requires three.",
                ),
                RequirementAssessment(
                    requirement="AWS experience",
                    status=RequirementStatus.UNKNOWN,
                    is_hard_requirement=True,
                    evidence_ids=(),
                    explanation="AWS experience is unconfirmed.",
                ),
                RequirementAssessment(
                    requirement="CSV processing",
                    status=RequirementStatus.SUPPORTED,
                    is_hard_requirement=False,
                    evidence_ids=("F1",),
                    explanation="The confirmed fact describes CSV automation.",
                ),
            ),
            suggestion=ReplacementSuggestion(
                target_id="R1",
                original_text="Built Python scripts for data processing.",
                suggested_text="Developed Python scripts to automate CSV processing.",
                reason="Names the preferred CSV skill and explains what the scripts automated.",
                evidence_ids=("R1", "F1"),
            ),
        ),
        review_outcome=ReviewOutcome.SUPPORTED,
    ),
    "mismatch": MockAIService(
        expected_input=MISMATCH_INPUT,
        response=AnalysisResult(
            match_score=10,
            requirements=(
                RequirementAssessment(
                    requirement="Mechanical engineering degree",
                    status=RequirementStatus.UNKNOWN,
                    is_hard_requirement=True,
                    evidence_ids=(),
                    explanation="No mechanical engineering degree is documented.",
                ),
                RequirementAssessment(
                    requirement="Industrial CAD experience",
                    status=RequirementStatus.UNKNOWN,
                    is_hard_requirement=True,
                    evidence_ids=(),
                    explanation="Industrial CAD experience is unconfirmed.",
                ),
            ),
            no_suggestion_reason=(
                "Python automation work does not establish either engineering requirement."
            ),
        ),
        review_outcome=ReviewOutcome.SUPPORTED,
    ),
    "adequate": MockAIService(
        expected_input=ADEQUATE_INPUT,
        response=AnalysisResult(
            match_score=100,
            requirements=(
                RequirementAssessment(
                    requirement="Python scripting for CSV automation",
                    status=RequirementStatus.SUPPORTED,
                    is_hard_requirement=True,
                    evidence_ids=("R1",),
                    explanation="The resume explicitly describes this work.",
                ),
            ),
            no_suggestion_reason=(
                "The original passage already describes Python and CSV automation."
            ),
        ),
        review_outcome=ReviewOutcome.SUPPORTED,
    ),
}
