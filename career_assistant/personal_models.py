"""Separate provider proposals, session sources and local review decisions."""

from dataclasses import dataclass
from typing import Literal

from .models import Model
from .personal_documents import PersonalError, Source


@dataclass(frozen=True)
class Materials:
    resume: Source
    experience: tuple[Source, ...]
    job: Source
    session: bool = False

    def __post_init__(self):
        if not (0 if self.session else 1) <= len(self.experience) <= 10:
            raise PersonalError("Select 1 to 10 supporting experience documents.")
        ids = [p.id for source in self.sources for p in source.passages]
        if len(ids) != len(set(ids)):
            raise PersonalError("Duplicate passage IDs. Select distinct documents.")

    @property
    def sources(self) -> tuple[Source, ...]:
        return self.resume, *self.experience, self.job

    def verify(self) -> None:
        for source in self.sources:
            source.verify()


class Recommendation(Model):
    target_id: str
    original: str
    replacement: str
    rationale: str
    requirement_id: str
    evidence_ids: tuple[str, ...]
    priority: Literal["high", "medium", "low"]


class PersonalResult(Model):
    recommendations: tuple[Recommendation, ...]
    no_change_reason: str | None


@dataclass(frozen=True)
class Review:
    item: Recommendation
    decision: Literal["accept", "reject", "skip", "blocked"]
    verified: bool = False

    def __post_init__(self):
        if self.decision == "accept" and not self.verified:
            raise PersonalError("Acceptance requires separate factual verification.")


@dataclass(frozen=True)
class Response:
    text: str
    usage: str


class Location(Model):
    source: str
    page: int | None
    passage_id: str | None


class Coverage(Location):
    status: Literal["read", "omitted", "unreadable", "truncated"]


class Candidate(Location):
    quote: str
    fact: str
    project: str
    actor: Literal["individual", "team", "unknown"]
    kind: Literal["body", "heading", "contact", "other"]
    polarity: Literal["positive", "negative", "uncertain", "disputed", "inferred"]
    checks: tuple[Literal["figure", "date", "title", "ownership", "skill"], ...]


class Extraction(Model):
    coverage: tuple[Coverage, ...]
    candidates: tuple[Candidate, ...]


@dataclass(frozen=True)
class Evidence:
    id: str
    candidate: Candidate
    location: str
    state: Literal["pending", "verified", "rejected", "skipped", "disputed"] = "pending"
    correction: str = ""

    @property
    def claim_key(self) -> tuple:
        """Identity within one immutable source version, independent of interpretation."""
        c = self.candidate
        return c.source, c.page, c.passage_id, c.quote, c.project, c.actor

    @property
    def assessable(self) -> bool:
        c = self.candidate
        return (self.state == "verified" and c.polarity in ("positive", "negative")
                and c.actor != "unknown" and c.kind == "body" and bool(c.project.strip()))

    @property
    def usable(self) -> bool:
        return self.assessable and self.candidate.polarity == "positive"


@dataclass(frozen=True)
class SessionProfile:
    sources: tuple[Source, ...]
    evidence: tuple[Evidence, ...]
    warnings: tuple[str, ...]
    revision: int = 1

    def verify(self) -> None:
        for source in self.sources:
            source.verify()

    def conflicting_ids(self) -> set[str]:
        """Resolve by source occurrence, never by provider order or candidate ID."""
        versions = {s.id: s.digest for s in self.sources}
        groups = {}
        for item in self.evidence:
            c = item.candidate
            # Only an explicit rejection withdraws an interpretation. Skipping,
            # disputing or verifying a sibling cannot choose between opposites.
            if item.state == "rejected" or c.polarity not in ("positive", "negative"):
                continue
            key = (versions[c.source], item.claim_key)
            groups.setdefault(key, []).append(item)
        conflicts = set()
        for group in groups.values():
            if len({e.candidate.polarity for e in group}) > 1:
                conflicts.update(e.id for e in group)
        return conflicts


class Assessment(Model):
    requirement_id: str
    status: Literal["Supported", "Partial", "Unknown", "Unmet", "Disputed"]
    evidence_ids: tuple[str, ...]
    eligibility: bool


class JobResult(Model):
    overview: str
    assessments: tuple[Assessment, ...]
    recommendations: tuple[Recommendation, ...]
    directions: tuple[str, ...]
    outcome: Literal["edits", "adequate", "gap", "mismatch"]
    summary: str


@dataclass(frozen=True)
class Job:
    number: int
    description: Source
    supplement: str = ""


@dataclass(frozen=True)
class Decisions:
    job: Job
    profile: SessionProfile
    reviews: tuple[Review, ...]
