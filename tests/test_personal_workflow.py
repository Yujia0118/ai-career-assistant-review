"""Offline session, adversarial proposals and evidence gates."""

from dataclasses import replace
from types import SimpleNamespace

import pytest
from pydantic import ValidationError

from career_assistant import personal_cli, personal_workflow as workflow, pricing
from career_assistant.personal_documents import PersonalError
from career_assistant.personal_models import Materials, PersonalResult, Response, Review
from career_assistant.personal_validation import blocks, ranked


@pytest.fixture
def materials(monkeypatch):
    monkeypatch.setattr(workflow, "date", SimpleNamespace(today=lambda: pricing.VERIFIED))
    return workflow.sample_materials()


@pytest.fixture
def edits(materials):
    request = workflow.prepare(materials, False, pricing.MODEL, pricing.BUDGET)
    simulated = workflow.SimulatedService().analyze(request)
    return ranked(PersonalResult.model_validate_json(simulated.text))


def test_real_and_simulated_request_use_same_body(materials):
    def prepare(live):
        return workflow.prepare(materials, live, pricing.MODEL, pricing.BUDGET)
    live = prepare(True)
    assert live.body == prepare(False).body
    assert '"store": false' in live.body
    with pytest.raises(PersonalError):
        workflow.SimulatedService().analyze(live)


def test_sources_are_distinct(materials):
    with pytest.raises(PersonalError):
        Materials(materials.resume, (), materials.job)
    with pytest.raises(PersonalError):
        replace(materials, experience=materials.experience * 2)


def test_priority_and_review_state(materials, edits):
    assert [e.priority for e in edits] == ["high", "medium"]
    assert blocks(materials, edits) == [None, None]
    assert all(blocks(materials, [edits[0], edits[0]]))
    with pytest.raises(PersonalError):
        Review(edits[0], "accept")
    with pytest.raises(ValidationError):
        PersonalResult.model_validate({"recommendations": [dict(edits[0], accepted=True)],
                                       "no_change_reason": None})


@pytest.mark.parametrize("change", [
    {"target_id": "E1-1"}, {"original": "Wrong."}, {"requirement_id": "R1-1"},
    {"evidence_ids": []}, {"evidence_ids": ["J-2"]}, {"evidence_ids": ["missing"]},
    {"evidence_ids": ["R1-1", "R1-1"]}, {"replacement": "Led Python scripts."},
    {"replacement": "Built 40% more Python scripts."}, {"replacement": "Built AWS scripts."},
    {"replacement": "Built Python scripts."}, {"replacement": "Built \x1bscripts."},
    {"rationale": "  "}, {"replacement": "Built Python\nscripts."},
])
def test_untrusted_recommendations_blocked(materials, edits, change):
    bad = edits[0].model_copy(update=change)
    assert blocks(materials, [bad, edits[1]])[0]
    assert blocks(materials, [bad, edits[1]])[1] is None


def test_ambiguous_duplicate_text(materials, edits):
    p = materials.resume.passages[0]
    resume = replace(materials.resume, passages=(p, replace(p, id="R1-copy")))
    assert blocks(replace(materials, resume=resume), edits)[0]


def test_team_role_cannot_be_dropped(materials, edits):
    target = replace(materials.resume.passages[0], text="Team built Python scripts.")
    changed = replace(materials, resume=replace(materials.resume, passages=(target,)))
    edit = edits[0].model_copy(update={"original": target.text})
    assert "responsibility" in blocks(changed, [edit])[0]


def evidence_case(materials, edit, original, support, replacement):
    def change(source, text):
        return replace(source, passages=(replace(source.passages[0], text=text),))

    session = replace(materials, resume=change(materials.resume, original),
                      experience=(change(materials.experience[0], support),))
    return session, edit.model_copy(update={"original": original, "replacement": replacement})


def test_profit_cannot_borrow_cancellation_rate(materials, edits, monkeypatch, capsys):
    session, edit = evidence_case(
        materials, edits[0], "Reported a 2% increase in profit.",
        "Reported a 5% increase in cancellations.", "Reported a 5% increase in profit.",
    )
    assert edit.evidence_ids == ("R1-1", "E1-1")
    assert blocks(session, [edit])[0]
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("Blocked claims cannot be approved"))
    with pytest.raises(PersonalError, match="failed validation"):
        personal_cli.review(session, [edit])
    assert edit.replacement not in capsys.readouterr().out


