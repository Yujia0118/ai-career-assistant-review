"""Pricing applies only to the reviewed model and short text tier."""

from datetime import timedelta
from decimal import Decimal

import pytest

from career_assistant import pricing
from career_assistant.personal_documents import PersonalError


def test_exact_budget_and_utf8():
    body = "é" * 9488
    result = pricing.estimate(body, pricing.MODEL, Decimal("0.05"), pricing.VERIFIED)
    assert result.input_tokens == 20_000
    assert result.estimated == Decimal("0.05")
    with pytest.raises(PersonalError, match="exceeds"):
        pricing.estimate(body, pricing.MODEL, Decimal("0.049999"), pricing.VERIFIED)


@pytest.mark.parametrize("amount", ["0", "-1", "Infinity", "NaN"])
def test_invalid_budget(amount):
    with pytest.raises(PersonalError):
        pricing.estimate("test", pricing.MODEL, Decimal(amount), pricing.VERIFIED)


@pytest.mark.parametrize("delta", [-1, 31])
def test_stale_rates(delta):
    with pytest.raises(PersonalError):
        pricing.estimate("input", pricing.MODEL, pricing.BUDGET, pricing.VERIFIED + timedelta(days=delta))


@pytest.mark.parametrize("body,model", [("", pricing.MODEL), ("data", "other"), ("x" * 272000, pricing.MODEL)])
def test_block_unpriced_requests(body, model):
    with pytest.raises(PersonalError):
        pricing.estimate(body, model, pricing.BUDGET, pricing.VERIFIED)
