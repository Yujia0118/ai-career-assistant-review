"""Structured inputs and responses shared by the workflow and services."""

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import BaseModel, ConfigDict, Field, StrictBool, field_validator, model_validator

# Require visible text without stripping whitespace from the original passage.
Text = Annotated[str, Field(pattern=r"\S")]


class Model(BaseModel):
    # Keep snapshots immutable and recheck existing instances at workflow boundaries.
    model_config = ConfigDict(extra="forbid", frozen=True, revalidate_instances="always")


class ResumePassage(Model):
    id: Text
    text: Text


class Resume(Model):
    passages: tuple[ResumePassage, ...] = Field(min_length=1)


class JobDescription(Model):
    text: Text


class CareerFact(Model):
    id: Text
    text: Text


class AnalysisInput(Model):
    resume: Resume
    job_description: JobDescription
    confirmed_facts: tuple[CareerFact, ...]


class PassageLocation(Model):
    passage_id: Text
    section: Text
    heading_index: int
    paragraph_index: int


class InputSnapshot(Model):
    data: AnalysisInput
    locations: tuple[PassageLocation, ...]
    original_jd: Text
    resume_sha256: Text
    jd_sha256: Text
    facts_sha256: Text


class Review(Model):
    # A cancelled interaction has no decision. No Suggestion has no Review at all.
    decision: Literal["keep", "reject", "accept"] | None = None
    facts_confirmed: StrictBool = False

    @model_validator(mode="after")
    def check_confirmation(self) -> Self:
        if self.facts_confirmed != (self.decision == "accept"):
            raise ValueError("Only Accept requires factual confirmation.")
        return self


class OutputStatus(StrEnum):
    NOT_ATTEMPTED = "not_attempted"
    PENDING = "pending"
    GENERATED = "generated"
    FAILED = "failed"


class RequirementStatus(StrEnum):
    SUPPORTED = "Supported"
    UNMET = "Unmet"
    UNKNOWN = "Unknown"


class RequirementAssessment(Model):
    requirement: Text
    status: RequirementStatus
    is_hard_requirement: StrictBool
    evidence_ids: tuple[Text, ...]
    explanation: Text


class ReplacementSuggestion(Model):
    target_id: Text
    original_text: Text
    suggested_text: Text
    reason: Text
    evidence_ids: tuple[Text, ...] = Field(min_length=1)


class AnalysisResult(Model):
    match_score: int | float = Field(ge=0, le=100, allow_inf_nan=False)
    requirements: tuple[RequirementAssessment, ...] = Field(min_length=1)
    suggestion: ReplacementSuggestion | None = None
    no_suggestion_reason: Text | None = None

    @field_validator("match_score", mode="before")
    @classmethod
    def check_score_type(cls, value: object) -> int | float:
        # bool is a subclass of int. Check the exact type before coercion.
        if type(value) not in (int, float):
            raise ValueError("Match score must be an integer or float.")
        return value

    @model_validator(mode="after")
    def check_outcome(self) -> Self:
        if (self.suggestion is None) == (self.no_suggestion_reason is None):
            raise ValueError("Provide either one suggestion or a no-suggestion reason.")
        return self