@pytest.mark.parametrize(("original", "support", "replacement"), [
    ("Profit rose 2% and costs fell 5%.", "Reported profit.",
     "Profit rose 5% and costs fell 2%."),
    ("Alpha saved $500.", "Beta saved $900.", "Alpha saved $900."),
    ("Alpha saved $500.", "Beta saved $500.", "Beta saved $500."),
    ("Reported profit.", "Reported cancellations of 5%.", "Reported profit of 5%."),
    ("Reported profit.", "Reported profit of 5% for Beta.", "Reported profit of 5%."),
    ("Reported profit of 2%.", "Reported profit of 5%.", "Reported profit of 5%."),
    ("Reported profit of 2%", "Reported profit of 5%.", "Reported profit of 2%."),
    ("Profit rose 5%.", "Costs rose.", "Costs rose 5%."),
    ("Processed 10 orders.", "Processed files.", "Processed 10 orders and 10 files."),
    ("Cut latency by 25%.", "Cut latency to 25%.", "Cut latency to 25%."),
    ("Reported revenue.", "Reported revenue of -$500.", "Reported revenue of $500."),
])
def test_ambiguous_numeric_claims_blocked(materials, edits, original, support, replacement):
    session, edit = evidence_case(materials, edits[0], original, support, replacement)
    assert blocks(session, [edit])[0]


@pytest.mark.parametrize(("original", "proposal"), [
    ("Cut latency.", "Cut latency by 25%."),
    ("Cut latency by 25%.", "Cut latency by 25% using SQL."),
])
@pytest.mark.parametrize("cite_other", [True, False])
def test_new_metric_requires_unambiguous_support(materials, edits, original, proposal, cite_other,
                                                monkeypatch):
    session, edit = evidence_case(materials, edits[0], original, proposal, proposal)
    other = materials.experience[1]
    other = replace(other, passages=(replace(other.passages[0], text="Cut latency by 20%."),))
    session = replace(session, experience=(*session.experience, other))
    if cite_other:
        edit = edit.model_copy(update={"evidence_ids": ("E2-1", "R1-1", "E1-1")})
    else:
        assert edit.evidence_ids == ("R1-1", "E1-1")
    assert blocks(session, [edit])[0]
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("Conflict reached review"))
    with pytest.raises(PersonalError, match="failed validation"):
        personal_cli.review(session, [edit])


@pytest.mark.parametrize(("where", "other", "blocked"), [
    ("resume", "Cut latency by 20%.", True),
    ("experience", "CUT  LATENCY BY 20%.", True),
    ("experience", "Cut latency by 25%.", False),
    ("experience", "cut latency by 25%.", False),
    ("experience", "Cut costs by 20%.", False),
    ("experience", "Cut latency by 20% for Beta.", False),
    ("job", "Cut latency by 20%.", False),
])
def test_competing_figures_scope(materials, edits, where, other, blocked):
    proposal = "Cut latency by 25%."
    session, edit = evidence_case(materials, edits[0], "Cut latency.", proposal, proposal)
    source = session.experience[0] if where == "experience" else getattr(session, where)
    extra = replace(source.passages[0], id="extra", text=other)
    source = replace(source, passages=(*source.passages, extra))
    session = replace(session, **{where: (source,) if where == "experience" else source})
    assert bool(blocks(session, [edit])[0]) == blocked


def test_uncited_evidence_cannot_supply_a_numeric_claim(materials, edits):
    proposal = "Cut latency by 25%."
    session, edit = evidence_case(materials, edits[0], "Cut latency.", proposal, proposal)
    edit = edit.model_copy(update={"evidence_ids": ("R1-1",)})
    assert blocks(session, [edit])[0]


def test_explicit_project_numbers_keep_metrics_separate(materials, edits):
    proposal = "Project 1 cut latency by 25% using SQL."
    session, edit = evidence_case(materials, edits[0], "Project 1 cut latency by 25%.",
                                  proposal, proposal)
    other = replace(session.resume.passages[0], id="R1-2", text="Project 2 cut latency by 20%.")
    session = replace(session, resume=replace(session.resume, passages=(*session.resume.passages, other)))
    assert blocks(session, [edit]) == [None]


