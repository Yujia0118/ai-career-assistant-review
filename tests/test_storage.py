import sqlite3
from hashlib import sha256

import pytest

from career_assistant import reports, storage
from career_assistant.mock_ai_service import SCENARIOS
from career_assistant.models import Review

RESULT = SCENARIOS["default"].response
ACCEPT = Review(decision="accept", facts_confirmed=True)


def test_decision_insertion_failure_rolls_back_analysis(db, snapshot):
    db.execute("CREATE TRIGGER abort_review BEFORE INSERT ON reviews BEGIN SELECT RAISE(ABORT,'test'); END")
    with pytest.raises(sqlite3.IntegrityError):
        storage.save_run(db, snapshot, "default", RESULT, ACCEPT)
    assert not storage.history(db)


@pytest.mark.parametrize("state,decision,confirmed,status", [
    ("completed", "accept", 0, "pending"),
    ("completed", "keep", 0, "generated"),
    ("completed", "reject", 0, "pending"),
    ("completed", "accept", 1, "not_attempted"),
    ("cancelled", "reject", 0, "not_attempted"),
    ("cancelled", None, 1, "pending"),
    ("completed", None, 0, "not_attempted"),
    ("cancelled", None, 0, "generated"),
    ("completed", "keep", 1, "not_attempted"),
])
def test_sql_constraints_even_for_direct_insert(db, snapshot, state, decision, confirmed, status):
    db.execute("""
        INSERT INTO analysis_runs (id,created_at,scenario,outcome,input_snapshot_json,result_json,
        resume_sha256,jd_sha256,facts_sha256,integrity_status)
        VALUES (1,'now','default','suggestion',?,?,'a','b','c','unverified')
    """, (snapshot.model_dump_json(), RESULT.model_dump_json()))
    name = digest = None
    if status != "not_attempted":
        name, digest = reports.report_name(1), "a" * 64
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("""
            INSERT INTO reviews VALUES (1,'now',?,?,?,?,?,?,NULL,'now')
        """, (state, decision, confirmed, status, name, digest))


@pytest.mark.parametrize("result", [None, SCENARIOS["adequate"].response])
def test_no_review_for_failure_or_no_suggestion(db, snapshot, result):
    with pytest.raises(ValueError):
        storage.save_run(db, snapshot, "default", result, Review(decision="reject"))
    storage.save_run(db, snapshot, "default", result, None, "error" if result is None else None)
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("""
            INSERT INTO reviews VALUES (1,'now','completed','keep',0,'not_attempted',NULL,NULL,NULL,'now')
        """)


def test_decision_is_immutable(db, snapshot):
    storage.save_run(db, snapshot, "default", RESULT, Review(decision="keep"))
    with pytest.raises(sqlite3.IntegrityError):
        db.execute("UPDATE reviews SET decision='reject'")


@pytest.mark.parametrize("case", [
    "valid", "missing", "wrong_bytes", "wrong_digest", "wrong_run", "outside", "wrong_name", "wrong_scenario",
])
def test_recover_only_expected_report_for_this_run(db, snapshot, case):
    run_id = storage.save_run(db, snapshot, "default", RESULT, ACCEPT)
    row = storage.history(db, run_id)[0]
    name = row["output_path"]
    content = reports.render_report(run_id, snapshot, RESULT)
    if case == "wrong_run":
        content = reports.render_report(run_id + 1, snapshot, RESULT)
        db.execute("UPDATE reviews SET output_sha256=?", (sha256(content).hexdigest(),))
    if case == "wrong_digest":
        db.execute("UPDATE reviews SET output_sha256=?", ("a" * 64,))
    if case == "wrong_scenario":
        db.execute("UPDATE analysis_runs SET scenario='mismatch'")
    if case == "wrong_bytes":
        content = b"partial"
    path = reports.report_path(run_id, name)
    if case == "outside":
        path = path.parent.parent / name
        db.execute("UPDATE reviews SET output_path=?", ("../" + name,))
    if case == "wrong_name":
        path = path.with_name(reports.report_name(run_id + 1))
        db.execute("UPDATE reviews SET output_path=?", (path.name,))
    if case != "missing":
        path.parent.mkdir(exist_ok=True)
        path.write_bytes(content)
    db.commit()
    storage.recover_pending(db)
    recovered = storage.history(db, run_id)[0]
    assert recovered["output_status"] == ("generated" if case == "valid" else "failed")
    assert recovered["decision"] == "accept"
    if case != "missing":
        assert path.read_bytes() == content
    else:
        assert not path.exists()


def test_history_limit_and_lookup(db, snapshot):
    for _ in range(21):
        storage.save_run(db, snapshot, "default", RESULT, Review())
    assert [r["id"] for r in storage.history(db)] == list(range(21, 1, -1))
    assert storage.history(db, 1)[0]["review_state"] == "cancelled"
