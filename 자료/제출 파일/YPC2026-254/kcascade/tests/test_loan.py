import pytest

from kcascade import months as M
from kcascade.loan import annuity_payment, schedule
from kcascade.model import Debt


def _debt(**kw):
    base = dict(id="d", name="d", type="housing", balance=20000, annual_rate=0.04, remaining_months=180,
                method="annuity", status="example")
    base.update(kw)
    return Debt(**base)


def test_schedule_clears_balance():
    rows = schedule(_debt(), M.parse("2026-11"))
    assert len(rows) == 180
    assert rows[-1].month == M.parse("2041-10")
    assert rows[-1].balance_end == pytest.approx(0, abs=1e-9)
    assert sum(r.principal for r in rows) == pytest.approx(20000, abs=1e-6)


def test_example_mortgage_payment():
    # 20,000 × (0.04/12) / (1 − (1+0.04/12)^−180) ≈ 147.94
    assert annuity_payment(20000, 0.04, 180) == pytest.approx(147.94, abs=0.01)


def test_zero_rate():
    assert annuity_payment(1200, 0.0, 12) == 100


def test_unsupported_method():
    with pytest.raises(ValueError):
        schedule(_debt(method="bullet"), 0)
