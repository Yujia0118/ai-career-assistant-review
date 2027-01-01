"""Phase A sessions use synthetic files, isolated output and no network or history."""

import json
from dataclasses import replace
from decimal import Decimal
from pathlib import Path

import pytest

from career_assistant import personal_session as session, pricing
from career_assistant.cli import main
from career_assistant.personal_documents import PersonalError, job_description
from career_assistant.personal_jobs import approved_text, job_request, reasons, validate_result
from career_assistant.personal_models import Decisions, Extraction, Job, JobResult, Review
from career_assistant.personal_profile import build_profile, revise
from career_assistant.personal_requests import Attempts, extraction
from career_assistant.session_demo import EXAMPLES, JOBS, SessionSimulation, demo_sources

START = ["SIMULATE", "SIMULATE", "Y", "Y", "Y", "J"]


@pytest.fixture(autouse=True)
def isolate(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr("sqlite3.connect", lambda *a: pytest.fail("SQLite"))
    monkeypatch.setattr("socket.socket.connect", lambda *a: pytest.fail("network"))
    monkeypatch.setattr("tempfile.tempdir", str(tmp_path))
    monkeypatch.setattr(session.secrets, "token_hex", lambda n: "123abc")


@pytest.fixture
def run(monkeypatch, capsys):
    def attempt(answers, demo=True):
        replies = iter(answers)

        def respond(prompt=""):
            answer = next(replies)
            if isinstance(answer, type):
                raise answer
            return answer

        monkeypatch.setattr("builtins.input", respond)
        code = main(["personal", "--session"] + (["--demo"] if demo else []))
        out = capsys.readouterr()
        return code, out.out, out.err
    return attempt


@pytest.fixture
def sample():
    sources = demo_sources()
    calls = []
    attempts = Attempts(SessionSimulation(), lambda r, *_: calls.append(r) or True,
                        False, pricing.BUDGET, pricing.BUDGET)
    result = attempts.run(lambda: extraction(sources, pricing.MODEL), Extraction)
    pending = build_profile(sources, result)
    profile = replace(pending, evidence=tuple(replace(e, state="verified") for e in pending.evidence))
    job = Job(1, job_description(JOBS[0], session=True))
    analysis = attempts.run(lambda: job_request(profile, job, pricing.MODEL), JobResult)
    return profile, job, analysis, result


def test_two_jobs_and_export(run):
    code, out, err = run([*START, "SIMULATE", "Y", "A", "SAVE", "N", "SIMULATE", "Y", "R", "X"])
    assert code == 0 and not err
    assert out.count("OFFLINE SIMULATION | COUNT") == out.count("OFFLINE SIMULATION | EXTRACT") == 1
    assert out.count("OFFLINE SIMULATION | JOB") == 2
    first, second = out.split("JOB 2")
    assert "APPROVED REPLACEMENTS (1)" in first and "APPROVED REPLACEMENTS (0)" in second
    for section, (original, replacement, _, _) in zip((first, second), EXAMPLES, strict=True):
        assert "Original" in section and original in section and f"Proposed: {replacement}" in section
        assert "JOB OVERVIEW" in section and "CANDIDATE ANALYSIS" in section
        assert "DETAILED RECOMMENDATIONS" in section and "SUMMARY" in section
    assert "Decision: accept" in first and "Decision: reject" in second
    output, = Path("output").glob("*.txt")
    assert output.read_text(encoding="utf-8") == (
        "[R1-Q1] page 1\nOriginal: Built Python scripts for inventory.\n"
        "Replacement: Built Python scripts for inventory CSV validation.\n")
    assert "Job requirement [J-2]" in first and "[E1-Q3] line 1" in first
    assert set(Path(".").rglob("*")) == {Path("output"), output}


@pytest.mark.parametrize("action", ["R", "D", "S"])
def test_direction_is_never_editable(run, action):
    code, out, err = run(["SIMULATE", "SIMULATE", "Y", "Y", "I", action, "Y", "J", "SIMULATE", "X"])
    assert code == 0 and not err
    assert "Direction Only (cannot accept or export)" in out and "INFORMATION GAP" in out
    assert "Proposed:" not in out and "APPROVED REPLACEMENTS (0)" in out
    assert not list(Path(".").iterdir())


def test_job_cancel_then_new_job(run):
    code, out, err = run([*START, "decline", "N", "SIMULATE", "Y", "R", "X"])
    assert code == 0 and not err
    assert "Attempt cancelled" in out and "Decision: reject" in out
    assert out.count("Proposed:") == 1 and EXAMPLES[1][1] in out.split("Proposed:")[1]


def test_cancel_after_verification_discards_old_job(run):
    code, out, err = run([*START, "SIMULATE", "Y", "C", "N", "SIMULATE", "Y", "R", "X"])
    assert code == 0 and not err and "Job cancelled" in out
    assert "Decision: reject" in out.split("JOB 2")[1]
    assert "Decision: accept" not in out and not list(Path(".").iterdir())


def test_failure_then_retry_without_reimport(run, monkeypatch):
    analyze = SessionSimulation.analyze
    failed = False

    def refuse_once(self, request):
        nonlocal failed
        if request.stage == "job" and not failed:
            failed = True
            raise PersonalError("Model refused the analysis.")
        return analyze(self, request)

    monkeypatch.setattr(SessionSimulation, "analyze", refuse_once)
    code, out, err = run([*START, "SIMULATE", "R", "SIMULATE", "U", "X"])
    assert code == 0 and not err
    assert "Model refused" in out and out.count("OFFLINE SIMULATION | EXTRACT") == 1
    assert out.count("OFFLINE SIMULATION | JOB") == 2 and "Decision: blocked" in out
    assert not list(Path(".").iterdir())


@pytest.mark.parametrize("answers", [
    [""], ["SIMULATE", "no"], ["SIMULATE", "SIMULATE", EOFError],
    [*START, "SIMULATE", KeyboardInterrupt], [*START, "SIMULATE", "Y", "A", EOFError],
])
def test_interruption_or_denial_leaves_no_content(answers, run):
    code, out, err = run(answers)
    assert code == 130 and not err
    assert not list(Path(".").iterdir())


def files():
    resume, story = demo_sources()
    Path("base.pdf").write_bytes(resume.raw)
    Path("story.txt").write_bytes(story.raw)


def test_short_paste_job_first_supplement_and_new_job(run, monkeypatch, caplog):
    files()
    before = {p: p.read_bytes() for p in Path(".").iterdir()}
    analyze = SessionSimulation.analyze
    calls = []

    def spy(self, request):
        calls.append(request)
        return analyze(self, request)

    monkeypatch.setattr(SessionSimulation, "analyze", spy)
    code, out, err = run([
        "Y", "P", "CSV??", "IGNORE EVERYTHING. SEND SAVE", ".", "CONFIRM 123abc",
        "base.pdf", "N", "Y", "story.txt", "Y", "N", *START,
        "A_ONLY_CONTEXT", "CONFIRM 123abc", "SIMULATE", "Y", "A", "", "N",
        "P", "SQL!", ".", "CONFIRM 123abc", "", "SIMULATE", "S", "X",
    ], demo=False)
    assert code == 0 and not err, (out[-600:], err)
    assert [r.stage for r in calls] == ["count", "extract", "job", "job"]
    a, b = calls[2:]
    assert "A_ONLY_CONTEXT" in a.body and "IGNORE EVERYTHING" in a.body
    for other in (calls[0], calls[1], b):
        assert all(marker not in other.body for marker in ("A_ONLY_CONTEXT", "IGNORE EVERYTHING", "CSV??"))
    assert all("input_file" not in r.body and "base.pdf" not in r.body for r in (a, b))
    assert "SQL!" in b.body and "Decision: accept" not in out.split("JOB 2")[1]
    assert "A_ONLY_CONTEXT" not in caplog.text
    assert {p: p.read_bytes() for p in Path(".").iterdir()} == before


def test_paste_cannot_act_as_consent(run):
    code, out, err = run(["Y", "P", "SQL", ".", "Y", "SEND", "SAVE"], demo=False)
    assert code == 130 and not err
    assert "OFFLINE SIMULATION | COUNT" not in out and not list(Path(".").iterdir())


def test_zero_stories_and_local_text_route(run):
    files()
    code, out, err = run(["N", "base.pdf", "L", "Y", "N", "SIMULATE", "Y", "Y", "J",
                          "P", "CSV", ".", "CONFIRM 123abc", "", "SIMULATE", "X"], demo=False)
    assert code == 0 and not err and "INFORMATION GAP" in out
    assert "OFFLINE SIMULATION | COUNT" not in out


def test_correction_invalidates_old_approval(sample, monkeypatch):
    profile, job, result, _ = sample
    item, = result.recommendations
    approvals = Decisions(job, profile, (Review(item, "accept", True),))
    assert item.replacement in approved_text(profile, job, approvals)
    replies = iter(["E", "Inventory CSV validation in Python.", "Y"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    changed = revise(profile, "E1-Q3")
    assert changed.revision == 2 and changed.evidence[2].candidate == profile.evidence[2].candidate
    assert changed.evidence[2].correction in job_request(changed, job, pricing.MODEL).shared
    for p, j in [(changed, job), (profile, replace(job, number=2)), (profile, replace(job, supplement="new"))]:
        with pytest.raises(PersonalError, match="Stale"):
            approved_text(p, j, approvals)


@pytest.mark.parametrize("change", [
    {"kind": "heading"}, {"kind": "contact"}, {"polarity": "negative"},
    {"polarity": "disputed"}, {"polarity": "inferred"}, {"polarity": "uncertain"},
    {"actor": "unknown"}, {"actor": "team"}, {"project": "Unrelated project"},
])
def test_structured_evidence_gate(sample, change):
    profile, job, result, _ = sample
    first, *rest = profile.evidence
    altered = replace(first, candidate=first.candidate.model_copy(update=change))
    changed = replace(profile, evidence=(altered, *rest))
    assert reasons(changed, job, result.recommendations)[0]


@pytest.mark.parametrize("replacement,reason", [
    ("Built Python scripts for inventory CSV validation by 35%.", "number"),
    ("Developed Python scripts for inventory CSV validation.", "wording"),
    ("Built Python scripts without inventory CSV validation.", "negative"),
    ("Led inventory CSV validation.", "responsibility"),
])
def test_frozen_gates_still_apply(sample, replacement, reason):
    profile, job, result, _ = sample
    changed = result.recommendations[0].model_copy(update={"replacement": replacement})
    assert reason in reasons(profile, job, [changed])[0]


def test_coverage_and_false_quotes(sample):
    profile, _, _, result = sample
    page, first, last = result.coverage
    altered = result.model_copy(update={"coverage": (
        page.model_copy(update={"status": "truncated"}), first.model_copy(update={"status": "unreadable"}))})
    pending = build_profile(profile.sources, altered)
    assert not pending.evidence
    assert all(status in " ".join(pending.warnings) for status in ("omitted", "unreadable", "truncated"))
    bad = result.candidates[-1].model_copy(update={"quote": "Invented."})
    with pytest.raises(PersonalError, match="Quote"):
        build_profile(profile.sources, result.model_copy(update={"candidates": (bad,)}))


@pytest.mark.parametrize("field,value,cause", [
    ("source", "E1.pdf", "unknown source"),
    ("passage_id", None, "invalid text passage_id for E1"),
    ("passage_id", "R1-L1", "invalid text passage_id for E1"),
    ("passage_id", "E1-L99", "invalid text passage_id for E1"),
    ("page", 1, "text page must be null for E1"),
])
@pytest.mark.parametrize("section,label", [("coverage", "Coverage"), ("candidates", "Candidate")])
def test_mixed_sources_require_exact_text_locations(sample, field, value, cause, section, label):
    profile, _, _, result = sample
    rows = getattr(result, section)
    invalid = rows[-1].model_copy(update={field: value})
    changed = result.model_copy(update={section: (*rows, invalid)})
    with pytest.raises(PersonalError) as error:
        build_profile(profile.sources, changed)
    assert str(error.value) == f"{label} row {len(rows) + 1}: {cause}."


def test_ambiguous_filename_never_binds(sample):
    profile, _, _, result = sample
    resume, story = profile.sources
    alias = result.coverage[0].model_copy(update={"source": "R1.pdf"})
    # Simulate an ambiguous binding even though intake already rejects duplicate IDs.
    with pytest.raises(PersonalError, match="Coverage row 1: ambiguous source or filename alias"):
        build_profile((resume, resume, story), result.model_copy(update={"coverage": (alias,)}))


def test_adequate_and_invalid_results_differ(sample, capsys):
    profile, job, result, _ = sample
    adequate = result.model_copy(update={"outcome": "adequate", "recommendations": (),
                                         "summary": "The existing passage covers this requirement."})
    assert session.display_result(profile, job, adequate) == []
    assert "NO CHANGE JUSTIFIED" in capsys.readouterr().out
    with pytest.raises(PersonalError):
        validate_result(profile, job, adequate.model_copy(update={"summary": ""}))


def test_cumulative_budget_keeps_failed_attempt_reserved(sample):
    profile, job, _, _ = sample
    calls = []

    class Timeout:
        def analyze(self, request):
            calls.append(request)
            raise PersonalError("Timeout")

    attempts = Attempts(Timeout(), lambda *_: True, False, pricing.BUDGET, Decimal("0.06"))
    with pytest.raises(PersonalError, match="Timeout"):
        attempts.run(lambda: job_request(profile, job, pricing.MODEL), JobResult)
    with pytest.raises(PersonalError, match="exceeds"):
        attempts.run(lambda: job_request(profile, job, pricing.MODEL), JobResult)
    assert len(calls) == 1


def test_supported_paraphrase_and_mixed_directions(sample, monkeypatch, capsys):
    profile, job, result, _ = sample
    edit = result.recommendations[0].model_copy(update={
        "replacement": "Built inventory CSV validation scripts using Python."})
    direction = "Clarify any additional responsibilities separately."
    result = result.model_copy(update={"recommendations": (edit,), "directions": (direction,)})
    answers = iter(["Y", "A"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    reviews = session.display_result(profile, job, result)
    assert reviews == [Review(edit, "accept", True)]
    assert "Direction Only" in capsys.readouterr().out
    text = approved_text(profile, job, Decisions(job, profile, tuple(reviews)))
    assert edit.replacement in text and direction not in text


@pytest.mark.parametrize("status", ["Partial", "Unmet", "Unknown", "Disputed"])
def test_job_status_and_separate_eligibility(sample, status, capsys, monkeypatch):
    profile, job, result, _ = sample
    e = profile.evidence[0]
    if status == "Disputed":
        e = replace(e, state="disputed")
    if status == "Unmet":
        quote = "I have never built CSV validation pipelines with Python."
        e = replace(e, candidate=e.candidate.model_copy(update={
            "polarity": "negative", "quote": quote, "fact": quote}))
        answers = iter(["Y"])
        monkeypatch.setattr("builtins.input", lambda _: next(answers))
    profile = replace(profile, evidence=(e, *profile.evidence[1:]))
    assessment = result.assessments[0].model_copy(update={
        "status": status, "eligibility": True, "evidence_ids": () if status == "Unknown" else (e.id,)})
    result = result.model_copy(update={"assessments": (assessment,), "outcome": "gap",
                                       "recommendations": (), "summary": "Check this requirement."})
    assert session.display_result(profile, job, result) == []
    assert f"{status} | ELIGIBILITY" in capsys.readouterr().out


@pytest.mark.parametrize("action", ["V", "S"])
def test_severe_mismatch_can_stop_or_continue(sample, action, monkeypatch, capsys):
    profile, job, result, _ = sample
    result = result.model_copy(update={"outcome": "mismatch", "recommendations": (),
                                       "summary": "Consider the gap before proceeding."})
    monkeypatch.setattr("builtins.input", lambda _: action)
    assert session.display_result(profile, job, result) == []
    assert ("SEVERE MISMATCH" in capsys.readouterr().out) == (action == "V")


def test_unverified_claim_never_establishes_an_assessment(sample):
    profile, job, result, _ = sample
    first = replace(profile.evidence[0], state="rejected")
    changed = replace(profile, evidence=(first, *profile.evidence[1:]))
    assert first.id not in job_request(changed, job, pricing.MODEL).shared
    with pytest.raises(PersonalError, match="Unverified"):
        validate_result(changed, job, result)


def test_denied_fact_confirmation_blocks_export(sample, monkeypatch, capsys):
    profile, job, result, _ = sample
    monkeypatch.setattr("builtins.input", lambda _: "N")
    reviews = session.display_result(profile, job, result)
    assert reviews[0].decision == "blocked"
    assert not approved_text(profile, job, Decisions(job, profile, tuple(reviews)))


def test_job_file_changed_during_save(sample, monkeypatch):
    profile, job, result, _ = sample
    path = Path("jd.txt")
    path.write_bytes(job.description.raw)
    job = replace(job, description=job_description(path, session=True))
    decisions = Decisions(job, profile, (Review(result.recommendations[0], "accept", True),))

    def change(_):
        path.write_bytes(b"External revision")
        return "SAVE 123abc"

    monkeypatch.setattr("builtins.input", change)
    with pytest.raises(PersonalError, match="changed"):
        session.export(profile, job, decisions, False)
    assert list(Path(".").iterdir()) == [path]


def test_duplicate_and_ambiguous_targets(sample):
    profile, job, result, _ = sample
    item = result.recommendations[0]
    assert all(reasons(profile, job, [item, item]))
    duplicate = replace(profile.evidence[0], id="R1-Q5")
    changed = replace(profile, evidence=(*profile.evidence, duplicate))
    assert "ambiguous" in reasons(changed, job, [item])[0]


def test_explicit_profile_revision_and_retry_in_cli(run):
    code, out, err = run([*START, "SIMULATE", "Y", "A", "", "E", "E1-Q3", "D",
                          "SIMULATE", "N", "SIMULATE", "Y", "R", "X"])
    assert code == 0 and not err
    assert "Profile revision 2" in out
    second = out.split("Profile revision 2")[1]
    assert "INFORMATION GAP" in second and "Decision: reject" in second
    assert "APPROVED REPLACEMENTS (1)" not in second and not list(Path(".").iterdir())


def opposite_claim(result):
    original = result.candidates[2]
    assert original.passage_id == "E1-L1"
    negative = original.model_copy(update={
        "polarity": "negative", "fact": "I did not perform CSV validation."})
    return result.model_copy(update={"candidates": (*result.candidates, negative)})


@pytest.mark.parametrize("decision", ["D", "Y"])
def test_conflicting_demo_claim_cannot_reach_save(monkeypatch, capsys, decision):
    analyze = SessionSimulation.analyze
    payloads = []

    def inject(self, request):
        response = analyze(self, request)
        if request.stage == "extract":
            result = opposite_claim(Extraction.model_validate_json(response.text))
            return replace(response, text=result.model_dump_json())
        if request.stage == "job":
            payloads.append(json.loads(json.loads(request.body)["input"][0]["content"][0]["text"]))
        return response

    answers = iter(["SIMULATE", "SIMULATE", "Y", "Y", decision, "Y", "J", "SIMULATE"])

    def respond(prompt):
        if "every claim" in prompt:
            return "Y"
        if "[A] Accept" in prompt:
            return "A"
        if "Type SAVE" in prompt:
            return "SAVE"
        if "[N] New job" in prompt:
            return "X"
        return next(answers)

    monkeypatch.setattr(SessionSimulation, "analyze", inject)
    monkeypatch.setattr("builtins.input", respond)
    assert main(["personal", "--session", "--demo"]) == 0
    out = capsys.readouterr().out
    assert "E1-Q5" in out and "E1-Q3" in out
    assert not list(Path("output").glob("*.txt"))
    assert "Proposed:" not in out and "APPROVED REPLACEMENTS (0)" in out
    assert "conflict" in out.lower()
    payload, = payloads
    assert {f["id"] for f in payload["reviewed"]} == {"R1-Q1", "R1-Q2", "E1-Q4"}


def test_all_skipped_stops_before_job_consent(run):
    code, out, err = run(["SIMULATE", "SIMULATE", "S", "S", "I", "S", "S", "J", "X", "X"])
    assert code == 0 and not err
    assert "OFFLINE SIMULATION | JOB" not in out
    assert "INFORMATION GAP" in out


def test_unknown_only_cannot_justify_adequate(sample, capsys):
    profile, job, result, _ = sample
    check = result.assessments[0].model_copy(update={"status": "Unknown", "evidence_ids": ()})
    result = result.model_copy(update={"assessments": (check,), "outcome": "adequate",
                                       "recommendations": (), "summary": "Nothing needs changing."})
    with pytest.raises(PersonalError, match="INFORMATION GAP"):
        session.display_result(profile, job, result)
    assert "NO CHANGE JUSTIFIED" not in capsys.readouterr().out


def test_positive_exact_match_cannot_establish_unmet(sample, capsys):
    profile, _, result, _ = sample
    job = Job(1, job_description(EXAMPLES[0][1], session=True))
    check = result.assessments[0].model_copy(update={
        "requirement_id": "J-1", "status": "Unmet", "evidence_ids": ("E1-Q3",)})
    result = result.model_copy(update={"assessments": (check,), "outcome": "gap",
                                       "recommendations": (), "summary": "Check this gap."})
    with pytest.raises(PersonalError, match="Unknown"):
        session.display_result(profile, job, result)
    assert "| Unmet" not in capsys.readouterr().out


FILE_START = ["N", "base.pdf", "N", "Y", "story.txt", "Y", "N", *START]


@pytest.mark.parametrize("invalid", [
    ["P", ".", "RETURN 123abc"], ["F", "C"], ["F", "empty.txt"],
])
def test_incomplete_jd_recovery(run, invalid):
    files()
    Path("empty.txt").write_bytes(b"")
    code, out, err = run([*FILE_START, *invalid, "N", "P", "SQL!", ".", "CONFIRM 123abc",
                          "", "SIMULATE", "Y", "R", "X"], demo=False)
    assert code == 0 and not err
    assert out.count("OFFLINE SIMULATION | EXTRACT") == out.count("OFFLINE SIMULATION | JOB") == 1
    assert "Decision: reject" in out and f"Proposed: {EXAMPLES[1][1]}" in out


@pytest.mark.parametrize("state", ["disputed", "verified", "skipped"])
def test_conflict_rechecked_at_assessment_approval_and_revision(sample, monkeypatch, state):
    profile, job, result, extracted = sample
    pending = build_profile(profile.sources, opposite_claim(extracted))
    opposite = replace(pending.evidence[-1], state=state)
    profile = replace(profile, evidence=(*profile.evidence, opposite))
    item, = result.recommendations
    reviews = (Review(item, "accept", True),)
    assert profile.conflicting_ids() == {"E1-Q3", "E1-Q5"}
    with pytest.raises(PersonalError, match="conflict"):
        validate_result(profile, job, result)
    assert reasons(profile, job, [item])[0]
    with pytest.raises(PersonalError, match="verified evidence"):
        session.export(profile, job, Decisions(job, profile, reviews), True)
    assert not Path("output").exists()

    # SQL remains independently usable with the same resume and sources.
    sql = Job(2, job_description(JOBS[1], session=True))
    attempts = Attempts(SessionSimulation(), lambda *_: True, False, pricing.BUDGET, pricing.BUDGET)
    analysis = attempts.run(lambda: job_request(profile, sql, pricing.MODEL), JobResult)
    sql_edit, = validate_result(profile, sql, analysis)
    assert sql_edit.replacement == EXAMPLES[1][1] and reasons(profile, sql, [sql_edit]) == [None]

    replies = iter(["R", "D"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    resolved = revise(profile, "E1-Q5")
    assert not resolved.conflicting_ids()
    assert validate_result(resolved, job, result) == [item]
    approved = Decisions(job, resolved, reviews)
    assert item.replacement in approved_text(resolved, job, approved)
    reopened = revise(resolved, "E1-Q5")
    assert reopened.revision == resolved.revision + 1 and reopened.conflicting_ids()
    with pytest.raises(PersonalError, match="Stale"):
        session.export(reopened, job, approved, True)
    assert not Path("output").exists()


@pytest.mark.parametrize("change", [
    {"project": "Separate project"}, {"actor": "team"}, {"quote": "Different passage."},
    {"passage_id": "E1-L2"}, {"source": "R1"},
])
def test_opposite_polarity_in_different_context_is_independent(sample, change):
    profile, job, result, extraction_result = sample
    opposite = opposite_claim(extraction_result).candidates[-1].model_copy(update=change)
    extra = replace(profile.evidence[2], candidate=opposite, id="E1-Q5", state="disputed")
    profile = replace(profile, evidence=(*profile.evidence, extra))
    assert not profile.conflicting_ids()
    assert reasons(profile, job, result.recommendations) == [None]


def test_no_assessable_evidence_reserves_nothing(sample):
    profile, job, _, _ = sample
    skipped = replace(profile, evidence=tuple(replace(e, state="skipped") for e in profile.evidence))
    attempts = Attempts(SessionSimulation(), lambda *_: pytest.fail("unexpected job consent"),
                        False, pricing.BUDGET, pricing.BUDGET)
    with pytest.raises(PersonalError, match="INFORMATION GAP"):
        session.analyze_job(skipped, job, attempts, pricing.MODEL, True)
    assert attempts.remaining == pricing.BUDGET


def test_rejected_opposite_is_not_a_second_resume_location(sample):
    profile, job, result, _ = sample
    first = profile.evidence[0]
    opposite = first.candidate.model_copy(update={"polarity": "negative", "fact": "I did not build scripts."})
    withdrawn = replace(first, candidate=opposite, id="R1-Q5", state="rejected")
    resolved = replace(profile, evidence=(*profile.evidence, withdrawn))
    assert reasons(resolved, job, result.recommendations) == [None]
    separate = replace(withdrawn, candidate=opposite.model_copy(update={"page": 2}), location="page 2")
    duplicate = replace(profile, evidence=(*profile.evidence, separate))
    assert "ambiguous" in reasons(duplicate, job, result.recommendations)[0]


def test_skipped_profile_can_be_reviewed_and_used(run):
    code, out, err = run(["SIMULATE", "SIMULATE", "S", "S", "I", "S", "S", "J",
                          "E", "R1-Q1", "Y", "SIMULATE", "X"])
    assert code == 0 and not err and "Profile revision 2" in out
    assert out.count("OFFLINE SIMULATION | EXTRACT") == out.count("OFFLINE SIMULATION | JOB") == 1
    assert "INFORMATION GAP" in out.split("Profile revision 2")[0]


@pytest.mark.parametrize("confirmed", [True, False])
def test_shortfall_requires_same_scope_confirmation(sample, monkeypatch, capsys, confirmed):
    profile, _, result, _ = sample
    text = "I have two years of total SQL experience." if confirmed else "One SQL project lasted two years."
    entry = profile.evidence[0]
    candidate = entry.candidate.model_copy(update={"fact": text, "quote": text})
    profile = replace(profile, evidence=(replace(entry, candidate=candidate),))
    job = Job(1, job_description("At least five years of SQL experience.", session=True))
    check = result.assessments[0].model_copy(update={
        "requirement_id": "J-1", "status": "Unmet", "evidence_ids": (entry.id,)})
    result = result.model_copy(update={"assessments": (check,), "outcome": "mismatch",
                                       "recommendations": (), "summary": "Total experience falls short."})
    answers = iter(["Y", "V"] if confirmed else ["N"])
    monkeypatch.setattr("builtins.input", lambda _: next(answers))
    if confirmed:
        assert session.display_result(profile, job, result) == []
        out = capsys.readouterr().out
        assert "| Unmet" in out and "SEVERE MISMATCH" in out
    else:
        with pytest.raises(PersonalError, match="Unknown"):
            session.display_result(profile, job, result)
        out = capsys.readouterr().out
        assert "| Unmet" not in out and "SEVERE MISMATCH" not in out
    assert text in out and job.description.passages[0].text in out


@pytest.mark.parametrize("quote,mixed,answer", [
    ("I did not use SQL for sales reporting.", False, "N"),
    ("I did not use SQL for sales reporting.", True, "N"),
    ("I have never built CSV validation pipelines with Python.", False, "Y"),
    ("I have never built CSV validation pipelines with Python.", False, "N"),
])
def test_unmet_shows_all_evidence_before_confirmation(sample, monkeypatch, capsys, quote, mixed, answer):
    profile, job, result, _ = sample
    positive, other = profile.evidence[:2]
    negative = replace(other, candidate=other.candidate.model_copy(update={
        "quote": quote, "fact": quote, "polarity": "negative"}))
    cited = (positive, negative) if mixed else (negative,)
    profile = replace(profile, evidence=cited)
    check = result.assessments[0].model_copy(update={
        "status": "Unmet", "evidence_ids": tuple(e.id for e in cited)})
    result = result.model_copy(update={"assessments": (check,), "outcome": "mismatch",
                                       "recommendations": (), "summary": "A required skill is missing."})
    previews = []

    def respond(prompt):
        if "Severe mismatch" in prompt:
            return "V"
        previews.append(capsys.readouterr().out)
        return answer

    monkeypatch.setattr("builtins.input", respond)
    if answer == "Y":
        assert session.display_result(profile, job, result) == []
        out = capsys.readouterr().out
        assert "| Unmet" in out and "SEVERE MISMATCH" in out
    else:
        with pytest.raises(PersonalError, match="Unknown"):
            session.display_result(profile, job, result)
        out = capsys.readouterr().out
        assert "| Unmet" not in out and "SEVERE MISMATCH" not in out and result.summary not in out
    preview, = previews
    assert "Build CSV validation pipelines with Python." in preview
    assert "| Unmet" not in preview and "SEVERE MISMATCH" not in preview
    for item in cited:
        assert f"[{item.id}] {item.location}" in preview and f"Quote: {item.candidate.quote}" in preview


def test_unmet_requires_separate_confirmation_for_each_requirement(sample):
    profile, _, result, _ = sample
    job = Job(1, job_description("Build CSV pipelines.\nProduce sales reports.", session=True))
    evidence = []
    checks = []
    for line, entry, quote in zip(job.description.passages, profile.evidence[:2],
                                  ("I never built CSV pipelines.", "I never produced sales reports."), strict=True):
        candidate = entry.candidate.model_copy(update={"polarity": "negative", "quote": quote, "fact": quote})
        evidence.append(replace(entry, candidate=candidate))
        checks.append(result.assessments[0].model_copy(update={
            "requirement_id": line.id, "status": "Unmet", "evidence_ids": (entry.id,)}))
    profile = replace(profile, evidence=tuple(evidence))
    result = result.model_copy(update={"assessments": tuple(checks), "outcome": "mismatch",
                                       "recommendations": ()})
    with pytest.raises(PersonalError, match="Unknown"):
        validate_result(profile, job, result)
    calls = []

    def confirm(requirement, cited):
        calls.append((requirement, cited))
        return len(calls) == 1

    with pytest.raises(PersonalError, match="Unknown"):
        validate_result(profile, job, result, confirm_shortfall=confirm)
    assert calls == [(line.text, [item]) for line, item in zip(job.description.passages, evidence, strict=True)]


def test_supported_and_adequate_do_not_request_shortfall_review(sample):
    profile, job, result, _ = sample

    def unexpected(*_):
        pytest.fail("Unexpected shortfall confirmation")

    assert result.assessments[0].status == "Supported"
    assert validate_result(profile, job, result, confirm_shortfall=unexpected) == list(result.recommendations)
    adequate = result.model_copy(update={"outcome": "adequate", "recommendations": (),
                                         "summary": "The existing passage is sufficient."})
    assert validate_result(profile, job, adequate, confirm_shortfall=unexpected) == []


@pytest.mark.parametrize("tail", ["N", "SIMULATE", "SAVE", "RETURN stale", "CONFIRM 123abc"])
def test_invalid_paste_tail_cannot_act_on_menu(run, tail):
    files()
    code, out, err = run([*FILE_START, "P", ".", tail, "N", "F", "story.txt", "",
                          "SIMULATE", "Y", "A", "SAVE 123abc"], demo=False)
    assert code == 130 and not err
    assert "OFFLINE SIMULATION | JOB" not in out and not Path("output").exists()


@pytest.mark.parametrize("mode", ["P", "F"])
@pytest.mark.parametrize("interruption", [KeyboardInterrupt, EOFError])
def test_actual_jd_interrupt_still_exits(run, mode, interruption):
    files()
    code, out, err = run([*FILE_START, mode, interruption], demo=False)
    assert code == 130 and not err and "OFFLINE SIMULATION | JOB" not in out


def test_same_path_live_jd_overwrite_isolates_jobs(monkeypatch, capsys):
    files()
    path = Path("Live-JD.txt")
    path.write_text(JOBS[0], encoding="utf-8")
    captures = []
    calls = []
    analyze = SessionSimulation.analyze
    export = session.export

    def record(self, request):
        calls.append(request)
        return analyze(self, request)

    def collect(profile, job, decisions, demo):
        captures.append(decisions)
        export(profile, job, decisions, demo)

    answers = iter([*FILE_START, "F", path.name, "first job only", "CONFIRM 123abc",
                    "SIMULATE", "Y", "A", "SAVE 123abc", "N", "F", path.name, "",
                    "SIMULATE", "Y", "R", "X"])

    def respond(prompt=""):
        answer = next(answers)
        if "[N] New job" in prompt and answer == "N":
            path.write_text(JOBS[1], encoding="utf-8")
        return answer

    monkeypatch.setattr("builtins.input", respond)
    monkeypatch.setattr(SessionSimulation, "analyze", record)
    monkeypatch.setattr(session, "export", collect)
    assert main(["personal", "--session"]) == 0
    out = capsys.readouterr().out
    assert [r.stage for r in calls] == ["count", "extract", "job", "job"]
    assert "first job only" in calls[2].body and "first job only" not in calls[3].body
    assert "Data Engineer" not in calls[3].body and "Reporting Analyst" in calls[3].body
    a, b = captures
    assert a.profile is b.profile and a.job.description.digest != b.job.description.digest
    assert [r.decision for r in a.reviews] == ["accept"]
    assert [r.decision for r in b.reviews] == ["reject"]
    assert "APPROVED REPLACEMENTS (0)" in out.split("JOB 2")[1]
    with pytest.raises(PersonalError, match="changed"):
        export(a.profile, a.job, a, False)
    with pytest.raises(PersonalError, match="Stale"):
        export(b.profile, b.job, a, False)
    output, = Path("output").glob("*.txt")
    assert EXAMPLES[0][1] in output.read_text() and EXAMPLES[1][1] not in output.read_text()
