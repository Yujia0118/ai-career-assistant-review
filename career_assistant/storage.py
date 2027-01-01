"""Local SQLite history. Keep review authorization separate from publication."""

import sqlite3
from datetime import UTC, datetime
from hashlib import sha256
from pathlib import Path

from . import reports
from .ai_service import AnalysisError
from .mock_ai_service import match_scenario
from .models import AnalysisResult, InputSnapshot, OutputStatus, Review
from .validation import ReviewOutcome

SCHEMA = """
CREATE TABLE IF NOT EXISTS analysis_runs (
    id INTEGER PRIMARY KEY,
    created_at TEXT NOT NULL,
    scenario TEXT,
    outcome TEXT NOT NULL CHECK(outcome IN ('suggestion','no_suggestion','failed')),
    input_snapshot_json TEXT NOT NULL,
    result_json TEXT,
    resume_sha256 TEXT NOT NULL,
    jd_sha256 TEXT NOT NULL,
    facts_sha256 TEXT NOT NULL,
    resume_sha256_after TEXT,
    integrity_status TEXT NOT NULL CHECK(integrity_status IN ('unchanged','changed','unverified')),
    error_message TEXT,
    CHECK ((outcome='failed' AND result_json IS NULL AND error_message IS NOT NULL)
        OR (outcome<>'failed' AND result_json IS NOT NULL AND error_message IS NULL
            AND (outcome='suggestion') = (json_type(result_json,'$.suggestion') IS 'object')))
);
CREATE TABLE IF NOT EXISTS reviews (
    run_id INTEGER PRIMARY KEY REFERENCES analysis_runs(id),
    reviewed_at TEXT NOT NULL,
    review_state TEXT NOT NULL CHECK(review_state IN ('completed','cancelled')),
    decision TEXT CHECK(decision IN ('keep','reject','accept')),
    facts_confirmed INTEGER NOT NULL CHECK(facts_confirmed IN (0,1)),
    output_status TEXT NOT NULL CHECK(output_status IN ('not_attempted','pending','generated','failed')),
    output_path TEXT,
    output_sha256 TEXT,
    output_error TEXT,
    updated_at TEXT NOT NULL,
    CHECK ((review_state='cancelled') = (decision IS NULL)),
    CHECK ((decision IS 'accept') = facts_confirmed),
    CHECK ((decision IS 'accept') = (output_status <> 'not_attempted')),
    CHECK ((output_status='not_attempted' AND output_path IS NULL AND output_sha256 IS NULL)
        OR (output_status<>'not_attempted' AND output_path IS NOT NULL
            AND output_sha256 IS NOT NULL AND length(output_sha256)=64)),
    CHECK ((output_status='failed') = (output_error IS NOT NULL))
);
CREATE TRIGGER IF NOT EXISTS review_requires_suggestion BEFORE INSERT ON reviews
WHEN (SELECT outcome FROM analysis_runs WHERE id=NEW.run_id) IS NOT 'suggestion'
BEGIN SELECT RAISE(ABORT, 'Review requires a suggestion'); END;
CREATE TRIGGER IF NOT EXISTS fixed_review BEFORE UPDATE OF
    run_id, review_state, decision, facts_confirmed ON reviews
BEGIN SELECT RAISE(ABORT, 'Review decisions cannot be changed'); END;
CREATE TRIGGER IF NOT EXISTS fixed_outcome BEFORE UPDATE OF outcome ON analysis_runs
BEGIN SELECT RAISE(ABORT, 'Analysis outcomes cannot be changed'); END;
"""

HISTORY = """
SELECT a.*, r.review_state, r.decision, r.facts_confirmed, r.output_status,
       r.output_path, r.output_sha256, r.output_error, r.reviewed_at, r.updated_at
FROM analysis_runs a LEFT JOIN reviews r ON a.id=r.run_id
"""


def connect() -> sqlite3.Connection:
    path = Path.cwd().resolve() / "data" / "history.sqlite3"
    if path.resolve() != path or path.is_symlink() or path.parent.is_junction():
        raise ValueError("Refusing a redirected database path.")
    path.parent.mkdir(exist_ok=True)
    db = sqlite3.connect(path)
    db.row_factory = sqlite3.Row
    try:
        db.execute("PRAGMA foreign_keys = ON")
        db.executescript(SCHEMA)
        return db
    except sqlite3.Error:
        db.close()
        raise


def now() -> str:
    return datetime.now(UTC).isoformat(timespec="seconds")


