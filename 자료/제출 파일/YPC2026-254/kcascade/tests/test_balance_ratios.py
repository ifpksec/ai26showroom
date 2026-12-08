import pytest

from kcascade import ratios as R
from kcascade.balance_sheet import balance_sheet
from kcascade.cashflow import simulate
from kcascade.diagnosis import diagnose


def test_balance_sheet_identity(example):
    bs = balance_sheet(example)
    assert bs["total_assets"] == pytest.approx(bs["total_debts"] + bs["net_worth"])
    assert bs["total_assets"] == 73200  # 금융 12,000 + 주택 60,000 + 자동차 1,200
    assert bs["total_debts"] == 12000


def test_liquid_assets_exclude_house_pension_earmark(example):
    bs = balance_sheet(example)
    # 현금 2,000 + 투자 4,000 (교육자금 1,500·연금계좌·주택·차 제외)
    assert bs["liquid_assets"] == 6000
    assert bs["earmarked_assets"] == 1500
    assert bs["financial_assets"] == 12000  # 팀 확정표 2차 1-2 배분 합계


def test_ratio_denominators_net_vs_gross():
    """소비성부채비율은 순수입, 주거·총부채상환비율은 총수입 (교재 67쪽, V01)."""
    assert R.consumer_debt_ratio(100, 500) == 0.2
    assert R.housing_debt_service_ratio(100, 1000) == 0.1
    assert R.total_debt_service_ratio(360, 1000) == 0.36
    assert R.household_balance_ratio(0, 0) is None


def test_example_ratios_hand_check(example):
    """2026-11 첫 달 손계산 (교재 59·61쪽: 대출이자=고정지출, 원금상환=저축·투자; 4차 1-1 보험료 중복 제거 후):
    순수입 560+360=920, 총수입 720+450=1,170
    주담대 12,000 연 4.5% 90개월 원리금 157.3441 = 이자 (12,000×0.045/12 = 45) + 원금 112.3441
    고정 생활비 = 관리비 33.31 + 보험 60 + 통신 14.80 = 108.11
    변동 = 식비 133.25 + 교통 29.61 + 의료 14.80 + 사교육 79.3 + 여가 88.82 + 경조사 37.01 + 어머니 용돈 30 = 412.79
    월 총지출 = 108.11 + 45 + 412.79 = 565.9 → 가계수지 565.9/920 = 61.51%, 비상예비 2,000/565.9 = 3.53개월
    주거·총부채상환 = 157.3441/1,170 = 13.45%, 부채부담 12,000/73,200 = 16.39%"""
    sim = simulate(example)
    bs = balance_sheet(example)
    by = {r["key"]: r for r in R.afpk_ratios(sim.rows[0], bs)}
    pay, interest = 157.3441, 12000 * 0.045 / 12
    spending = 108.11 + interest + 412.79
    assert spending == pytest.approx(565.9, abs=1e-9)
    assert by["household_balance"]["value"] == pytest.approx(spending / 920, abs=1e-6)
    assert by["household_balance"]["value"] == pytest.approx(0.6151, abs=1e-4)
    assert by["emergency_fund"]["value"] == pytest.approx(2000 / spending, abs=1e-6)
    assert by["emergency_fund"]["value"] == pytest.approx(3.534, abs=1e-3)
    assert by["consumer_debt"]["value"] == 0
    assert by["housing_dsr"]["value"] == pytest.approx(pay / 1170, abs=1e-5)
    assert by["total_dsr"]["value"] == pytest.approx(pay / 1170, abs=1e-5)
    assert by["housing_debt_assets"]["value"] == pytest.approx(12000 / 73200)
    assert by["total_debt_assets"]["value"] == pytest.approx(12000 / 73200)
    assert {r["page"] for r in by.values()} == {64, 65, 67}
    assert all(r["ok"] for r in by.values())


