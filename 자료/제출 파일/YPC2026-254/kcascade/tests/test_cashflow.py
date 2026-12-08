import pytest

from kcascade import months as M
from kcascade.cashflow import simulate, tuition_schedule


@pytest.fixture(scope="module")
def base(example):
    return simulate(example)


def test_nps_not_paid_before_start(example, base):
    for p in example.pensions:
        for r in base.rows:
            if r["m"] < p.start_month:
                assert r[p.id] == 0, (p.id, r["month"])
            else:
                assert r[p.id] > 0, (p.id, r["month"])


def test_salary_ends_at_60(example, base):
    assert base.row(M.parse("2034-05"))["salary_head"] > 0
    assert base.row(M.parse("2034-06"))["salary_head"] == 0
    assert base.row(M.parse("2036-09"))["salary_spouse"] > 0
    assert base.row(M.parse("2036-10"))["salary_spouse"] == 0


def test_salary_steps_each_january(base):
    nov, jan = base.row(M.parse("2026-11")), base.row(M.parse("2027-01"))
    assert nov["salary_head"] == 560
    assert jan["salary_head"] == pytest.approx(560 * 1.02)


def test_tuition_eight_semesters(example):
    """손계산: 사립 4년제 823.15 × 1.03^(학년도−2026) / 2 → 2028-02 = 436.64, 8학기 (2028-02 ~ 2031-08)."""
    t = tuition_schedule(example)
    assert [M.fmt(m) for m in sorted(t)] == [f"{y}-{mm:02d}" for y in range(2028, 2032) for mm in (2, 8)]
    # 사립 4년제 823.15 × 1.03^(학년도−2026) / 2학기 (팀 확정표 2차 7: 상승률 3%)
    assert t[M.parse("2028-02")] == pytest.approx(823.15 * 1.03 ** 2 / 2)
    assert t[M.parse("2028-02")] == pytest.approx(436.64, abs=0.01)
    assert t[M.parse("2031-08")] == pytest.approx(823.15 * 1.03 ** 5 / 2)


def test_cash_identity_every_month(base):
    """설계서 Ⅶ-1: 현금유입과 유출의 월별 일치."""
    for r in base.rows:
        expected = (r["cash_open"] + r["interest_cash"] + r["income_net"] - r["exp_fixed"] - r["exp_variable"]
                    - r["debt_payment"] - r["extra_outflow"] - r["contributions"] - r["tuition_from_cash"]
                    + r["edu_release"] + r["refill_investments"] + r["refill_pension_net"])
        assert r["cash_end"] == pytest.approx(expected, abs=1e-6), r["month"]


def test_db_lump_sum_hand_calc(example, base):
    """DB형 퇴직금 손계산 (팀 확정표 2차 2):
    가구주: 퇴직 직전 3개월(2034-03~05) 세전 월급 720 × 1.02^8 = 843.6047, 근속 2015-01~2034-05 = 233개월
            → 843.6047 × 233 / 12 = 16,379.80, 2034-06 일시금, 세후 95%를 가구주 연금계좌로
    배우자: 450 × 1.02^10 = 548.5463, 근속 2016-01~2036-09 = 249개월 → 548.5463 × 249 / 12 = 11,382.36 (2036-10)"""
    from kcascade.cashflow import db_lump_sum_gross
    head, n_head = db_lump_sum_gross(example, "head")
    sp, n_sp = db_lump_sum_gross(example, "spouse")
    assert (n_head, n_sp) == (233, 249)
    assert head == pytest.approx(720 * 1.02 ** 8 * 233 / 12) and head == pytest.approx(16379.80, abs=0.01)
    assert sp == pytest.approx(450 * 1.02 ** 10 * 249 / 12) and sp == pytest.approx(11382.36, abs=0.01)
    may, jun = base.row(M.parse("2034-05")), base.row(M.parse("2034-06"))
    assert jun["db_lump_sum_gross"] == pytest.approx(head)
    assert jun["retirement_benefit_tax"] == pytest.approx(head * 0.05)
    r = M.monthly_rate(example.assumptions.returns["pension"])
    assert jun["pension_head_end"] - may["pension_head_end"] * (1 + r) == pytest.approx(head * 0.95, abs=1e-6)
    assert base.row(M.parse("2036-10"))["db_lump_sum_gross"] == pytest.approx(sp)
    # 그 외 달에는 퇴직금 없음
    assert sum(1 for x in base.rows if x["db_lump_sum_gross"] > 0) == 2


def test_mortgage_payment_hand_calc(example, base):
    """주담대 12,000 · 연 4.5% 고정 · 90개월 원리금균등 (팀 확정표 2차 1-1):
    i = 0.045/12 = 0.00375, PMT = 12,000 × i / (1 − 1.00375^−90) = 157.344 → 2026-11~2034-04"""
    i = 0.045 / 12
    pmt = 12000 * i / (1 - (1 + i) ** -90)
    assert pmt == pytest.approx(157.344, abs=0.001)
    assert base.row(M.parse("2026-11"))["debt_payment"] == pytest.approx(pmt)
    assert base.row(M.parse("2026-11"))["debt_interest"] == pytest.approx(12000 * i)  # 45.0 (고정지출)
    assert base.row(M.parse("2026-11"))["debt_principal"] == pytest.approx(pmt - 45.0)  # 저축·투자 분류