def save_run(
    db: sqlite3.Connection, snapshot: InputSnapshot, scenario: str | None,
    result: AnalysisResult | None, review: Review | None, error: str | None = None,
) -> int:
    """Persist the analysis and any decision in one short transaction."""
    if result is None:
        outcome = "failed"
    else:
        outcome = "suggestion" if result.suggestion else "no_suggestion"
    if (review is not None) != (outcome == "suggestion"):
        raise ValueError("Only a suggestion requires review.")
    stamp = now()
    with db:
        cursor = db.execute("""
            INSERT INTO analysis_runs
            (created_at, scenario, outcome, input_snapshot_json, result_json,
             resume_sha256, jd_sha256, facts_sha256, integrity_status, error_message)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?, 'unverified', ?)
        """, (
            stamp, scenario, outcome, snapshot.model_dump_json(),
            result.model_dump_json() if result else None,
            snapshot.resume_sha256, snapshot.jd_sha256, snapshot.facts_sha256, error,
        ))
        run_id = cursor.lastrowid
        if review is not None:
            review = Review.model_validate(review)
            name = digest = None
            status = OutputStatus.NOT_ATTEMPTED
            if review.decision == "accept":
                name = reports.report_name(run_id)
                digest = sha256(reports.render_report(run_id, snapshot, result)).hexdigest()
                status = OutputStatus.PENDING
            db.execute("""
                INSERT INTO reviews
                (run_id, reviewed_at, review_state, decision, facts_confirmed,
                 output_status, output_path, output_sha256, updated_at)
                VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)
            """, (
                run_id, stamp, "completed" if review.decision else "cancelled",
                review.decision, review.facts_confirmed, status, name, digest, stamp,
            ))
    return run_id


def history(db: sqlite3.Connection, run_id: int | None = None) -> list[sqlite3.Row]:
    if run_id is not None:
        return db.execute(HISTORY + " WHERE a.id=?", (run_id,)).fetchall()
    return db.execute(HISTORY + " ORDER BY a.id DESC LIMIT 20").fetchall()


def change_pending_name(db: sqlite3.Connection, run_id: int) -> str:
    name = reports.report_name(run_id)
    with db:
        cursor = db.execute("""
            UPDATE reviews SET output_path=?, updated_at=?
            WHERE run_id=? AND output_status='pending'
        """, (name, now(), run_id))
        if cursor.rowcount != 1:
            raise sqlite3.IntegrityError("Expected a pending report.")
    return name


def _finish_output(db: sqlite3.Connection, run_id: int, error: str | None) -> None:
    status = OutputStatus.FAILED if error is not None else OutputStatus.GENERATED
    cursor = db.execute("""
        UPDATE reviews SET output_status=?, output_error=?, updated_at=?
        WHERE run_id=? AND output_status='pending'
    """, (status, error, now(), run_id))
    if cursor.rowcount != 1:
        raise sqlite3.IntegrityError("Expected a pending report.")


def finish_run(
    db: sqlite3.Connection, run_id: int, after: str | None, integrity: str,
    accepted: bool, output_error: str | None,
) -> None:
    with db:
        db.execute("""
            UPDATE analysis_runs SET resume_sha256_after=?, integrity_status=? WHERE id=?
        """, (after, integrity, run_id))
        if accepted:
            _finish_output(db, run_id, output_error)


def recover_pending(db: sqlite3.Connection) -> None:
    """Single-user restart check. Never create or replay a report from history."""
    rows = db.execute(HISTORY + " WHERE r.output_status='pending'").fetchall()
    for row in rows:
        error = None
        try:
            snapshot = InputSnapshot.model_validate_json(row["input_snapshot_json"])
            result = AnalysisResult.model_validate_json(row["result_json"])
            scenario, service = match_scenario(snapshot)
            if (scenario != row["scenario"] or row["decision"] != "accept"
                    or row["facts_confirmed"] != 1 or row["outcome"] != "suggestion"
                    or snapshot.resume_sha256 != row["resume_sha256"]
                    or snapshot.jd_sha256 != row["jd_sha256"]
                    or snapshot.facts_sha256 != row["facts_sha256"]
                    or service.review_evidence(snapshot.data, result) != ReviewOutcome.SUPPORTED):
                raise ValueError("Unexpected pending run.")
            expected = reports.render_report(row["id"], snapshot, result)
            reports.verify_report(row["id"], row["output_path"], expected, row["output_sha256"])
        except (ValueError, AnalysisError, FileNotFoundError, NotADirectoryError):
            error = "Missing or invalid report for this run. Run a new analysis."
        except OSError:
            # A temporary permission error does not establish the file's contents.
            continue
        with db:
            _finish_output(db, row["id"], error)
