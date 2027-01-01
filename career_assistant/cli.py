"""Console presentation for the offline demo."""

import argparse
import sqlite3
import sys
from contextlib import closing
from pathlib import Path

from pydantic import ValidationError

from . import pricing, storage
from .ai_service import AnalysisError
from .documents import Sources
from .mock_ai_service import SCENARIOS
from .models import AnalysisInput, AnalysisResult, InputSnapshot, RequirementStatus, ResumePassage, Review
from .review import ask_review
from .validation import Evidence, index_evidence
from .workflow import run_analysis, run_files


def _show_evidence(ids: tuple[str, ...], sources: dict[str, Evidence]) -> None:
    for key in ids:
        source = sources[key]
        label = "Resume" if isinstance(source, ResumePassage) else "Confirmed fact"
        print(f"  [{key}] {label} | {source.text}")


def display_analysis(data: AnalysisInput, result: AnalysisResult, *, summary_only: bool = False) -> None:
    sources = index_evidence(data)
    title = data.job_description.text.splitlines()[0]
    print("AI Career Assistant | OFFLINE MOCK DEMO")
    print("Synthetic data, predefined analysis and mock evidence review.")
    print(f"Role: {title}")
    print(f"Estimated match: {result.match_score} / 100 (not a hiring probability)")

    for hard, heading in ((True, "HARD REQUIREMENTS"), (False, "OTHER REQUIREMENTS")):
        items = [item for item in result.requirements if item.is_hard_requirement == hard]
        if not items:
            continue
        print(f"\n{heading}")
        for item in items:
            print(f"[{item.status}] {item.requirement}")
            _show_evidence(item.evidence_ids, sources)
            if not hard and item.status != RequirementStatus.SUPPORTED:
                print(f"  {item.explanation}")

    warnings = [
        item for item in result.requirements
        if item.is_hard_requirement and item.status != RequirementStatus.SUPPORTED
    ]
    if warnings:
        print("\nHARD REQUIREMENT WARNINGS")
        for item in warnings:
            label = "Known gap" if item.status == RequirementStatus.UNMET else "Missing evidence"
            print(f"{label}: {item.explanation}")

    if result.suggestion is None:
        print("\nNO SUGGESTION")
        print(result.no_suggestion_reason)
    elif not summary_only:
        _show_suggestion(data, result)
    if not summary_only:
        print("\nNo resume changes applied.")


def _show_suggestion(data: AnalysisInput, result: AnalysisResult) -> None:
    edit = result.suggestion
    print("\nRESUME SUGGESTION")
    print(f"Original:  {edit.original_text}")
    print(f"Suggested: {edit.suggested_text}")
    print(f"Reason: {edit.reason}")
    print("Supporting evidence:")
    _show_evidence(edit.evidence_ids, index_evidence(data))


def _present(data: AnalysisInput, result: AnalysisResult) -> Review | None:
    display_analysis(data, result, summary_only=True)
    if result.suggestion:
        return ask_review(lambda: _show_suggestion(data, result))
    return None


def _history(run_id: int | None) -> int:
    with closing(storage.connect()) as db:
        storage.recover_pending(db)
        rows = storage.history(db, run_id)
    print("OFFLINE MOCK HISTORY")
    if not rows:
        if run_id is not None:
            raise ValueError("Run not found.")
        print("No saved runs.")
        return 0
    for row in rows:
        snapshot = InputSnapshot.model_validate_json(row["input_snapshot_json"])
        result = AnalysisResult.model_validate_json(row["result_json"]) if row["result_json"] else None
        role = snapshot.data.job_description.text.splitlines()[0] if result else "Analysis failed"
        score = result.match_score if result else "-"
        label = row["decision"] or row["review_state"] or row["outcome"]
        output = row["output_status"] or "not_attempted"
        print(f"#{row['id']} | {row['created_at']} | {role} | {score} | {label} | {output}"
              f" | integrity: {row['integrity_status']}")
        if run_id is not None:
            if result:
                display_analysis(snapshot.data, result, summary_only=True)
                if row["decision"] in {"accept", "reject"}:
                    _show_suggestion(snapshot.data, result)
            if row["facts_confirmed"]:
                print("Factual confirmation: YES")
            if row["output_path"]:
                print(f"Report path ({output}): output/{row['output_path']}")
            if row["error_message"] or row["output_error"]:
                print(f"Error: {row['error_message'] or row['output_error']}")
            print(f"Original resume SHA-256: {row['resume_sha256']}")
    return 0


def _warn(message: str) -> None:
    print(message, file=sys.stderr)


def _history_id(value: str) -> int:
    # SQLite INTEGER parameters are signed 64-bit values.
    maximum = (1 << 63) - 1
    message = f"history ID must be an integer from 1 to {maximum}"
    try:
        run_id = int(value)
    except ValueError as exc:
        raise argparse.ArgumentTypeError(message) from exc
    if not value.isdecimal() or not 1 <= run_id <= maximum:
        raise argparse.ArgumentTypeError(message)
    return run_id


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="AI Career Assistant (default: offline mock demo).")
    parser.add_argument("--scenario", choices=SCENARIOS)
    commands = parser.add_subparsers(dest="command")
    commands.add_parser("preview", help="Preview a PDF, DOCX or TXT story locally without sending or saving it.")
    personal = commands.add_parser("personal", allow_abbrev=False,
                                   help="Review evidence-backed replacements (offline by default).")
    personal.add_argument("--demo", action="store_true", help="Use the built-in synthetic materials.")
    personal.add_argument("--session", action="store_true", help="Review a profile and analyze multiple jobs.")
    personal.add_argument("--live", action="store_true", help="Require separate consent for each OpenAI request.")
    personal.add_argument("--model", default=pricing.MODEL, help="Must have verified pricing.")
    personal.add_argument("--budget", default=str(pricing.BUDGET), help="Estimated USD limit per request.")
    personal.add_argument("--session-budget", default=str(pricing.BUDGET),
                          help="Cumulative estimated USD limit in session mode.")
    run = commands.add_parser("run", help="Review one synthetic file-based analysis.")
    for option in ("resume", "jd", "facts"):
        run.add_argument(f"--{option}", type=Path, required=True)
    run.add_argument("--mode", choices=["mock"], default="mock")
    history = commands.add_parser("history", help="Show recent local runs.")
    history.add_argument("--id", type=_history_id)
    args = parser.parse_args(argv)
    if args.command:
        if args.scenario:
            parser.error("--scenario is only available for the non-interactive demo.")
        if args.command in {"preview", "personal"}:
            from .personal_cli import run_personal
            return run_personal(args)
        try:
            if args.command == "history":
                return _history(args.id)
            return run_files(Sources(args.resume, args.jd, args.facts), _present, print, _warn)
        except ValidationError:
            _warn("Invalid structured input or history record.")
        except sqlite3.Error as exc:
            _warn(f"Database operation failed: {exc}")
        except (OSError, ValueError) as exc:
            _warn(f"Operation failed: {exc}")
        except KeyboardInterrupt:
            _warn("Interrupted. Check history for any saved decision.")
            return 130
        return 1
    service = SCENARIOS[args.scenario or "default"]
    data = service.expected_input
    try:
        result = run_analysis(data, service, service.review_evidence)
    except ValidationError as exc:
        error = exc.errors(include_input=False)[0]
        location = ".".join(map(str, error["loc"])) or "analysis"
        print(f"Mock validation failed at {location}: {error['msg']}", file=sys.stderr)
        return 1
    except (AnalysisError, ValueError) as exc:
        print(f"Mock analysis failed: {exc}", file=sys.stderr)
        return 1

    display_analysis(data, result)
    return 0
