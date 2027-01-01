"""Local estimates only. Rates in USD per million standard text tokens."""

from dataclasses import dataclass
from datetime import date
from decimal import Decimal

from .personal_documents import PersonalError

# https://developers.openai.com/api/docs/pricing — no cache writes, tools or premium tiers.
MODEL = "gpt-6.1-terra"
VERIFIED = date(2026, 12, 31)
PRICE_TTL_DAYS = 30
OUTPUT_LIMIT = 6_000
EXTRACTION_OUTPUT_LIMIT = 25_000
BUDGET = Decimal("0.50")


@dataclass(frozen=True)
class Quote:
    input_tokens: int
    estimated: Decimal
    budget: Decimal


def estimate(payload: str, model: str, budget: Decimal, today: date) -> Quote:
    # Use the byte estimate for text only, never for PDF page images.
    tokens = len(payload.encode("utf-8")) + 1024 if payload.strip() else 0
    return quote_tokens(tokens, OUTPUT_LIMIT, model, budget, today)


def quote_tokens(tokens: int, output_limit: int, model: str, budget: Decimal, today: date) -> Quote:
    if model != MODEL or not 0 <= (today - VERIFIED).days <= PRICE_TTL_DAYS:
        raise PersonalError("Unverified model or stale pricing. Check rates before requesting analysis.")
    if (type(tokens) is not int or tokens <= 0 or not budget.is_finite() or budget <= 0
            or output_limit not in (OUTPUT_LIMIT, EXTRACTION_OUTPUT_LIMIT)):
        raise PersonalError("Missing estimate or invalid budget.")
    if tokens > 272_000:
        raise PersonalError("Estimated request exceeds the supported short tier. Reduce the inputs.")
    cost = Decimal(tokens + output_limit * 5) / 1_000_000
    if cost > budget:
        raise PersonalError(f"Estimate of USD {cost:.6f} exceeds the USD {budget} budget. Request blocked.")
    return Quote(tokens, cost, budget)