@pytest.mark.parametrize(("original", "support", "replacement"), [
    ("Reported an increase in profit.", "Reported a 5% increase in profit.",
     "Reported a 5% increase in profit."),
    ("Cut latency.", "Cut latency by 25%.", "Cut latency by 25%."),
    ("Processed orders.", "Processed 1,200 orders.", "Processed 1,200 orders."),
    ("Processed 1,200 orders.", "Processed 1,200 orders using SQL.",
     "Processed 1,200 orders using SQL."),
    ("Reported a 2% increase in profit", "Reported a 5% increase in cancellations.",
     "Reported a 2% increase in profit."),
])
def test_supported_numeric_claims_reach_review(materials, edits, original, support, replacement):
    session, edit = evidence_case(materials, edits[0], original, support, replacement)
    assert blocks(session, [edit]) == [None]


@pytest.mark.parametrize(("original", "support", "replacement"), [
    ("Reported a 2% increase in profit.", "Reported a 5% decrease in cancellations.",
     "Reported a decrease in profit."),
    ("Reported a decrease in costs.", "Reported an increase in orders.",
     "Reported an increase in costs."),
    ("Profit rose 2%.", "Expenses fell 5%.", "Profit fell."),
    ("Latency decreased.", "Profit increased.", "Latency increased."),
])
def test_direction_reversal_never_reaches_approval(materials, edits, original, support, replacement,
                                                    monkeypatch):
    session, edit = evidence_case(materials, edits[0], original, support, replacement)
    reason, = blocks(session, [edit])
    assert reason and "direction" in reason
    monkeypatch.setattr("builtins.input", lambda _: pytest.fail("Reversal reached review"))
    with pytest.raises(PersonalError, match="failed validation"):
        personal_cli.review(session, [edit])


@pytest.mark.parametrize(("original", "replacement"), [
    ("Reported a 2% increase in profit.", "Reported an increase in profit."),
    ("Reported a 5% decrease in costs.", "Reported a decrease in costs."),
    ("Profit rose 2%.", "Profit rose."),
])
def test_direction_preserved_when_amount_removed(materials, edits, original, replacement):
    session, edit = evidence_case(materials, edits[0], original, "Orders fell.", replacement)
    assert blocks(session, [edit]) == [None]


@pytest.mark.parametrize(("original", "proposal"), [
    ("Stored objects in S3.", "Used Python to store objects in S3."),
    ("Managed EC2 instances.", "Managed production EC2 instances."),
    ("Tested IPv4.", "Tested IPv4 connectivity."),
    ("Built HTML5 pages.", "Built accessible HTML5 pages."),
])
def test_supported_technical_identifiers(materials, edits, original, proposal, monkeypatch):
    session, edit = evidence_case(materials, edits[0], original, proposal, proposal)
    assert blocks(session, [edit]) == [None]
    replies = iter(["Y", "A"])
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    decision, = personal_cli.review(session, [edit])
    assert decision.verified and decision.decision == "accept"


@pytest.mark.parametrize(("original", "support", "replacement"), [
    ("Stored objects in S3.", "Used EC2.", "Stored objects in EC2."),
    ("Stored objects in S3.", "Used Python.", "Stored objects in Python."),
    ("Tested IPv4.", "Tested IPv6.", "Tested IPv6."),
    ("Built HTML5 pages.", "Used HTML5.", "Built HTML6 pages."),
    ("Stored objects.", "Used Python.", "Stored objects in S3."),
    ("Used Python 3.11 with S3.", "Used Python 3.12 with S3.", "Used Python 3.12 with S3."),
    ("Tested HTML5.", "Tested HTML5.", "Tested HTML5.2."),
    ("Used EC2 in 2022.", "Used EC2 in 2023.", "Used EC2 in 2023."),
    ("Used 3 EC2 instances.", "Used 5 EC2 instances.", "Used 5 EC2 instances."),
    ("Cut S3 costs by 2%.", "Cut S3 costs by 5%.", "Cut S3 costs by 5%."),
    ("Stored S3 objects.", "Stored S3 objects.", "Stored 3 S3 objects."),
])
def test_identifier_does_not_exempt_other_claims(materials, edits, original, support, replacement):
    session, edit = evidence_case(materials, edits[0], original, support, replacement)
    assert blocks(session, [edit])[0]


