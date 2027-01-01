"""Local checks gate review. Only a human can confirm the meaning of a citation."""

import re
from collections import Counter
from collections.abc import Iterable

from .personal_documents import PersonalError, UNSAFE
from .personal_models import Materials, PersonalResult, Recommendation

PRIORITY = {"high": 0, "medium": 1, "low": 2}
NUMBER = re.compile(r"[+−-]?[$€£]?\d+(?:[.,]\d+)*(?:%|[kmb]\b|\+)?", re.I)
TECH_ID = re.compile(r"\b(?:S3|EC2|IPv4|HTML5)\b", re.I)
UP = {"increase", "increases", "increased", "rise", "rose"}
DOWN = {"decrease", "decreases", "decreased", "fall", "fell"}
WORD = re.compile(r"[^\W\d_][\w]*(?:[+#]+|\.[a-z]+)?", re.I)
# Allow connective wording, but require source vocabulary for substantive additions.
CONNECTORS = set("a an and as at by for from in into of on or the to through using via with".split())
RISK = re.compile(r"\b(?:led|managed|owned|directed|oversaw|spearheaded|solely|independently|"
                  r"architected|supervised|expert|certified|founded|increased|reduced|saved)\b", re.I)
UNCERTAIN = re.compile(r"\b(?:not|never|without|no|possibly|uncertain|unverified|hypothetical)\b", re.I)
SHARED = re.compile(r"\b(?:team|assisted|helped|participated|supported|contributed|collaborated|we)\b", re.I)


def _words(text: str) -> set[str]:
    return {word.casefold() for word in WORD.findall(text)}


def _safe_text(value: str) -> bool:
    return bool(value.strip()) and len(value) <= 4000 and not UNSAFE.search(value)


def _claim(text: str) -> str:
    # Keep units, signs, word order, project names and qualifiers intact.
    return " ".join(text.split()).removesuffix(".")


def _comparison_claim(text: str) -> str:
    """Conflict comparison only. Never use this form to establish positive support."""
    text = _claim(text).casefold()
    if text.startswith(("• ", "◦ ", "▪ ", "‣ ")):
        text = text[2:]
    text = re.sub(r"(?<=\d) %", "%", text)
    # Trim only decimal zeros in standalone percentages. Retain the sign and unit.
    return re.sub(r"(?<!\S)([+−-]?[0-9]+\.[0-9]+)%(?!\S)",
                  lambda m: m[1].rstrip("0").rstrip(".") + "%", text)


def _without_amount(text: str) -> str:
    """Compare a quantified passage with its unquantified resume target."""
    words = []
    for word in text.split():
        # Keep explicit "Project 1" and "Project 2" labels distinct.
        previous = words[-1].casefold() if words else ""
        if NUMBER.fullmatch(word) and not (previous == "project" and word.isdecimal()):
            if previous in {"by", "of", "to"}:
                words.pop()
        else:
            words.append("a" if word == "an" else word)
    return " ".join(words)


def _has_number(text: str) -> bool:
    # Keep unknown identifiers, version suffixes and adjacent quantities guarded.
    return bool(NUMBER.search(TECH_ID.sub(" ", text)))


def _numeric_support(original: str, replacement: str, cited: list[str], available: Iterable[str]) -> bool:
    """Require one intact citation. Matching a number somewhere is insufficient."""
    target, proposal = _claim(original), _claim(replacement)
    target_context, context = _without_amount(target), _without_amount(proposal)
    if not any(_claim(text) == proposal for text in cited):
        return False
    if _has_number(target):
        # Never substitute existing figures, swap their roles or move them to
        # another project. Allow a directly documented method after the claim.
        if proposal != target and (
            not proposal.startswith((target + " using ", target + " via "))
            or _has_number(proposal[len(target):])
        ):
            return False
    elif target_context != context:
        return False

    # Uncited applicant passages may contradict a claim, but cannot establish it.
    statements = {_comparison_claim(original), _comparison_claim(replacement)}
    contexts = {_without_amount(statement) for statement in statements}
    for text in available:
        if not _has_number(text):
            continue
        claim = _comparison_claim(text)
        if claim not in statements and _without_amount(claim) in contexts:
            return False
    return True


