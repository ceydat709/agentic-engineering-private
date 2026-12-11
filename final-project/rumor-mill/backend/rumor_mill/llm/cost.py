"""Token cost metering and spend caps (NFR-1, AC-10)."""

from __future__ import annotations

import os
from dataclasses import dataclass


class BudgetExceeded(RuntimeError):
    pass


@dataclass(frozen=True)
class Prices:
    """USD per million tokens. Set these from the provider's price page;
    nothing here guesses them."""

    input_per_mtok: float
    output_per_mtok: float

    @classmethod
    def from_env(cls) -> Prices:
        try:
            return cls(
                input_per_mtok=float(os.environ["RUMOR_MILL_PRICE_INPUT_PER_MTOK"]),
                output_per_mtok=float(os.environ["RUMOR_MILL_PRICE_OUTPUT_PER_MTOK"]),
            )
        except KeyError as e:
            raise RuntimeError(
                f"Set {e.args[0]} (USD per million tokens) before making real model calls"
            ) from None

    def cost(self, input_tokens: int, output_tokens: int) -> float:
        return (input_tokens * self.input_per_mtok + output_tokens * self.output_per_mtok) / 1e6


class CostMeter:
    """Tracks spend against an optional cap. Shared by every call in a phase
    (dev, benchmark, demo), so the harness can stop at the phase cap."""

    def __init__(self, prices: Prices, cap_usd: float | None = None) -> None:
        self.prices = prices
        self.cap_usd = cap_usd
        self.spent_usd = 0.0

    def charge(self, input_tokens: int, output_tokens: int) -> float:
        cost = self.prices.cost(input_tokens, output_tokens)
        self.spent_usd += cost
        return cost

    @property
    def exhausted(self) -> bool:
        return self.cap_usd is not None and self.spent_usd >= self.cap_usd

    def check(self) -> None:
        """Call before starting new work (a run, a model call)."""
        if self.exhausted:
            raise BudgetExceeded(f"spent ${self.spent_usd:.4f} of ${self.cap_usd:.2f} cap")