def test_mortgage_ends_2034_04(base):
    assert base.row(M.parse("2034-04"))["debt_payment"] > 0
    assert base.row(M.parse("2034-05"))["debt_payment"] == 0
    assert base.row(M.parse("2034-05"))["debt_balance"] == pytest.approx(0, abs=1e-6)


def test_baseline_meets_goals(base):
    s = base.summary
    assert s["liquidity_ok_all_months"]
    assert s["education_ok"]
    assert s["retirement_shortfall"] == 0
    assert s["tuition_payments_outside_sim"] == 0


def test_violation_detected_mid_period_even_if_end_ok(write_customer):
    """종료 시점만 보면 놓치는 중간 위반을 잡는지. 투자자산 0, 2026-12 일회성 유출."""
    from tests.conftest import toy_customer
    d = toy_customer()
    d["simulation"]["end"] = "2027-06"
    d["debts"] = []
    d["goals"][0]["first_academic_year"] = 2030  # 등록금은 기간 밖
    d["assets"][2]["balance"] = 0
    d["savings_plans"] = []
    hh = write_customer(d)
    # 최소유동성 600, 월 잉여 150. 11월 1,150 → 12월 1,150+150−800 = 500 (위반) → 1월 650 (회복)
    res = simulate(hh, {M.parse("2026-12"): 800})
    assert res.summary["first_violation_month"] == "2026-12"
    assert res.rows[-1]["liquidity_ok"]
    assert res.row(M.parse("2027-01"))["cash_end"] == pytest.approx(650)


def test_pension_not_drawn_before_access_age(example):
    """2027년 대규모 유출로 투자자산이 소진돼도 연금계좌는 55세(가구주 2029-05) 전 인출 불가."""
    res = simulate(example, {M.parse("2027-03"): 20000})
    assert res.summary["first_violation_month"] == "2027-03"
    for r in res.rows:
        if r["m"] < M.parse("2029-05"):
            assert r["refill_pension_net"] == 0, r["month"]
    assert any(r["refill_pension_net"] > 0 for r in res.rows)


def test_more_outflow_never_better(example, base):
    """돌봄비 같은 추가유출이 커질수록 결과가 나빠지는지 (M2 이분탐색 단조성 전제)."""
    prev = base.summary["end_financial_assets_ex_edu"]
    for amt in (50, 100, 200):
        s = simulate(example, lambda m, a=amt: a).summary
        assert s["end_financial_assets_ex_edu"] < prev
        prev = s["end_financial_assets_ex_edu"]


def test_annual_taxes_and_car_replacement(base):
    """재산세 25 (7·9월), 자동차세 25 (6·12월): 기준연도 가격 × 물가 → 월 생활비 차이로 확인.
    차량 교체 2,500은 명목 2031-06 일시 지출 (물가 미적용)."""
    liv = {x: base.row(M.parse(x))["exp_living"] for x in ("2027-05", "2027-06", "2027-07", "2027-08",
                                                            "2031-05", "2031-06", "2031-07")}
    assert liv["2027-06"] - liv["2027-05"] == pytest.approx(25 * 1.02)       # 자동차세
    assert liv["2027-07"] - liv["2027-08"] == pytest.approx(25 * 1.02)       # 재산세
    assert liv["2031-06"] - liv["2031-05"] == pytest.approx(2500 + 25 * 1.02 ** 5)  # 차량 교체 + 자동차세
    assert liv["2031-07"] - liv["2031-05"] == pytest.approx(25 * 1.02 ** 5)  # 재산세만


def test_db_both_spouses_same_month(example):
    """손계산(E11): 부부 근로 마지막 달이 같으면(배우자 2034-05 간병퇴직 = 가구주 정년) 2034-06에 DB 일시금 둘 다 지급.
    가구주 16,379.80 + 배우자 450 × 1.02^8 × 근속 221개월(2016-01~2034-05) / 12 = 9,710.13 → 26,089.93."""
    from kcascade.stress import with_caregiver_quit
    h = with_caregiver_quit(example, "spouse", M.parse("2034-05"))
    rows = simulate(h).rows
    paid = [(r["month"], r["db_lump_sum_gross"]) for r in rows if r["db_lump_sum_gross"] > 0]
    sp = 450 * 1.02 ** 8 * 221 / 12
    assert sp == pytest.approx(9710.13, abs=0.01)
    assert paid == [("2034-06", pytest.approx(720 * 1.02 ** 8 * 233 / 12 + sp))]
    assert paid[0][1] == pytest.approx(26089.93, abs=0.01)
