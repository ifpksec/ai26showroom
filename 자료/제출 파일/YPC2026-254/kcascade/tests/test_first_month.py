"""2026-11 첫 달 S0 vs S1 현금흐름·비율·보충 이체 (E13 회귀 + 손계산, 팀원 B 검산 2026-11-08)."""
import copy
import json

import pytest

from kcascade.diagnosis import cashflow_statement, diagnose
from kcascade.model import CUSTOMER_PATH, household_from_raw, load_policy
from kcascade.ratios import ledger_check
from kcascade.scenarios import build_scenarios, net_path
from kcascade.stress import evaluate


def _hh(include_care=False):
    hh = household_from_raw(json.loads(CUSTOMER_PATH.read_text(encoding="utf-8")), load_policy())
    if include_care:
        hh = copy.deepcopy(hh)
        hh.liquidity.include_care = True
    return hh


def _first(hh, sid):
    c = build_scenarios(hh)[sid]
    sim = evaluate(c.hh, net_path(c.hh, c.care) if c.care else None)["sim"]
    return sim, diagnose(c.hh, sim)


def _ratio(d, word):
    return next(r["value"] for r in d["ratios"] if word in r["name"])


def test_s1_first_month_includes_care():
    sim, d = _first(_hh(), "S1")
    cf = cashflow_statement(sim.rows[0])
    assert cf["care_net"] == pytest.approx(110.89, abs=0.01)
    # 손계산: 고정 108.11 + 이자 45 + 돌봄 110.89 = 264.00, 변동 382.79 → 646.79
    assert cf["total_spending"] == pytest.approx(646.79, abs=0.01)
    assert cf["surplus_after_savings"] == pytest.approx(920 - 646.79 - 115 - 112.34, abs=0.01)
    assert _ratio(d, "가계수지") == pytest.approx(646.79 / 920, abs=1e-4)
    assert _ratio(d, "비상") == pytest.approx(2000 / 646.79, abs=0.01)
    assert sim.rows[0]["refill_investments"] == pytest.approx(609.52, abs=0.01)


def test_s0_first_month_unchanged():
    sim, d = _first(_hh(), "S0")
    cf = cashflow_statement(sim.rows[0])
    assert cf["care_net"] == 0
    assert cf["total_spending"] == pytest.approx(565.90, abs=0.01)
    assert sim.rows[0]["refill_investments"] == pytest.approx(528.63, abs=0.01)


def test_ledger_check_holds_with_care():
    sim, _ = _first(_hh(), "S1")
    for row in sim.rows[:24]:
        assert ledger_check(row)["ok"]


def test_strong_target_includes_care():
    sim, d = _first(_hh(include_care=True), "S1")
    # 6 × (285.77 + 157.34 + 110.89) = 3,324.00 근처 (돌봄비 반올림 차이 허용)
    assert d["min_liquidity"]["required"] == pytest.approx(6 * (285.77 + 157.34 + 110.89), abs=0.1)
    base_sim, _ = _first(_hh(), "S1")
    assert sim.rows[0]["refill_investments"] > base_sim.rows[0]["refill_investments"]


def test_include_care_default_off_s0_identical():
    a, _ = _first(_hh(), "S0")
    b, _ = _first(_hh(include_care=True), "S0")
    assert a.rows[-1]["cash_end"] == pytest.approx(b.rows[-1]["cash_end"])
