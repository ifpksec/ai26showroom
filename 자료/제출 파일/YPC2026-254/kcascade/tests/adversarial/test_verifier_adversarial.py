"""의도적 오류유발 — 엔진 결과를 일부러 망가뜨려 독립 검증기(K01~K15)가 잡는지 확인."""
import copy

import pytest

from kcascade import months as M
from kcascade import verify as V
from kcascade.balance_sheet import balance_sheet
from kcascade.care import Contribution, breakdown, scenario_from_household
from kcascade.cashflow import simulate
from kcascade.explain import check_amounts


@pytest.fixture(scope="module")
def base(example):
    sim = simulate(example)
    return sim.rows, sim.summary


def _tamper(rows, month, **kw):
    rows = copy.deepcopy(rows)
    r = next(x for x in rows if x["month"] == month)
    for k, v in kw.items():
        r[k] = v(r[k]) if callable(v) else v
    return rows


def test_k01_tampered_balance_sheet(example):
    """재무상태표 순자산을 1만원 부풀린 경우 (자산 ≠ 부채 + 순자산)."""
    bs = balance_sheet(example)
    bs["net_worth"] += 1
    assert not V.k01_balance_sheet(example, bs)["passed"]


def test_k02_cash_created_from_nothing(base):
    """2030-03 월말 현금을 근거 없이 1만원 늘린 경우 (유입·유출과 안 맞음)."""
    rows, _ = base
    assert V.k02_cash_identity(rows)["passed"]
    assert not V.k02_cash_identity(_tamper(rows, "2030-03", cash_end=lambda v: v + 1))["passed"]


def test_k03_salary_after_retirement(example, base):
    """가구주 은퇴 후(2035-01)에 급여 500을 넣은 경우."""
    rows, _ = base
    assert not V.k03_units_timing(example, _tamper(rows, "2035-01", salary_head=500.0))["passed"]


def test_k04_missing_mortgage_payment(example, base):
    """주담대 상환 중인 2033-07의 상환액을 0으로 지운 경우."""
    rows, _ = base
    assert not V.k04_mortgage(example, _tamper(rows, "2033-07", debt_payment=0.0))["passed"]


def test_k05_double_counted_transfer(example, base):
    """보충한 돈을 현금에도 넣고 투자자산에서는 빼지 않은 경우 (같은 돈을 두 번 셈)."""
    rows, _ = base
    m = next(r["month"] for r in rows if r["refill_investments"] > 0)
    bad = _tamper(rows, m, investments_end=lambda v: v + 100)
    assert not V.k05_conservation(example, bad)["passed"]


def test_k06_pension_before_start(example, base):
    """국민연금 개시(2039-06) 전 달 2039-05에 연금 170을 넣은 경우 (결과 행 조작)."""
    rows, _ = base
    assert not V.k06_nps(example, _tamper(rows, "2039-05", nps_head=170.0))["passed"]


def test_k07_tuition_wrong_month(example, base):
    """첫 등록금을 납부월(2028-02)이 아닌 2028-03에 낸 것으로 바꾼 경우."""
    rows, _ = base
    bad = _tamper(_tamper(rows, "2028-02", tuition_due=0.0), "2028-03", tuition_due=429.0)
    assert not V.k07_tuition(example, bad)["passed"]


def test_k08_unconfirmed_contribution_used(example):
    """needs_confirmation 누나 분담 40을 몰래 계산에 넣는 잘못된 엔진 함수."""
    sc = scenario_from_household(example, "facility", duration=12,
                                 contributions=[Contribution("sibling", "누나", 40, "needs_confirmation")])
    assert V.k08_contributions(example, sc, breakdown)["passed"]

    def leaky(hh, s, m):  # 미확정 분담을 몰래 반영하는 잘못된 엔진
        b = breakdown(hh, s, m)
        b["sibling"], b["contributions_used"], b["net"] = 40, 40, b["gross_burden"] - 40
        return b
    assert not V.k08_contributions(example, sc, leaky)["passed"]


def test_k09_facility_grade3(example):
    """시설급여 대상이 아닌 3등급으로 시설 시나리오를 돌린 경우."""
    sc = scenario_from_household(example, "facility", grade=3)
    assert not V.k09_eligibility(example, sc)["passed"]


