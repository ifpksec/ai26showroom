"""월별 현금흐름 시뮬레이션 (엔진 A 기반, 엔진 B가 extra_outflow로 돌봄비를 얹는다).

월별 처리 순서 (모든 금액 만원):
 1. 기초잔액에 월 수익률 적용 (현금·교육자금·투자·연금계좌·퇴직연금)
 2. 퇴직연금: 재직 중 월 적립(회사 부담, 가계 현금 아님), 퇴직 다음 달 세후 금액을 본인 연금계좌로 이전
 3. 현금유입: 세후 근로소득(근로 마지막 달까지), 국민연금(지급개시월부터 — 그 전에는 0)
 4. 현금유출: 생활비(고정·변동), 부채 원리금, 추가유출(돌봄비 등), 저축·투자 이체
 5. 등록금: 교육 경로의 학기 목록대로 납부. 교육자금에서 먼저, 부족분은 현금에서.
    마지막 등록금 납부 후 남은 교육자금은 현금으로 이전. 재수 경로면 재수비용(변동지출), 대학 생활비는 재학 중인 달만
 6. 현금이 최소 유동성 미만이면 보충: 투자자산 → (인출 가능 연령 도달) 연금계좌 순서, 연금계좌는 인출세 반영.
    주택 등 사용자산은 절대 보충 재원으로 쓰지 않는다.
 7. 월말 현금 >= 최소 유동성 인지 매월 확인 (종료 시점만 보지 않음)

부부 모두 은퇴한 다음 달부터 소비지출·보험료(retirement_living.covers)를 '부부 적정 노후생활비'(2024 가격, 물가 환산)로 대체.
DB형 퇴직금은 퇴직 다음 달 일시금(퇴직 직전 3개월 평균 세전 월급 × 근속연수), 세후 금액을 본인 연금계좌로.
연 1회 지출(재산세·자동차세)은 발생 월에만, 일회성 지출(자동차 교체)은 명목 금액. 어머니 용돈은 돌봄 기간에 돌봄 순부담으로 흡수.

급여·생활비·등록금은 기준연도 대비 매년 1월에 단계적으로 오른다.
"""
from __future__ import annotations

from dataclasses import dataclass
from typing import Callable, Mapping

from . import months as M
from .loan import schedule
from .longterm import available_assets, required_pv
from .education import plan as education_plan
from .model import Household

EPS = 1e-6


def tuition_schedule(hh: Household) -> dict[int, float]:
    """등록금 납부월 -> 금액. 교육 경로의 학기 목록 기준 (kcascade/education.py)."""
    return education_plan(hh).tuition(hh)


@dataclass
class SimResult:
    rows: list[dict]
    summary: dict

    def row(self, m: int) -> dict:
        return self.rows[m - self.rows[0]["m"]]

    def to_dataframe(self):
        import pandas as pd
        return pd.DataFrame(self.rows)


def _extra_fn(extra: Callable[[int], float] | Mapping[int, float] | None) -> Callable[[int], float]:
    if extra is None:
        return lambda m: 0.0
    if callable(extra):
        return extra
    return lambda m: float(extra.get(m, 0.0))


def db_lump_sum_gross(hh: Household, owner: str) -> tuple[float, int]:
    """DB형 퇴직금(세전) = 퇴직 직전 3개월 평균 세전 월급 × 근속연수(근속월/12). (금액, 근속월)
    근로시간 단축 기간은 평균임금 산정에서 뺀다(기본, needs_confirmation) — db_include_adjusted_wage면 포함."""
    rb = next(b for b in hh.retirement_benefits if b.owner == owner)
    last = hh.persons[owner].last_work_month
    sal = next(s for s in hh.salaries if s.owner == owner)
    adj = (lambda mm: hh.work_ratio(owner, mm)) if hh.db_include_adjusted_wage else (lambda mm: 1.0)
    avg3 = sum(sal.gross_monthly * (1 + sal.annual_growth) ** (M.year_of(mm) - hh.price_base_year) * adj(mm)
               for mm in range(last - 2, last + 1)) / 3
    service_months = last - rb.service_start + 1
    return avg3 * service_months / 12, service_months


def retirement_living_monthly(hh: Household, m: int) -> float:
    rl = hh.assumptions.retirement_living
    return rl["monthly"] * (1 + hh.assumptions.inflation) ** (M.year_of(m) - rl["price_year"])


