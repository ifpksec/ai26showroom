"""AFPK 재무비율 7종 + 비상예비자금 두 기준.

정의는 docs/afpk_ratios.md (재무설계개론 제2장 제Ⅳ절 원문 대조본) 그대로.
분모가 0이면 값은 None.

월 총지출 = 고정지출 + 변동지출 (저축·투자 제외).
부채 상환은 이자/원금을 나눈다 (교재 59·61쪽, docs/afpk_ratios.md):
  - 대출이자 → 고정지출 (가계수지상태지표·비상예비자금지표 분모에 포함)
  - 원금상환 → 저축·투자액 (월 총지출에서 제외)
  - 부채상환비율(소비성·주거관련·총)의 분자 = 원리금 전체
"""
from __future__ import annotations


def _div(a: float, b: float) -> float | None:
    return None if b == 0 else a / b


def household_balance_ratio(total_spending: float, net_income: float) -> float | None:
    """가계수지상태지표 = 월 총지출 / 월 순수입. 가이드라인 100% 이하. (교재 64쪽)"""
    return _div(total_spending, net_income)


def emergency_fund_months(cash_equivalents: float, total_spending: float) -> float | None:
    """비상예비자금지표 = 현금성자산 / 월 총지출(고정+변동). 일반적으로 3~6개월. (교재 65쪽)"""
    return _div(cash_equivalents, total_spending)


def consumer_debt_ratio(consumer_debt_payment: float, net_income: float) -> float | None:
    """소비성부채비율 = 소비성부채상환액 / 월 순수입. 20% 이내. (교재 67쪽)"""
    return _div(consumer_debt_payment, net_income)


def housing_debt_service_ratio(housing_debt_payment: float, gross_income: float) -> float | None:
    """주거관련부채상환비율 = 주거관련부채상환액 / 월 총수입. 28% 이내. (교재 67쪽)"""
    return _div(housing_debt_payment, gross_income)


def total_debt_service_ratio(total_debt_payment: float, gross_income: float) -> float | None:
    """총부채상환비율 = 총부채상환액 / 월 총수입. 36% 이내. (교재 67쪽)"""
    return _div(total_debt_payment, gross_income)


def housing_debt_to_assets(housing_debt: float, total_assets: float) -> float | None:
    """주거관련부채부담률 = 주거관련부채 / 총자산. 30% 이내. (교재 67쪽)"""
    return _div(housing_debt, total_assets)


def total_debt_to_assets(total_debt: float, total_assets: float) -> float | None:
    """총부채부담률 = 총부채 / 총자산. 40% 이내. (교재 67쪽)"""
    return _div(total_debt, total_assets)


def project_min_liquidity(essential_living: float, essential_debt_payment: float, months: int = 6) -> float:
    """프로젝트 최소유동성 = 필수지출(필수 생활비 + 필수 부채상환 원리금) × months.
    법정·교재 기준이 아닌 설계서 v2.1의 자체 보수적 가정. 원금도 연체 없이 내야 하는 현금이므로 원리금 전체를 쓴다."""
    return months * (essential_living + essential_debt_payment)


def care_expense(row: dict) -> float:
    """돌봄비 고객 순부담(매월 정기 지출). 돌봄 시나리오에서만 0이 아니다. 흡수된 어머니 용돈은 생활비에서 이미 빠져 있다."""
    return row.get("extra_outflow", 0.0)


def fixed_expenses(row: dict) -> float:
    """고정지출 = 고정 생활비 + 대출이자 + 돌봄비 순부담(정기 지출). 원금상환은 포함하지 않는다. (교재 59쪽)
    2026-11-08 수정: 돌봄 시나리오의 현금흐름표·재무비율에서 돌봄비가 빠져 있던 오류를 바로잡음 (팀원 B 검산)."""
    return row["exp_fixed"] + row["debt_interest"] + care_expense(row)


def savings_investment(row: dict) -> float:
    """저축·투자액 = 저축·투자 이체 + 대출 원금상환. (교재 61쪽)"""
    return row["contributions"] + row["debt_principal"]


def total_spending(row: dict) -> float:
    """월 총지출 = 고정지출(대출이자 포함) + 변동지출. 저축·투자(원금상환 포함) 제외. (교재 59·64쪽)"""
    return fixed_expenses(row) + row["exp_variable"]


def _item(key, name, formula, num, den, value, guideline, ok, page):
    return {"key": key, "name": name, "formula": formula, "numerator": num, "denominator": den,
            "value": value, "guideline": guideline, "ok": ok, "page": page}