def _direction_context(text: str) -> tuple[list[str], bool, list[str]] | None:
    """Keep both sides of one explicit direction, including the metric and project."""
    words = _comparison_claim(text).split()
    positions = [i for i, word in enumerate(words) if word in UP or word in DOWN]
    if len(positions) != 1:
        return None
    index = positions[0]
    left, right = words[:index], words[index + 1:]
    # Compare "a 2% increase" with "a decrease", or "rose by 2%" with "fell".
    if left and NUMBER.fullmatch(left[-1]) and left[-2:-1] != ["project"]:
        left.pop()
    if left and left[-1] == "an":
        left[-1] = "a"
    if right and NUMBER.fullmatch(right[0]):
        right = right[1:]
    elif len(right) >= 2 and right[0] == "by" and NUMBER.fullmatch(right[1]):
        right = right[2:]
    return left, words[index] in UP, right


def ranked(result: PersonalResult) -> list[Recommendation]:
    if result.recommendations:
        if result.no_change_reason is not None or len(result.recommendations) > 12:
            raise PersonalError("Invalid recommendation count or conflicting outcomes.")
    elif not result.no_change_reason or not _safe_text(result.no_change_reason):
        raise PersonalError("Missing or invalid no-change explanation.")
    return sorted(result.recommendations, key=lambda edit: PRIORITY[edit.priority])


def blocks(materials: Materials, edits: list[Recommendation]) -> list[str | None]:
    resume = {p.id: p.text for p in materials.resume.passages}
    texts = Counter(resume.values())
    evidence = {p.id: p.text for doc in (materials.resume, *materials.experience) for p in doc.passages}
    requirements = {p.id for p in materials.job.passages}
    targets = Counter(item.target_id for item in edits)

    def check(item: Recommendation) -> str | None:
        if (resume.get(item.target_id) != item.original or texts[item.original] != 1
                or targets[item.target_id] != 1):
            return "Missing, conflicting or ambiguous resume target."
        if (item.requirement_id not in requirements or item.target_id not in item.evidence_ids
                or len(set(item.evidence_ids)) != len(item.evidence_ids)
                or any(key not in evidence for key in item.evidence_ids)):
            return "Invalid requirement or evidence reference."
        new = item.replacement
        if (not _safe_text(new) or not _safe_text(item.rationale) or "\n" in new
                or new.strip() == item.original.strip() or not re.search("[A-Za-z]", new)):
            return "Invalid replacement or explanation."
        cited = [evidence[key] for key in item.evidence_ids]
        support = "\n".join(cited)
        if UNCERTAIN.search(support) or UNCERTAIN.search(new):
            return "Potentially negative or uncertain evidence."
        before, after = _words(item.original), _words(new)
        substantive = after - CONNECTORS
        if not substantive:
            return "Replacement lacks substantive supported content."
        # Dropping the amount must not let an opposite direction through.
        if (before & UP and after & DOWN) or (before & DOWN and after & UP):
            return "Possible reversal of the original direction."
        if direction := _direction_context(new):
            left, upward, right = direction
            opposite = left, not upward, right
            if any(_direction_context(text) == opposite for text in evidence.values()):
                return "Conflicting direction in applicant evidence."
        if TECH_ID.findall(new.casefold()) != TECH_ID.findall(item.original.casefold()):
            return "Changed or unsupported technical identifier."
        if _has_number(new) and not _numeric_support(item.original, new, cited, evidence.values()):
            return "Unsupported or ambiguous number, date or metric attribution."
        # A supporting document cannot upgrade the applicant's role on a different project.
        if (not set(RISK.findall(new.lower())) <= set(RISK.findall(item.original.lower()))
                or (SHARED.search(support) and not SHARED.search(new))):
            return "Possible change in responsibility or impact."
        if substantive - _words(support):
            return "New wording lacks direct source support."
        return None

    return [check(item) for item in edits]
