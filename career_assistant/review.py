"""Collect explicit decisions independently of the mock service."""

from collections.abc import Callable

from .models import Review


def _choice(prompt: str, options: set[str]) -> str:
    while True:
        answer = input(prompt).strip().upper()
        if answer in options:
            return answer
        print("Invalid choice. Enter one of the displayed options.")


def ask_review(show_suggestion: Callable[[], None]) -> Review:
    try:
        choice = _choice("[K] Keep current resume  [V] View replacement  [C] Cancel\n> ", {"K", "V", "C"})
        if choice == "K":
            return Review(decision="keep")
        if choice == "C":
            return Review()
        show_suggestion()
        while True:
            choice = _choice("[A] Accept  [R] Reject  [C] Cancel\n> ", {"A", "R", "C"})
            if choice == "R":
                return Review(decision="reject")
            if choice == "C":
                return Review()
            answer = _choice(
                "Do you confirm that the evidence accurately supports every factual claim "
                "in the suggested text?\nType YES to confirm, NO to return or C to cancel:\n> ",
                {"YES", "NO", "C"},
            )
            if answer == "YES":
                return Review(decision="accept", facts_confirmed=True)
            if answer == "C":
                return Review()
    except (EOFError, KeyboardInterrupt):
        return Review()
