"""엔진 A — 기본 가계 재무진단 (설계서 Ⅳ). AI 개입 전 고객의 재무상태."""
from __future__ import annotations

from . import months as M
from .balance_sheet import balance_sheet
from .cashflow import SimResult, simulate
from .education import plan as education_plan
from .model import Household
from .ratios import afpk_ratios, emergency_funds, fixed_expenses, ledger_check, savings_investment, total_spending


def cashflow_statement(row: dict) -> dict:
    """한 달 현금흐름표 (교재 59·61쪽): 수입 / 고정지출(대출이자 포함) / 변동지출 / 저축·투자(원금상환 포함) / 잉여."""
    spending = total_spending(row)
    saving = savings_investment(row)
    return {
        "month": row["month"],
        "income_net": row["income_net"],
        "income_gross": row["income_gross"],
        "fixed_expenses": fixed_expenses(row),
        "fixed_expenses_living": row["exp_fixed"],
        "debt_interest": row["debt_interest"],
        "care_net": row.get("extra_outflow", 0.0),
        "variable_expenses": row["exp_variable"],
        "total_spending": spending,
        "savings_investment": saving,
        "savings_contributions": row["contributions"],
        "debt_principal": row["debt_principal"],
        "surplus_before_savings": row["income_net"] - spending,
        "surplus_after_savings": row["income_net"] - spending - saving,
    }


LIQUIDITY_RULE = ("월말 현금성자산(CMA) ≥ 최소 유동성. 단, 부족하면 같은 달에 투자자산(예금·채권형)을 현금으로 옮기는 보충 이체를 "
                  "실행한 뒤 판단한다. 보충 이체는 재무설계 실행안의 일부다. 투자자산이 바닥나 보충할 수 없을 때가 위반이다 "
                  "(55세 이후에는 연금계좌에서도 보충)")


def min_liquidity_detail(hh: Household, row: dict, bs: dict) -> dict:
    """프로젝트 최소 유동성 (4차 1-2): 금액·계산식·필수지출 항목·현금 부족액·투자자산 → 현금 이동액.
    필수 생활비 항목은 그 달 활성 필수 지출을 다시 모아 엔진 행 값과 같은지 확인한다."""
    price = (1 + hh.assumptions.inflation) ** (M.year_of(row["m"]) - hh.price_base_year)
    enrolled = education_plan(hh).enrolled_months
    items = [{"id": e.id, "name": e.name, "monthly": e.monthly * (1.0 if e.nominal else price)}
             for e in hh.expenses if e.essential and e.active(row["m"]) and not e.replaced_by_care
             and (e.follows != "enrollment" or row["m"] in enrolled)]
    ess = row["exp_essential_living"]
    if abs(sum(i["monthly"] for i in items) - ess) > 1e-6:
        raise ValueError("필수 생활비 항목 합계가 엔진 값과 다름")
    months = hh.liquidity.essential_months
    pay = row["debt_payment"]
    req = row["min_liquidity"]
    cash = bs["asset_subtotals"]["cash_equivalent"]
    before_refill = row["cash_before_refill"]
    moved = row["refill_investments"]
    return {
        "month": row["month"], "months": months, "essential_living": ess, "debt_payment": pay,
        "required": req,
        "formula": f"{months} × (필수 생활비 {ess:,.2f} + 주담대 원리금 {pay:,.2f} = {ess + pay:,.2f}) = {req:,.2f}",
        "essential_items": items,
        "cash_opening": cash, "shortfall_vs_opening_cash": req - cash,
        "cash_before_refill": before_refill,
        "net_inflow": before_refill - cash,  # 그달 순현금유입 (이자 포함, 이체 전)
        "cash_end": row["cash_end"], "rule": LIQUIDITY_RULE,
        "moved_from_investments": moved,
        "basis": "프로젝트 자체 가정 (교재 비상예비자금지표와 분모·대상 자산이 다름 — outputs/report/liquidity_note.md)",
    }


def execution_plan(detail: dict) -> list[dict]:
    """재무설계 실행안 (금액은 엔진 값). 1번 = 최소 유동성 확보를 위한 투자자산 → CMA 이동."""
    return [{"no": 1, "month": detail["month"], "amount": detail["moved_from_investments"],
             "text": f"투자자산(예금·채권형) 중 {detail['moved_from_investments']:,.2f}만 원을 {detail['month']} 월말에 CMA로 "
                     f"옮겨 최소 유동성 확보 ({detail['month']} 순유입 {detail['net_inflow']:,.2f}만 원 포함)",
             "why": f"최소 유동성 {detail['required']:,.2f}만 원 대비 현금 {detail['cash_opening']:,.0f}만 원은 "
                    f"{detail['shortfall_vs_opening_cash']:,.2f}만 원 부족. 그달 수입·지출 후 현금 {detail['cash_before_refill']:,.2f}만 원 → "
                    f"부족분 {detail['moved_from_investments']:,.2f}만 원 이동"}]


def diagnose(hh: Household, sim: SimResult | None = None) -> dict:
    sim = sim or simulate(hh)
    bs = balance_sheet(hh)
    first = sim.rows[0]
    head_last = hh.persons["head"].last_work_month
    working = [r for r in sim.rows if r["m"] <= head_last]
    avg_capacity = sum(r["income_net"] - total_spending(r) for r in working) / len(working)
    s = sim.summary
    return {
        "as_of": M.fmt(hh.start),
        "balance_sheet": bs,
        "cashflow_statement": cashflow_statement(first),
        "ratios": afpk_ratios(first, bs),
        "ledger_check": ledger_check(first),
        "emergency_fund": emergency_funds(first, bs, hh.liquidity.essential_months),
        "min_liquidity": (liq := min_liquidity_detail(hh, first, bs)),
        "execution_plan": execution_plan(liq),
        "savings_capacity": {
            "first_month": first["income_net"] - total_spending(first),
            "avg_until_head_retirement": avg_capacity,
            "basis": "월 순수입 - 월 총지출 (저축·투자 및 대출 원금상환 전, 교재 59·61쪽 분류)",
        },
        "debt_burden": {
            "monthly_debt_payment": first["debt_payment"],
            "total_debts": bs["total_debts"],
            "debt_free_month": next((r["month"] for r in sim.rows if r["debt_balance"] <= 1e-6), None),
        },
        "education": {
            "tuition_total": s["tuition_total"],
            "edu_fund_shortfall_total": s["edu_fund_shortfall_total"],
            "first_edu_fund_shortfall_month": s["first_edu_fund_shortfall_month"],
            "education_ok": s["education_ok"],
        },
        "retirement": {
            "head_last_work_month": M.fmt(head_last),
            "spouse_last_work_month": M.fmt(hh.persons["spouse"].last_work_month),
            "nps_start": {p.owner: M.fmt(p.start_month) for p in hh.pensions},
            "due": s["retirement_due"],
            "target_financial_assets": s["retirement_target"],
            "projected_financial_assets": s["retirement_financial_assets"],
            "shortfall": s["retirement_shortfall"],
            "gap_period_ok": s["retirement_gap_period_ok"],
        },
        "liquidity": {
            "ok_all_months": s["liquidity_ok_all_months"],
            "first_violation_month": s["first_violation_month"],
            "first_drawdown_month": s["first_drawdown_month"],
        },
        "unconfirmed_inputs": hh.unconfirmed(),
    }