def afpk_ratios(row: dict, bs: dict) -> list[dict]:
    """한 달의 현금흐름 행(cashflow.simulate)과 재무상태표로 7개 비율 계산."""
    spending = total_spending(row)
    net_in, gross_in = row["income_net"], row["income_gross"]
    cash = bs["asset_subtotals"]["cash_equivalent"]
    housing_debt = bs["debt_subtotals"]["housing"]
    ta, td = bs["total_assets"], bs["total_debts"]

    def le(v, lim):
        return None if v is None else v <= lim

    v1 = household_balance_ratio(spending, net_in)
    v2 = emergency_fund_months(cash, spending)
    v3 = consumer_debt_ratio(row["debt_payment_consumer"], net_in)
    v4 = housing_debt_service_ratio(row["debt_payment_housing"], gross_in)
    v5 = total_debt_service_ratio(row["debt_payment"], gross_in)
    v6 = housing_debt_to_assets(housing_debt, ta)
    v7 = total_debt_to_assets(td, ta)
    items = [
        _item("household_balance", "가계수지상태지표", "월 총지출 / 월 순수입", spending, net_in, v1, "<= 100%", le(v1, 1.0), 64),
        _item("emergency_fund", "비상예비자금지표", "현금성자산 / 월 총지출", cash, spending, v2, "3~6개월", None if v2 is None else v2 >= 3, 65),
        _item("consumer_debt", "소비성부채비율", "소비성부채상환액 / 월 순수입", row["debt_payment_consumer"], net_in, v3, "<= 20%", le(v3, 0.20), 67),
        _item("housing_dsr", "주거관련부채상환비율", "주거관련부채상환액 / 월 총수입", row["debt_payment_housing"], gross_in, v4, "<= 28%", le(v4, 0.28), 67),
        _item("total_dsr", "총부채상환비율", "총부채상환액 / 월 총수입", row["debt_payment"], gross_in, v5, "<= 36%", le(v5, 0.36), 67),
        _item("housing_debt_assets", "주거관련부채부담률", "주거관련부채 / 총자산", housing_debt, ta, v6, "<= 30%", le(v6, 0.30), 67),
        _item("total_debt_assets", "총부채부담률", "총부채 / 총자산", td, ta, v7, "<= 40%", le(v7, 0.40), 67),
    ]
    comp = spending_components(row)
    for it in items[:2]:  # 월 총지출을 쓰는 두 지표에 분자·분모 구성 공개 (4차 1-3)
        it["spending_components"] = comp
    return items


def spending_components(row: dict) -> dict:
    """월 총지출 구성 (교재 59·61·64쪽): 고정지출(생활 + 대출이자) + 변동지출. 원금상환·저축은 제외."""
    fixed_living, interest, variable = row["exp_fixed"], row["debt_interest"], row["exp_variable"]
    total = fixed_living + interest + variable
    return {"fixed_living": fixed_living, "debt_interest": interest, "variable": variable, "total": total,
            "excluded_principal": row["debt_principal"], "excluded_savings": row["contributions"],
            "formula": f"고정지출 (생활 {fixed_living:,.2f} + 대출이자 {interest:,.2f} = {fixed_living + interest:,.2f}) "
                       f"+ 변동지출 {variable:,.2f} = {total:,.2f} — 원금상환 {row['debt_principal']:,.2f}·저축 "
                       f"{row['contributions']:,.2f} 제외 (교재 59·61·64쪽)"}


def ledger_check(row: dict) -> dict:
    """같은 달 현금흐름 원장 대조: 세후소득 − 월 총지출 − 원금 − 저축 = 순현금흐름 (교재 분류)
    ↔ 엔진 현금 잔액 변화 (월말 − 월초 − 현금 이자 − 투자·연금계좌 보충 + 등록금 현금 납부 − 교육자금 이전). 돌봄비는 총지출(고정지출)에 포함."""
    spending = total_spending(row)
    ledger = row["income_net"] - spending - row["debt_principal"] - row["contributions"]
    engine = (row["cash_end"] - row["cash_open"] - row["interest_cash"] - row["refill_investments"]
              - row["refill_pension_net"] + row["tuition_from_cash"] - row["edu_release"])
    return {"month": row["month"], "income_net": row["income_net"], "total_spending": spending,
            "debt_principal": row["debt_principal"], "savings": row["contributions"], "ledger_net_cashflow": ledger,
            "engine_cash_change": engine, "difference": ledger - engine, "ok": abs(ledger - engine) < 1e-6}


def emergency_funds(row: dict, bs: dict, months: int = 6) -> dict:
    """비상예비자금 두 기준을 모두 계산 (docs/afpk_ratios.md 구현 규칙)."""
    cash = bs["asset_subtotals"]["cash_equivalent"]
    spending = total_spending(row)
    afpk_months = emergency_fund_months(cash, spending)
    required = project_min_liquidity(row["exp_essential_living"], row["debt_payment"], months)
    return {
        "afpk": {"basis": "현금성자산 / (고정+변동 월지출, 대출이자 포함·원금 제외), 교재 59·65쪽", "cash_equivalents": cash,
                 "monthly_total_spending": spending, "months": afpk_months,
                 "band": None if afpk_months is None else ("부족" if afpk_months < 3 else "적정" if afpk_months <= 6 else "초과")},
        "project": {"basis": f"필수지출 {months}개월분 — 프로젝트 자체 가정 (법정·교재 기준 아님)",
                    "monthly_essential": row["exp_essential_living"] + row["debt_payment"],
                    "required": required, "cash_equivalents": cash, "gap": cash - required,
                    "ok": cash >= required},
    }