def simulate(hh: Household, extra_outflow: Callable[[int], float] | Mapping[int, float] | None = None) -> SimResult:
    """extra_outflow 에 care_active(m) 속성이 있으면 그 달에는 replaced_by_care 지출(어머니 용돈)을 빼고
    돌봄 순부담으로 대체한다 (care.net_path, stress.constant_path 가 붙인다)."""
    extra = _extra_fn(extra_outflow)
    care_active = getattr(extra_outflow, "care_active", None)
    asm = hh.assumptions
    infl = asm.inflation
    persons = hh.persons

    fin = [a for a in hh.assets if a.category != "use"]
    bal = {a.id: float(a.balance) for a in fin}
    rate = {a.id: M.monthly_rate(asm.returns[a.return_class]) for a in fin}
    rb_accounts = [a for a in fin if a.type == "retirement_benefit"]
    pension_accounts = [a for a in fin if a.category == "retirement" and a.type != "retirement_benefit"]
    pension_of = {a.owner: a.id for a in pension_accounts}

    loan_rows = {d.id: {r.month: r for r in schedule(d, hh.start)} for d in hh.debts}
    debt_type = {d.id: d.type for d in hh.debts}
    debt_bal = {d.id: float(d.balance) for d in hh.debts}

    edu = education_plan(hh)
    tuition = edu.tuition(hh)
    last_tuition = max(tuition) if tuition else None
    enrolled = edu.enrolled_months

    retired_from = hh.both_retired_month
    rl = asm.retirement_living
    covered = set(rl["covers"]) if rl else set()
    db_due: dict[int, list[str]] = {}  # 퇴직 다음 달 → 퇴직자들 (부부가 같은 달 퇴직하면 둘 다, E11)
    for b in hh.retirement_benefits:
        db_due.setdefault(persons[b.owner].last_work_month + 1, []).append(b.owner)
    rows: list[dict] = []
    for m in M.span(hh.start, hh.end):
        yrs = M.year_of(m) - hh.price_base_year
        price = (1 + infl) ** yrs
        retired = rl is not None and retired_from is not None and m >= retired_from
        cash_open = bal["cash"]
        r: dict = {"m": m, "month": M.fmt(m), "cash_open": cash_open}

        # 1. 수익
        gains = {}
        for aid in bal:
            gains[aid] = max(bal[aid], 0.0) * rate[aid]
            bal[aid] += gains[aid]
        r["interest_cash"] = gains["cash"]
        r["investment_return"] = sum(v for k, v in gains.items() if k != "cash")

        # 2. 퇴직연금 적립·이전
        rb_tax = 0.0
        for a in rb_accounts:
            last = persons[a.owner].last_work_month
            if m <= last:
                bal[a.id] += a.monthly_accrual
            elif m == last + 1 and bal[a.id] > 0:
                gross = bal[a.id]
                tax = gross * asm.retirement_benefit_tax_rate
                bal[pension_of.get(a.owner, "investments")] += gross - tax
                bal[a.id] = 0.0
                rb_tax += tax
        db_gross = 0.0
        for owner in db_due.get(m, ()):  # DB형 퇴직금: 퇴직 다음 달 일시금, 세후 금액을 본인 연금계좌로 (외부 유입)
            gross, _ = db_lump_sum_gross(hh, owner)
            tax = gross * asm.retirement_benefit_tax_rate
            bal[pension_of.get(owner, "investments")] += gross - tax
            db_gross += gross
            rb_tax += tax
        r["db_lump_sum_gross"] = db_gross
        r["retirement_benefit_tax"] = rb_tax

        # 3. 유입
        net_in = gross_in = 0.0
        for s in hh.salaries:
            last = persons[s.owner].last_work_month
            on = last is None or m <= last
            g = (1 + s.annual_growth) ** yrs * hh.work_ratio(s.owner, m) if on else 0.0
            r[s.id] = s.net_monthly * g
            net_in += s.net_monthly * g
            gross_in += s.gross_monthly * g
        for p in hh.pensions:
            amt = 0.0
            if m >= p.start_month:
                amt = p.monthly_at_start * (1 + infl) ** (M.year_of(m) - M.year_of(p.start_month))
            r[p.id] = amt
            net_in += amt
            gross_in += amt  # 국민연금 세전·세후 차이는 무시 (가정)
        r["income_net"] = net_in
        r["income_gross"] = gross_in

        # 4. 유출
        fixed = variable = essential = absorbed = 0.0
        basis = 0.0  # 2041 이후 장기계산용 월 생활비 기준 (연 1회 지출은 월 환산, 일회성·용돈 제외)
        for e in hh.expenses:
            if retired and e.category in covered:
                continue  # 부부 은퇴 후에는 노후생활비 기준으로 대체
            enrolled_ok = e.follows != "enrollment" or m in enrolled
            in_window = (e.start is None or m >= e.start) and (e.end is None or m <= e.end)
            if e.post_2041 and e.category != "one_time" and in_window and enrolled_ok:
                basis += e.monthly_equivalent * price
            if not (e.active(m) and enrolled_ok):
                continue
            amt = e.monthly * (1.0 if e.nominal else price)
            if e.replaced_by_care and care_active is not None and care_active(m):
                absorbed += amt  # 돌봄 순부담으로 흡수 (증분 충격 과대계상 방지)
                continue
            if e.kind == "fixed":
                fixed += amt
            else:
                variable += amt
            if e.essential:
                essential += amt
        if retired:
            living = retirement_living_monthly(hh, m)
            variable += living
            essential += living
            basis += living
        r["retirement_living"] = retirement_living_monthly(hh, m) if retired else 0.0
        r["allowance_absorbed_by_care"] = absorbed
        r["exp_living_basis"] = basis
        retake = edu.retake_monthly * price if m in edu.retake_months else 0.0  # 재수비용 (변동지출, 비필수)
        variable += retake
        r["retake_cost"] = retake
        r["exp_fixed"] = fixed
        r["exp_variable"] = variable
        r["exp_living"] = fixed + variable
        r["exp_essential_living"] = essential

        debt_pay = debt_int = 0.0
        by_type = {"housing": 0.0, "consumer": 0.0, "other": 0.0}
        for did, sched in loan_rows.items():
            lr = sched.get(m)
            if lr is not None:
                debt_pay += lr.payment
                debt_int += lr.interest
                by_type[debt_type[did]] += lr.payment
                debt_bal[did] = lr.balance_end
        r["debt_payment"] = debt_pay
        r["debt_interest"] = debt_int
        r["debt_principal"] = debt_pay - debt_int
        r["debt_payment_housing"] = by_type["housing"]
        r["debt_payment_consumer"] = by_type["consumer"]
        r["debt_balance"] = sum(debt_bal.values())

        r["extra_outflow"] = ext = float(extra(m))

        contrib = 0.0
        for sp in hh.savings:
            if hh.start <= m <= sp.end_month(persons, last_tuition):
                bal[sp.to] += sp.monthly
                contrib += sp.monthly
        r["contributions"] = contrib

        # 5. 등록금
        due = tuition.get(m, 0.0)
        from_edu = min(due, max(bal["edu_fund"], 0.0))
        bal["edu_fund"] -= from_edu
        r["tuition_due"] = due
        r["tuition_from_edu"] = from_edu
        r["tuition_from_cash"] = due - from_edu  # = 해당 학기 교육자금 부족액
        release = 0.0
        if last_tuition is not None and m >= last_tuition and bal["edu_fund"] > 0:
            release = bal["edu_fund"]
            bal["edu_fund"] = 0.0
        r["edu_release"] = release

        bal["cash"] += (net_in - fixed - variable - debt_pay - ext - contrib
                        - r["tuition_from_cash"] + release)

        # 6. 최소 유동성 보충
        min_liq = hh.liquidity.override_amount
        if min_liq is None:
            min_liq = hh.liquidity.essential_months * (essential + debt_pay
                                                       + (ext if getattr(hh.liquidity, "include_care", False) else 0.0))
        r["min_liquidity"] = min_liq

        refill_inv = refill_pen_net = refill_pen_tax = 0.0
        r["cash_before_refill"] = bal["cash"]  # 보충 이체 전 월말 현금 (판정은 이체 후)
        need = (min_liq - bal["cash"]) if hh.refill_enabled else 0.0  # refill_enabled=False: 참고용 '보충 없음' 판정
        if need > EPS:
            take = min(need, max(bal["investments"], 0.0))
            bal["investments"] -= take
            refill_inv = take
            need -= take
        for a in pension_accounts:
            if need <= EPS:
                break
            if m < persons[a.owner].age_month(asm.pension_access_age):
                continue
            t = asm.pension_withdrawal_tax_rate
            gross = min(need / (1 - t), max(bal[a.id], 0.0))
            bal[a.id] -= gross
            refill_pen_net += gross * (1 - t)
            refill_pen_tax += gross * t
            need -= gross * (1 - t)
        bal["cash"] += refill_inv + refill_pen_net
        r["refill_investments"] = refill_inv
        r["refill_pension_net"] = refill_pen_net
        r["pension_withdrawal_tax"] = refill_pen_tax

        # 7. 판정
        r["cash_end"] = bal["cash"]
        for aid in bal:
            if aid != "cash":
                r[f"{aid}_end"] = bal[aid]
        r["liquidity_ok"] = bal["cash"] >= min_liq - EPS
        r["net_cashflow"] = net_in - fixed - variable - debt_pay - ext  # 저축·등록금 전 월 잉여
        r["financial_assets_ex_edu"] = sum(v for k, v in bal.items() if k != "edu_fund")
        rows.append(r)

    return SimResult(rows, _summarize(hh, rows, tuition))