def test_consumption_is_490_9(example):
    """4차 1-1 (V08): 2026-11 소비지출 = 사교육 79.3 + 보험료 60 + 나머지 351.6 = 490.9 (보험료는 소비지출의 '보험' 항목).
    소비지출 밖: 어머니 용돈 30(가구간 이전). 이전 버전은 보험료를 490.9 밖에 따로 더해 이중 계산했음."""
    cons = [e for e in example.expenses if e.in_consumption]
    assert {e.id for e in cons} >= {"child_tutoring", "insurance"}
    assert sum(e.monthly for e in cons) == pytest.approx(490.9, abs=1e-9)
    assert sum(e.monthly for e in cons if e.id not in ("child_tutoring", "insurance")) == pytest.approx(351.6, abs=1e-9)
    assert not next(e for e in example.expenses if e.id == "mother_allowance").in_consumption
    row = simulate(example).rows[0]
    assert row["exp_living"] - 30 == pytest.approx(490.9, abs=1e-9)  # 2026-11은 연 1회 세금 없음


def test_interest_in_fixed_principal_in_savings(toy):
    """장난감 가구 첫 달: 대출 1,200 연 12% → 이자 12 (고정지출), 원금 94.6185 (저축·투자).
    월 총지출 = 고정 100 + 이자 12 + 변동 50 = 162. 저축·투자 = 적립 20 + 원금 94.6185 = 114.6185.
    총부채상환비율 분자는 원리금 106.6185 그대로. (교재 59·61쪽)"""
    from kcascade.diagnosis import cashflow_statement
    row = simulate(toy).rows[0]
    assert R.fixed_expenses(row) == pytest.approx(112.0)
    assert R.total_spending(row) == pytest.approx(162.0)
    assert R.savings_investment(row) == pytest.approx(114.6185, abs=1e-4)
    cf = cashflow_statement(row)
    # 현금흐름표 항목 합 = 순수입 (잉여 포함)
    assert cf["total_spending"] + cf["savings_investment"] + cf["surplus_after_savings"] == pytest.approx(300)
    by = {r["key"]: r for r in R.afpk_ratios(row, balance_sheet(toy))}
    assert by["total_dsr"]["numerator"] == pytest.approx(106.6185, abs=1e-4)
    assert by["household_balance"]["value"] == pytest.approx(162 / 300)


def test_emergency_fund_two_standards(example):
    sim = simulate(example)
    ef = R.emergency_funds(sim.rows[0], balance_sheet(example), 6)
    assert ef["afpk"]["band"] == "적정"  # 3.53개월
    # 필수 생활비 (관리비 33.31 + 보험 60 + 통신 14.80 + 식비 133.25 + 교통 29.61 + 의료 14.80 = 285.77) + 주담대 157.3441
    # → × 6 = 2,658.68 > 현금 2,000 (첫 달 투자자산에서 보충)
    assert ef["project"]["required"] == pytest.approx(6 * (285.77 + 157.3441), abs=1e-3)
    assert ef["project"]["ok"] is False
    assert "자체 가정" in ef["project"]["basis"]


def test_diagnose_outputs(example):
    d = diagnose(example)
    for key in ("balance_sheet", "cashflow_statement", "ratios", "emergency_fund", "savings_capacity",
                "debt_burden", "education", "retirement", "liquidity", "unconfirmed_inputs"):
        assert key in d
    assert d["debt_burden"]["debt_free_month"] == "2034-04"  # 90개월, 가구주 은퇴 전 완납
    assert d["retirement"]["nps_start"] == {"head": "2039-06", "spouse": "2041-10"}


