"""Deterministic reference checks and the separate evidence review contract."""

from collections.abc import Callable
from enum import StrEnum

from .models import AnalysisInput, AnalysisResult, CareerFact, RequirementStatus, ResumePassage


class ReviewOutcome(StrEnum):
    SUPPORTED = "supported"
    UNSUPPORTED = "unsupported"
    UNCERTAIN = "uncertain"


EvidenceReview = Callable[[AnalysisInput, AnalysisResult], ReviewOutcome]
Evidence = ResumePassage | CareerFact


def index_evidence(data: AnalysisInput) -> dict[str, Evidence]:
    """Only resume passages and confirmed facts can establish applicant experience."""
    sources = {}
    for source in (*data.resume.passages, *data.confirmed_facts):
        if source.id in sources:
            raise ValueError("Duplicate evidence ID in the input.")
        sources[source.id] = source
    return sources


def _check_references(ids: tuple[str, ...], sources: dict[str, Evidence]) -> None:
    if len(set(ids)) != len(ids):
        raise ValueError("Duplicate evidence reference.")
    if any(key not in sources for key in ids):
        raise ValueError("Unresolved evidence reference.")


def validate_references(result: AnalysisResult, sources: dict[str, Evidence]) -> None:
    """Verify identity and location. These checks cannot establish semantic support."""
    for item in result.requirements:
        if not item.evidence_ids and item.status != RequirementStatus.UNKNOWN:
            raise ValueError("A requirement without evidence must be Unknown.")
        _check_references(item.evidence_ids, sources)

    edit = result.suggestion
    if edit is None:
        return

    _check_references(edit.evidence_ids, sources)
    target = sources.get(edit.target_id)
    if not isinstance(target, ResumePassage):
        raise ValueError("The edit must target an existing resume passage.")
    if edit.original_text != target.text:
        raise ValueError("The original text does not match the target passage.")