def test_citation_must_include_exact_target(materials, edits):
    edit = edits[0].model_copy(update={"evidence_ids": ("E1-1",)})
    assert "reference" in blocks(materials, [edit])[0]


def test_no_change_requires_explanation(edits):
    assert ranked(PersonalResult(recommendations=(), no_change_reason="Already sufficient.")) == []
    for items, reason in [(edits, "Conflicting."), ([], None), ([], "\t")]:
        with pytest.raises(PersonalError):
            ranked(PersonalResult(recommendations=items, no_change_reason=reason))


def test_recheck_before_send(materials, monkeypatch):
    def authorize(request):
        monkeypatch.setattr(pricing, "OUTPUT_LIMIT", 4000)
        return True
    with pytest.raises(PersonalError, match="changed"):
        workflow.analyze(materials, None, authorize, print, live=True, model=pricing.MODEL, budget=pricing.BUDGET)


def test_invalid_result_is_not_no_change(materials):
    class BadService:
        def analyze(self, request):
            return Response("malformed", "Unknown")

    with pytest.raises(PersonalError, match="Invalid structured"):
        workflow.analyze(materials, BadService(), lambda _: True, print,
                         live=False, model=pricing.MODEL, budget=pricing.BUDGET)


@pytest.mark.parametrize("other", [
    "Cut latency by 20 %.", "Cut latency by 20\u00a0%.", "• Cut latency by 20%.",
    "  •\tCut  latency by 20.00 %.", "Cut latency by 25.01%.",
    "Cut latency by -25.0 %.", "Cut latency by +25%.", "Cut latency by 25.",
    "Cut latency by $25.", "Cut latency to 25%.",
])
def test_numeric_conflict_formats(materials, edits, other):
    proposal = "Cut latency by 25%."
    session, edit = evidence_case(materials, edits[0], "Cut latency.", proposal, proposal)
    assert blocks(session, [edit]) == [None]
    extra = materials.experience[1]
    passage = replace(extra.passages[0], text=other)
    extra = replace(extra, passages=(passage,))
    session = replace(session, experience=(*session.experience, extra))
    assert passage.id not in edit.evidence_ids
    reason, = blocks(session, [edit])
    assert reason and "metric attribution" in reason
    assert (passage.id, passage.location, passage.text) == ("E2-1", "line 1", other)


@pytest.mark.parametrize("other", [
    "Cut latency by 25.0%.", "• Cut latency by 25.000\u00a0%.", "Cut latency by 25 %.",
    "• Project 2 cut latency by 20 %.", "• Cut costs by 20 %.",
    "Cut latency by 20 % for Beta.", "Cut latency by approximately 20 %.",
])
def test_equivalent_or_unrelated_figures(materials, edits, other):
    proposal = "Cut latency by 25%."
    session, edit = evidence_case(materials, edits[0], "Cut latency.", proposal, proposal)
    doc = session.experience[0]
    extra = replace(doc.passages[0], id="extra", text=other)
    session = replace(session, experience=(replace(doc, passages=(*doc.passages, extra)),))
    assert blocks(session, [edit]) == [None]


def test_signed_fractional_percentages_compare_without_rounding(materials, edits):
    proposal = "Changed latency by -25.10%."
    session, edit = evidence_case(materials, edits[0], "Changed latency.", proposal, proposal)
    doc = session.experience[0]
    for amount, blocked in [("-25.1 %", False), ("-25.10000000000000001%", True), ("25.10%", True)]:
        extra = replace(doc.passages[0], id="extra", text=f"Changed latency by {amount}.")
        check = replace(session, experience=(replace(doc, passages=(*doc.passages, extra)),))
        reason, = blocks(check, [edit])
        if blocked:
            assert reason and "metric attribution" in reason
        else:
            assert reason is None


@pytest.mark.parametrize("cited", ["Cut latency by 25.0%.", "Cut latency by 25 %.",
                                    "• Cut latency by 25%."])
