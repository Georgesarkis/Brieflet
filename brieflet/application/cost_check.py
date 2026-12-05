"""Money rule for `brieflet init` / `brieflet pr`: show the cost before any model call, and never send to a paid
backend without the user's explicit yes (`--yes`).

Local models cost $0. A plugin on the user's own subscription is $0 extra (it uses the plan's usage limits).
Anything else is paid and gets a worst-case estimate first.
"""
from __future__ import annotations

from dataclasses import dataclass

from .ports import LanguageModel


@dataclass(frozen=True)
class CostCheck:
    paid: bool
    subscription: bool              # free per call, but counts against the user's plan limits
    usd: float | None               # worst-case estimate; None when a model has no price

    def blocks(self, approved: bool) -> bool:
        """A paid run without the user's yes must not start."""
        return self.paid and not approved


def check_cost(model: LanguageModel, planned: list[tuple[str, int, int]]) -> CostCheck:
    if not model.paid:
        return CostCheck(False, model.billing == "subscription", 0.0)
    return CostCheck(True, False, model.estimate_usd(planned))
