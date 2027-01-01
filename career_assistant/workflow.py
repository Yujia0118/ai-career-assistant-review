"""Coordinate validated analysis, explicit authorization and local publication."""

import sqlite3
from collections.abc import Callable
from contextlib import closing
from hashlib import sha256

from pydantic import ValidationError

from . import documents, reports, storage
from .ai_service import AIService, AnalysisError
from .mock_ai_service import match_scenario
from .models import AnalysisInput, AnalysisResult, InputSnapshot, Review
from .validation import EvidenceReview, ReviewOutcome, index_evidence, validate_references


def run_analysis(
    data: AnalysisInput, service: AIService, review: EvidenceReview
) -> AnalysisResult:
    data = AnalysisInput.model_validate(data)
    sources = index_evidence(data)
    result = AnalysisResult.model_validate(service.analyze(data))
    validate_references(result, sources)
    outcome = review(data, result)
    if outcome is not ReviewOutcome.SUPPORTED:
        raise ValueError(f"Evidence review blocked the analysis ({outcome}).")
    return result


def _publish(
    db: sqlite3.Connection, run_id: int, paths: documents.Sources,
    snapshot: InputSnapshot, result: AnalysisResult,
) -> str:
    content = reports.render_report(run_id, snapshot, result)
    pending = storage.history(db, run_id)[0]
    if (pending["output_status"] != "pending" or pending["decision"] != "accept"
            or not pending["facts_confirmed"] or sha256(content).hexdigest() != pending["output_sha256"]):
        raise ValueError("Unverified report authorization.")
    name = pending["output_path"]
    for attempt in range(5):
        if attempt:
            name = storage.change_pending_name(db, run_id)
        documents.verify_sources(paths, snapshot, result)
        try:
            reports.write_report(run_id, name, content)
            return name
        except FileExistsError:
            continue
    raise ValueError("Unable to reserve a unique report path.")


def run_files(
    paths: documents.Sources,
    present: Callable[[AnalysisInput, AnalysisResult], Review | None],
    show: Callable[[str], None],
    warn: Callable[[str], None],
) -> int:
    original = documents.read_file(paths.resume, ".docx", documents.DOCX_LIMIT)
    before = sha256(original).hexdigest()
    scenario = result = review = None
    analysis_error = output_error = None
    accepted = False
    with closing(storage.connect()) as db:
        try:
            snapshot = documents.load_snapshot(paths, original)
            try:
                scenario, service = match_scenario(snapshot)
                candidate = run_analysis(snapshot.data, service, service.review_evidence)
                documents.check_target(snapshot, candidate)
                result = candidate
            except ValidationError:
                analysis_error = "Invalid mock response."
            except (AnalysisError, ValueError) as exc:
                analysis_error = str(exc) or "Mock service unavailable."

            if analysis_error:
                warn(f"Analysis failed: {analysis_error}")
            else:
                review = present(snapshot.data, result)
                if review is not None:
                    review = Review.model_validate(review)
                    accepted = review.decision == "accept"
            run_id = storage.save_run(db, snapshot, scenario, result, review, analysis_error)
            show(f"History saved: Run #{run_id}")
            if review:
                show(f"Review decision: {review.decision.upper()}" if review.decision else "Cancelled")
            if accepted:
                try:
                    name = _publish(db, run_id, paths, snapshot, result)
                except (OSError, ValueError) as exc:
                    output_error = str(exc) or "Unable to write or verify the report."
                    warn(f"Report failed: {output_error}")
                else:
                    show(f"Report generated: output/{name}")
        finally:
            # Check on failures and cancellations too. Never restore a modified file.
            try:
                after = sha256(documents.read_file(paths.resume, ".docx", documents.DOCX_LIMIT)).hexdigest()
                integrity = "unchanged" if before == after else "changed"
            except (OSError, ValueError):
                after, integrity = None, "unverified"
            if integrity == "unchanged":
                show("Original resume integrity: VERIFIED")
            else:
                warn(f"Resume {integrity}. Any report may be stale. Run a new analysis.")
        try:
            storage.finish_run(db, run_id, after, integrity, accepted, output_error)
        except sqlite3.Error:
            warn("Final history update failed. Check history after restart.")
            return 1
    if analysis_error or output_error or integrity != "unchanged":
        return 1
    return 130 if review and review.decision is None else 0