def test_comparison_format_cannot_supply_positive_support(materials, edits, cited):
    proposal = "Cut latency by 25%."
    session, edit = evidence_case(materials, edits[0], "Cut latency.", cited, proposal)
    doc = session.experience[0]
    uncited = replace(doc.passages[0], id="other", text=proposal)
    session = replace(session, experience=(replace(doc, passages=(*doc.passages, uncited)),))
    reason, = blocks(session, [edit])
    assert reason and "metric attribution" in reason


def test_comparison_format_cannot_change_resume_target(materials, edits):
    proposal = "Cut latency by 25%."
    session, edit = evidence_case(materials, edits[0], "• Cut latency.", proposal, proposal)
    reason, = blocks(session, [edit.model_copy(update={"original": "Cut latency."})])
    assert reason and "target" in reason


@pytest.mark.parametrize(("opposite", "other", "proposal"), [
    ("Reported a 2% increase in profit.", "Reported a 5% decrease in cancellations.",
     "Reported a decrease in profit."),
    ("Reported an increase in profit.", "Reported a decrease in cancellations.",
     "Reported a decrease in profit."),
    ("• Reported a 2\u00a0% decrease in profit.", "Reported an increase in sales.",
     "Reported an increase in profit."),
    ("Profit rose by 2%.", "Expenses fell.", "Profit fell."),
])
@pytest.mark.parametrize("cite_opposite", [True, False])
def test_direct_direction_conflict(materials, edits, opposite, other, proposal, cite_opposite):
    session, edit = evidence_case(materials, edits[0], "Reported profit.", other, proposal)
    doc = materials.experience[1]
    extra = replace(doc.passages[0], text=opposite)
    session = replace(session, experience=(*session.experience, replace(doc, passages=(extra,))))
    if cite_opposite:
        edit = edit.model_copy(update={"evidence_ids": (*edit.evidence_ids, extra.id)})
    reason, = blocks(session, [edit])
    assert reason and "direction" in reason


@pytest.mark.parametrize("other", [
    "Reported a 5% increase in cancellations.", "Project 2 reported an increase in profit.",
    "Reported an increase in profit for Beta.", "Reported a 5% decrease in profit.",
])
def test_direction_comparison_preserves_context(materials, edits, other):
    session, edit = evidence_case(materials, edits[0], "Reported profit.",
                                  "Reported a 2% decrease in profit.", "Reported a decrease in profit.")
    doc = session.experience[0]
    extra = replace(doc.passages[0], id="extra", text=other)
    session = replace(session, experience=(replace(doc, passages=(*doc.passages, extra)),))
    edit = edit.model_copy(update={"evidence_ids": (*edit.evidence_ids, extra.id)})
    assert blocks(session, [edit]) == [None]


@pytest.mark.parametrize("proposal", ["Project 1 reported a decrease in profit.", "Project 1 fell."])
def test_direction_ignores_job_and_retains_project_number(materials, edits, proposal):
    session, edit = evidence_case(materials, edits[0], proposal.removesuffix("."), proposal, proposal)
    opposite = proposal.replace("a decrease", "an increase").replace("fell", "rose")
    job = replace(session.job.passages[0], text=opposite)
    doc = session.experience[0]
    other = replace(doc.passages[0], id="other", text=opposite.replace("Project 1", "Project 2"))
    session = replace(session, job=replace(session.job, passages=(job, *session.job.passages[1:])),
                      experience=(replace(doc, passages=(*doc.passages, other)),))
    assert blocks(session, [edit]) == [None]


@pytest.mark.parametrize("replacement", ["and", "AND", "and the", "with and for", "using.", "and, the!"])
def test_connectors_alone_are_not_content(materials, edits, replacement):
    edit = edits[0].model_copy(update={"replacement": replacement})
    reason, = blocks(materials, [edit])
    assert reason and "substantive" in reason


@pytest.mark.parametrize("short", ["Python", "SQL", "C++", "S3", "Used SQL."])
def test_short_supported_text_is_reviewable(materials, edits, short):
    session, edit = evidence_case(materials, edits[0], f"Experience with {short}", short, short)
    assert blocks(session, [edit]) == [None]


def test_substantive_word_still_needs_evidence(materials, edits):
    reason, = blocks(materials, [edits[0].model_copy(update={"replacement": "using Rust"})])
    assert reason and "source support" in reason
