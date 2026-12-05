"""The money rule for `brieflet init` / `pr`: local and subscription are $0, paid needs an estimate and --yes."""
from brieflet.application.cost_check import check_cost
from brieflet.presentation.cli import _cost_line


class Model:
    def __init__(self, paid, billing, usd=None):
        self.paid, self.billing, self.usd, self.asked = paid, billing, usd, False

    def estimate_usd(self, planned):
        self.asked = True
        return self.usd


def test_local_is_free_and_never_blocked():
    m = Model(False, "local")
    c = check_cost(m, [("small", 100, 10)])
    assert not c.blocks(approved=False) and not m.asked
    assert _cost_line(c) == "Cost: $0 (local model)."


def test_subscription_says_so():
    c = check_cost(Model(False, "subscription"), [])
    assert not c.blocks(approved=False)
    assert _cost_line(c) == "Cost: $0 extra (uses your subscription's usage limits)."


def test_paid_needs_yes_and_shows_estimate():
    c = check_cost(Model(True, "api", 0.0123), [("write", 1000, 100)])
    assert c.blocks(approved=False) and not c.blocks(approved=True)
    assert _cost_line(c) == "Cost estimate (worst case): $0.012"
    assert _cost_line(check_cost(Model(True, "api", None), [])).endswith("unknown (no price for this model)")
