"""M5: 독립 검증기 (설계서 Ⅶ-1)."""
import pytest

from kcascade import months as M
from kcascade import verify as V
from kcascade.audit import run_audit
from kcascade.cashflow import simulate
from kcascade.stress import max_affordable_net_care_cost
from tests.conftest import toy_customer

NOV = M.parse("2026-11")


@pytest.fixture(scope="module")
def audit(example):
    return run_audit(example)


def test_all_checks_pass_on_example(audit):
    s = audit["summary"]
    assert s["n_failed"] == 0, s["failed"]
    assert s["n_cases"] == 11 + 15 + 9  # S0~S8·S2-R·S4-R + (S1·S2·S6) × 대안 5종 + S8 × 대안 9종(A6·A7·A8·A8-N 포함)
    ids = {k["id"] for k in audit["household_checks"]} | {k["id"] for c in audit["cases"].values() for k in c["checks"]}
    assert ids == {f"K{i:02d}" for i in range(1, 16)}
    # K15(간병퇴직 검사)는 간병퇴직 가구(S8과 A6 외 S8 대안)에만
    with_k15 = {cid for cid, c in audit["cases"].items() if any(k["id"] == "K15" for k in c["checks"])}
    assert with_k15 == {"S8", "S8-A1", "S8-A2", "S8-A3", "S8-A4", "S8-A5"}


def test_indep_loan_hand_calc(toy):
    """1,200만원 연 12% 12개월: 월 106.6185, 12회차 후 잔액 0."""
    pay, bal = V.indep_loan_payments(toy)
    assert pay[NOV] == pytest.approx(106.6185, abs=1e-4)
    assert bal[NOV + 11] == pytest.approx(0, abs=1e-9)
    assert len(pay) == 12


def test_indep_nps_and_tuition(example):
    assert M.fmt(V.indep_nps_start(example, "head")) == "2039-06"
    assert M.fmt(V.indep_nps_start(example, "spouse")) == "2041-10"
    t = V.indep_tuition(example)
    assert len(t) == 8 and t[M.parse("2028-02")] == pytest.approx(823.15 * 1.03 ** 2 / 2)


def test_indep_retirement_target_matches_engine(example):
    """은퇴목표 PV를 검증기 자체 식으로 다시 계산해 엔진(longterm.required_pv)과 대조."""
    sim = simulate(example)
    due = sim.rows[-1]
    assert V.indep_retirement_target(example, due) == pytest.approx(sim.summary["retirement_target"], rel=1e-12)
    assert V.indep_available(example, due) == pytest.approx(sim.summary["retirement_financial_assets"], rel=1e-12)


@pytest.fixture
def flat(write_customer):
    d = toy_customer()
    d["expenses"] = d["expenses"][:1]
    d["debts"], d["savings_plans"] = [], []
    d["assets"][2]["balance"] = 0
    d["goals"][0]["first_academic_year"] = 2030
    return write_customer(d)


def test_k14_threshold_hand_calc(flat):
    """손계산 임계점 300 (1000 + 4(200 − C) ≥ 600). 300은 통과, 299·301은 '최대 충족 정수'가 아니라 실패."""
    assert max_affordable_net_care_cost(flat, NOV, None, 0.0)["value"] == 300
    assert V.k14_threshold(flat, simulate, NOV, None, 0.0, 300)["passed"]
    assert not V.k14_threshold(flat, simulate, NOV, None, 0.0, 299)["passed"]
    assert not V.k14_threshold(flat, simulate, NOV, None, 0.0, 301)["passed"]


def test_k11_detects_goal_mismatch_on_toy(toy):
    """장난감 가구는 2027-02 유동성 위반 → 독립 판정 goals_met False."""
    rows = simulate(toy).rows
    g = V.indep_goals(toy, rows)
    assert g["liquidity_ok"] is False and g["goals_met"] is False
    assert not V.k11_goals(toy, rows, {"goals_met": True}, "toy")["passed"]