def retirement_target(hh: Household, due_row: dict) -> float:
    """은퇴목표 = 고정 입력값이 있으면 그 값, 없으면 due 시점 생활비 기준 배우자 N세까지 장기 필요액 PV.
    돌봄 시나리오와 무관한 기준선 목표 (2041 이후 돌봄비는 장기 보조계산에서 따로 본다)."""
    if hh.retirement.target_financial_assets is not None:
        return hh.retirement.target_financial_assets
    # 연금이 생활비보다 많아 부족액 현재가치가 음수면 목표 금액은 0 (원값은 summary.retirement_need_pv_raw)
    return max(0.0, required_pv(hh, due_row["m"], due_row["exp_living_basis"], hh.retirement.target_spouse_age))


def _summarize(hh: Household, rows: list[dict], tuition: dict[int, float]) -> dict:
    first_violation = next((r["month"] for r in rows if not r["liquidity_ok"]), None)
    tuition_rows = [r for r in rows if r["tuition_due"] > 0]
    edu_gap_rows = [r for r in tuition_rows if r["tuition_from_cash"] > EPS]
    due_row = next((r for r in rows if r["m"] == hh.retirement.due), rows[-1])
    ret_assets = available_assets(hh, due_row)
    target = retirement_target(hh, due_row)
    head_last = hh.persons["head"].last_work_month
    gap_rows = [r for r in rows if r["m"] > head_last]
    first_drawdown = next((r["month"] for r in rows if r["refill_investments"] + r["refill_pension_net"] > EPS), None)
    return {
        "start": rows[0]["month"],
        "end": rows[-1]["month"],
        "first_violation_month": first_violation,
        "liquidity_ok_all_months": first_violation is None,
        "min_cash_headroom": min(r["cash_end"] - r["min_liquidity"] for r in rows),
        "first_drawdown_month": first_drawdown,
        "tuition_total": sum(tuition.values()),
        "tuition_paid_in_sim": sum(r["tuition_due"] for r in tuition_rows),
        "edu_fund_shortfall_total": sum(r["tuition_from_cash"] for r in tuition_rows),
        "first_edu_fund_shortfall_month": edu_gap_rows[0]["month"] if edu_gap_rows else None,
        "education_ok": all(r["liquidity_ok"] for r in tuition_rows),  # 기간 안 납부월 기준
        "tuition_payments_outside_sim": len(tuition) - len(tuition_rows),
        "retirement_due": due_row["month"],
        "retirement_financial_assets": ret_assets,
        "retirement_target": target,
        "retirement_need_pv_raw": (None if hh.retirement.target_financial_assets is not None else
                                   required_pv(hh, due_row["m"], due_row["exp_living_basis"],
                                               hh.retirement.target_spouse_age)),
        "retirement_target_basis": ("고정 입력값" if hh.retirement.target_financial_assets is not None else
                                    f"배우자 {hh.retirement.target_spouse_age}세까지 장기 부족액 현재가치 (돌봄비 제외)"),
        "retirement_shortfall": max(0.0, target - ret_assets),
        "retirement_gap_period_ok": all(r["liquidity_ok"] for r in gap_rows),
        "end_cash": rows[-1]["cash_end"],
        "end_financial_assets_ex_edu": rows[-1]["financial_assets_ex_edu"],
    }
