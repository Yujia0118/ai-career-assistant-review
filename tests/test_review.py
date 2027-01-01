import pytest
from pydantic import ValidationError

from career_assistant.models import Review
from career_assistant.review import ask_review


@pytest.mark.parametrize("answers,decision,shown", [
    (["K"], "keep", False), (["C"], None, False),
    (["A", "V", "R"], "reject", True), (["V", "C"], None, True),
    (["V", "A", "C"], None, True), (["V", "A", "", "Y", "NO", "R"], "reject", True),
    (["V", "A", "YES"], "accept", True),
])
def test_interaction(monkeypatch, answers, decision, shown):
    displayed = []
    replies = iter(answers)
    monkeypatch.setattr("builtins.input", lambda _: next(replies))
    review = ask_review(lambda: displayed.append("shown"))
    assert review.decision == decision
    assert review.facts_confirmed == (decision == "accept")
    assert bool(displayed) == shown


@pytest.mark.parametrize("exception", [KeyboardInterrupt, EOFError])
def test_interruption_is_cancelled(monkeypatch, exception):
    def interrupt(prompt):
        raise exception

    monkeypatch.setattr("builtins.input", interrupt)
    assert ask_review(lambda: None) == Review()


@pytest.mark.parametrize("decision,confirmed", [
    ("keep", True), ("reject", True), (None, True), ("accept", False), ("accept", 1),
])
def test_invalid_confirmation(decision, confirmed):
    with pytest.raises(ValidationError):
        Review(decision=decision, facts_confirmed=confirmed)