def test_min_liquidity_detail_and_execution_plan(example):
    """4차 1-2 손계산: 최소 유동성 = 6 × (필수 생활비 285.77 + 주담대 원리금 157.3441 = 443.1141) = 2,658.68.
    현금 2,000만으로는 658.68 부족. 그달 수입·지출 후 현금(이동 전) + 이동액 = 최소 유동성.
    실행안 1번 금액 = 엔진이 2026-11에 투자자산에서 현금으로 옮긴 금액."""
    d = diagnose(example)
    liq, plan = d["min_liquidity"], d["execution_plan"][0]
    assert liq["essential_living"] == pytest.approx(285.77) and liq["required"] == pytest.approx(6 * (285.77 + 157.3441), abs=1e-3)
    assert sum(i["monthly"] for i in liq["essential_items"]) == pytest.approx(285.77)
    assert {i["id"] for i in liq["essential_items"]} == {"housing_utility", "insurance", "telecom", "food_living",
                                                          "transport", "medical"}
    assert liq["shortfall_vs_opening_cash"] == pytest.approx(liq["required"] - 2000)
    assert liq["cash_before_refill"] + liq["moved_from_investments"] == pytest.approx(liq["required"])
    row = simulate(example).rows[0]
    assert plan["no"] == 1 and plan["amount"] == pytest.approx(row["refill_investments"])
    assert f"{row['refill_investments']:,.2f}만 원을 2026-11 월말에 CMA로" in plan["text"]
    assert "(필수 생활비 285.77 + 주담대 원리금 157.34 = 443.11) = 2,658.68" in liq["formula"]


def test_household_balance_formula_and_ledger(example):
    """4차 1-3: 월 총지출 = 고정(생활 108.11 + 이자 45 = 153.11) + 변동 412.79 = 565.9, 원금 112.3441·저축 115 제외.
    원장 920 − 565.9 − 112.3441 − 115 = 126.7559 = 엔진 현금 잔액 변화 (2026-11). 돌봄 시나리오(S1)도 전 월 일치."""
    from kcascade.care import net_path, scenario_from_household
    from kcascade.ratios import ledger_check
    d = diagnose(example)
    comp = next(r for r in d["ratios"] if r["key"] == "household_balance")["spending_components"]
    assert (comp["fixed_living"], comp["debt_interest"]) == (pytest.approx(108.11), pytest.approx(45.0))
    assert comp["total"] == pytest.approx(565.9) and comp["excluded_principal"] == pytest.approx(112.3441, abs=1e-4)
    lc = d["ledger_check"]
    assert lc["ledger_net_cashflow"] == pytest.approx(920 - 565.9 - 112.3441 - 115, abs=1e-4) and lc["ok"]
    sc = scenario_from_household(example, "home", duration=36)
    assert all(ledger_check(r)["ok"] for r in simulate(example, net_path(example, sc)).rows)


def test_liquidity_single_rule_and_2026_11_check(example):
    """5차 2: 판정 기준 하나 — 월말 CMA ≥ 최소 유동성, 부족분은 같은 달 투자자산 보충 이체 후 판단.
    2026-11 검산: 기초 2,000 + 순유입 130.06 + 이체 528.63 = 월말 2,658.68 = 최소 유동성, 이체 전 부족 658.68 = 순유입 + 이체."""
    d = diagnose(example)
    liq, plan = d["min_liquidity"], d["execution_plan"][0]
    assert "보충 이체를 실행한 뒤 판단" in liq["rule"] and "바닥나 보충할 수 없을 때가 위반" in liq["rule"]
    assert liq["cash_opening"] + liq["net_inflow"] + liq["moved_from_investments"] == pytest.approx(liq["cash_end"])
    assert liq["cash_end"] == pytest.approx(liq["required"]) == pytest.approx(2658.68, abs=0.005)
    assert liq["shortfall_vs_opening_cash"] == pytest.approx(liq["net_inflow"] + liq["moved_from_investments"])
    assert liq["net_inflow"] == pytest.approx(130.06, abs=0.01)
    assert "월말에 CMA로" in plan["text"] and f"순유입 {liq['net_inflow']:,.2f}만 원 포함" in plan["text"]


def test_verdict_after_refill_vs_without(example):
    """결과는 보충 이체 후 판정. 참고 열(보충 없이)은 이체를 전혀 하지 않을 때 — 예시 가구는 2026-11에 바로 깨짐."""
    from kcascade.scenarios import build_scenarios, outcome
    o = outcome(build_scenarios(example)["S1"])
    assert o["goals_met"] is True and "보충 이체 후" in o["verdict_basis"]
    assert o["goals_met_without_refill"] is False and o["first_violation_without_refill"] == "2026-11"