def test_k10_liquidity_flag_flipped(example, base):
    """2038-01 현금을 최소 유동성보다 1만원 낮게 만들었는데 판정 표시는 그대로인 경우."""
    rows, summary = base
    floor = next(r for r in rows if r["month"] == "2038-01")["min_liquidity"]
    bad = _tamper(rows, "2038-01", cash_end=floor - 1)  # 최소 유동성보다 1만원 낮게, 판정 표시는 그대로
    assert not V.k10_liquidity(example, bad, summary)["passed"]


def test_k11_reported_goal_wrong(example, base):
    """S0가 목표를 충족하는데 보고서에는 미충족으로 적은 경우."""
    rows, _ = base
    assert not V.k11_goals(example, rows, {"goals_met": False, "retirement_ok": False}, "S0")["passed"]


def test_k13_house_used(example, base):
    """주택 잔액을 현금흐름 행에 넣거나 은퇴자산에 주택 75,000을 더한 경우."""
    rows, summary = base
    bad = _tamper(rows, "2040-01", house_end=75000.0)
    assert not V.k13_house(example, bad, summary)["passed"]
    s2 = {**summary, "retirement_financial_assets": summary["retirement_financial_assets"] + 75000}
    assert not V.k13_house(example, rows, s2)["passed"]


def test_k14_threshold_off_by_one(example):
    """금액 임계점을 1만원 낮게 보고한 경우 (최대 충족 정수가 아님)."""
    from kcascade.stress import max_affordable_net_care_cost
    t = max_affordable_net_care_cost(example, M.parse("2026-11"), 60, 0.03)["value"]
    assert V.k14_threshold(example, simulate, M.parse("2026-11"), 60, 0.03, t)["passed"]
    assert not V.k14_threshold(example, simulate, M.parse("2026-11"), 60, 0.03, t - 1)["passed"]


def test_k12_explanation_invented_amount():
    """AI 설명에 엔진에 없는 금액(월 98만원 절약)·연월(2039-06)을 지어 넣은 경우."""
    facts = {"numbers": {"net": 141.848, "threshold": 108}, "months": ["2041-12"]}
    assert not check_amounts("순부담 월 141.8만원, 시설로 옮기면 월 98만원 절약", facts)["ok"]
    assert not check_amounts("2039-06부터 연금으로 해결", facts)["ok"]


def test_k07_tuition_during_military_leave(example):
    """군 복무 경로에서 휴학 중(2030-08)에 등록금을 내게 만든 경우."""
    from kcascade.education import with_path
    h = with_path(example, "military")
    rows = simulate(h).rows
    assert V.k07_tuition(h, rows)["passed"]
    bad = _tamper(rows, "2030-08", tuition_due=430.0)
    assert not V.k07_tuition(h, bad)["passed"]


@pytest.fixture(scope="module")
def s8_rows(example):
    from kcascade.care import net_path
    from kcascade.scenarios import build_scenarios
    c = build_scenarios(example)["S8"]
    return c.hh, simulate(c.hh, net_path(c.hh, c.care)).rows


def test_k15_salary_after_caregiver_quit(s8_rows):
    """간병퇴직(2026-12) 후에도 배우자 급여가 들어오게 만든 경우."""
    hq, rows = s8_rows
    assert V.k15_caregiver_quit(hq, rows)["passed"]
    assert not V.k15_caregiver_quit(hq, _tamper(rows, "2028-03", salary_spouse=360.0))["passed"]


def test_k15_db_paid_twice(s8_rows):
    """퇴직 때 받은 DB 퇴직금을 정년 시점(2036-10)에 한 번 더 받게 만든 경우."""
    hq, rows = s8_rows
    assert not V.k15_caregiver_quit(hq, _tamper(rows, "2036-10", db_lump_sum_gross=11382.36))["passed"]


def test_k15_pension_not_recalculated(s8_rows):
    """간병퇴직 후 국민연금을 재계산하지 않고 정년 근무 기준 금액을 그대로 쓴 경우."""
    hq, rows = s8_rows
    h = copy.deepcopy(hq)
    pen = next(p for p in h.pensions if p.owner == "spouse")
    pen.formula = dict(pen.formula, monthly_2026=155.07090632687496)
    assert not V.k15_caregiver_quit(h, rows)["passed"]
