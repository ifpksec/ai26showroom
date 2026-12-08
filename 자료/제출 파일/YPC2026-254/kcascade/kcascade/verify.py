"""독립 검증기 — 설계서 Ⅶ-1 체크리스트 자동 검증.

엔진이 계산한 결과를 엔진 함수에 기대지 않고 다시 계산해 대조한다.
상환 스케줄·등록금 일정·국민연금 개시월·최소유동성·자산 보존·은퇴목표 현재가치·목표 판정은 이 파일 안의
별도 식으로 다시 구한다. 엔진에서 가져오는 것은 시뮬레이션 결과 행(rows)과 입력 데이터뿐이다.

체크 ID (설계서 Ⅶ-1 순서):
 K01 자산 합계 = 부채 + 순자산            K08 미확정 분담액의 확정값 사용 금지
 K02 현금유입·유출의 월별 일치            K09 재가·시설급여 이용 적격성
 K03 월·연 단위 및 지급시점 일관성         K10 모든 월의 최소 유동성 유지 여부
 K04 주담대 상환액 반영                   K11 대안별 필수 재무목표 충족 여부 (재계산 대조)
 K05 자산 인출·현금 이동 중복 계산 여부    K12 AI 설명과 계산 결과의 금액 일치 (explain.check_amounts)
 K06 국민연금 지급개시 이전 연금수입 금지   K13 주택(비유동자산) 미사용
 K07 교육자금 지급 시점 일치               K14 임계점 경계 (C 충족, C+1 불충족) 재확인
 K15 간병퇴직(S8): 퇴직 후 근로소득 0, 퇴직자 DB 일시금 1회, 국민연금 재계산값 < 정년 근무 기준 (해당 가구만)
"""
from __future__ import annotations

from typing import Callable

from .model import Household

EPS = 1e-6


def _ym_year(m: int) -> int:
    return m // 12


def _mrate(annual: float) -> float:
    return (1 + annual) ** (1 / 12) - 1


def _check(cid: str, name: str, passed: bool, detail: str = "", failures: list | None = None) -> dict:
    return {"id": cid, "name": name, "passed": bool(passed), "detail": detail, "failures": (failures or [])[:10]}


# ---------- 독립 재계산 ----------

def indep_nps_start(hh: Household, owner: str) -> int:
    p = hh.persons[owner]
    by = _ym_year(p.birth_month)
    age = next(r["age"] for r in hh.policy["nps_normal_pension_age"].value
               if r["birth_year_from"] <= by <= r["birth_year_to"])
    return p.birth_month + 12 * age + int(hh.policy["nps_payment_start_offset_months"].value)


def indep_tuition(hh: Household) -> dict[int, float]:
    """교육 경로(재수 지연·군 휴학)를 반영한 등록금 일정을 엔진(education.py)과 별도로 다시 만든다."""
    eg = hh.education
    retake = eg.path in ("retake", "retake_military")
    military = eg.path in ("military", "retake_military")
    per_year = len(eg.payment_months)
    span = 12 // per_year
    leave_after = eg.military["leave_after_semesters"] if military else None
    leave_len = int(hh.policy["military_service_months"].value) if military else 0
    out, k, resume = {}, 0, None
    year = eg.first_academic_year + (eg.retake["delay_years"] if retake else 0)
    while k < eg.semesters:
        for pm in sorted(eg.payment_months):
            if k == eg.semesters:
                break
            pay = year * 12 + pm - 1
            if resume is not None and pay + 1 < resume:
                continue
            gross = eg.annual_tuition_base * (1 + hh.assumptions.tuition_growth) ** (year - hh.price_base_year)
            out[pay] = max(0.0, (gross - eg.scholarship_annual) / per_year)
            k += 1
            if leave_after and k == leave_after and resume is None:
                resume = pay + 1 + span + leave_len
        year += 1
    return out


def indep_loan_payments(hh: Household) -> tuple[dict[int, float], dict[int, float]]:
    """월 → 총 상환액, 월 → 총 잔액 (원리금균등, 마지막 회차 잔액 정리)."""
    pay: dict[int, float] = {}
    bal_by_m: dict[int, float] = {}
    for d in hh.debts:
        r = d.annual_rate / 12
        n = d.remaining_months
        p = d.balance / n if r == 0 else d.balance * r / (1 - (1 + r) ** -n)
        bal = d.balance
        for i in range(n):
            m = hh.start + i
            interest = bal * r
            principal = bal if i == n - 1 else p - interest
            bal -= principal
            pay[m] = pay.get(m, 0.0) + interest + principal
            bal_by_m[m] = bal_by_m.get(m, 0.0) + bal
    return pay, bal_by_m


def indep_db_lump_sums(hh: Household) -> dict[int, float]:
    """DB형 퇴직금 (세전): 퇴직 다음 달 = 퇴직 전 3개월 평균 세전 월급 × (근속월 / 12)."""
    out = {}
    for b in hh.retirement_benefits:
        last = hh.persons[b.owner].last_work_month
        sal = next(x for x in hh.salaries if x.owner == b.owner)
        months = [last - 2, last - 1, last]
        avg = sum(sal.gross_monthly * (1 + sal.annual_growth) ** (_ym_year(mm) - hh.price_base_year) for mm in months) / 3
        out[last + 1] = out.get(last + 1, 0.0) + avg * (last - b.service_start + 1) / 12
    return out


def indep_nps_monthly_2026(hh: Household, p, last: int | None = None) -> float | None:
    """공단 산식을 검증기 안에서 입력값(가입 시작월·B 비율·A값)만으로 다시 계산 (산식 연금만).
    last: 가입 마지막 달 (기본 = 근로 마지막 달)."""
    if p.join_month is None:
        return None
    a = hh.policy["nps_A_value_2026"].value
    last = hh.persons[p.owner].last_work_month if last is None else last
    alphas, cut = [], 0.0
    for m in range(p.join_month, last + 1):
        ratio = 1.0
        for who, s, e, r in hh.work_adjustments:  # 근로 조정 입력을 직접 읽음 (무급 = 납부예외, 단축 = B 감소)
            if who == p.owner and s <= m <= e:
                ratio *= r
        if ratio == 0:
            continue
        y = _ym_year(m)
        alphas.append(1.8 if y <= 2007 else 1.5 if y == 2008 else (1.5 - 0.015 * (y - 2008)) if y <= 2025 else 1.29)
        cut += 1 - ratio
    total = len(alphas)
    b = p.b_ratio * (1 - cut / total)
    return sum(alphas) / total * a * (1 + b) * (1 + 0.05 * max(0, total - 240) / 12) / 12


def indep_min_liquidity(hh: Household, row: dict) -> float:
    if hh.liquidity.override_amount is not None:
        return hh.liquidity.override_amount
    return hh.liquidity.essential_months * (row["exp_essential_living"] + row["debt_payment"])


def indep_available(hh: Household, row: dict) -> float:
    t = hh.assumptions.pension_withdrawal_tax_rate
    total = 0.0
    for a in hh.assets:
        if a.category == "use" or a.earmark == "education":
            continue
        bal = row["cash_end"] if a.id == "cash" else row.get(f"{a.id}_end", 0.0)
        total += bal * (1 - t) if a.category == "retirement" else bal
    return total


def indep_retirement_target(hh: Household, due_row: dict) -> float:
    if hh.retirement.target_financial_assets is not None:
        return hh.retirement.target_financial_assets
    asm = hh.assumptions
    r = _mrate(asm.post_2041_return)
    base = due_row["m"]
    end = hh.persons["spouse"].birth_month + 12 * hh.retirement.target_spouse_age
    starts = {p.owner: (indep_nps_start(hh, p.owner), p.monthly_at_start) for p in hh.pensions}
    pv = 0.0
    for k, m in enumerate(range(base + 1, end + 1), start=1):
        living = due_row["exp_living_basis"] * (1 + asm.inflation) ** (_ym_year(m) - _ym_year(base))
        nps = sum(amt * (1 + asm.inflation) ** (_ym_year(m) - _ym_year(s)) for s, amt in starts.values() if m >= s)
        pv += (living - nps) / (1 + r) ** k
    return max(0.0, pv)


def indep_goals(hh: Household, rows: list[dict]) -> dict:
    liq = all(r["cash_end"] >= indep_min_liquidity(hh, r) - EPS for r in rows)
    tuition = indep_tuition(hh)
    edu = all(r["cash_end"] >= indep_min_liquidity(hh, r) - EPS for r in rows if r["m"] in tuition)
    due = next((r for r in rows if r["m"] == hh.retirement.due), rows[-1])
    ret = indep_available(hh, due) >= indep_retirement_target(hh, due) - EPS
    return {"liquidity_ok": liq, "education_ok": edu, "retirement_ok": ret, "goals_met": liq and edu and ret}


# ---------- 체크 ----------

def k01_balance_sheet(hh: Household, bs: dict) -> dict:
    ta = sum(a.balance for a in hh.assets)
    td = sum(d.balance for d in hh.debts)
    fails = []
    if abs(bs["total_assets"] - ta) > EPS:
        fails.append(f"총자산 {bs['total_assets']} ≠ 입력 합계 {ta}")
    if abs(bs["total_debts"] - td) > EPS:
        fails.append(f"총부채 {bs['total_debts']} ≠ 입력 합계 {td}")
    if abs(bs["total_assets"] - (bs["total_debts"] + bs["net_worth"])) > EPS:
        fails.append("자산 ≠ 부채 + 순자산")
    return _check("K01", "자산 합계 = 부채 + 순자산", not fails, f"자산 {ta:,.0f} = 부채 {td:,.0f} + 순자산 {ta - td:,.0f}", fails)


def k02_cash_identity(rows: list[dict]) -> dict:
    """월말 현금 = 유입 − 유출, 그리고 월 순수입 = 근로소득(세후) + 국민연금 (합계에 숨은 유입 방지)."""
    fails = []
    prev = None
    parts = [k for k in rows[0] if k.startswith(("salary_", "nps_"))]
    for r in rows:
        inc = sum(r[k] for k in parts)
        if abs(r["income_net"] - inc) > 1e-6:
            fails.append(f"{r['month']}: 월 순수입 {r['income_net']:.4f} ≠ 근로소득+국민연금 {inc:.4f}")
        exp = (r["cash_open"] + r["interest_cash"] + r["income_net"] - r["exp_fixed"] - r["exp_variable"]
               - r["debt_payment"] - r["extra_outflow"] - r["contributions"] - r["tuition_from_cash"]
               + r["edu_release"] + r["refill_investments"] + r["refill_pension_net"])
        if abs(r["cash_end"] - exp) > 1e-6:
            fails.append(f"{r['month']}: 월말 현금 {r['cash_end']:.4f} ≠ 유입−유출 {exp:.4f}")
        if prev is not None and abs(r["cash_open"] - prev) > 1e-9:
            fails.append(f"{r['month']}: 월초 현금이 전월 월말과 다름")
        prev = r["cash_end"]
    return _check("K02", "현금유입과 유출의 월별 일치", not fails, f"{len(rows)}개월 대조", fails)


def k03_units_timing(hh: Household, rows: list[dict]) -> dict:
    fails = []
    for a, b in zip(rows, rows[1:]):
        if b["m"] != a["m"] + 1:
            fails.append(f"{b['month']}: 월이 연속되지 않음")
    pay_months = set(hh.education.payment_months)
    for r in rows:
        if r["income_gross"] + EPS < r["income_net"]:
            fails.append(f"{r['month']}: 세전 수입 < 세후 수입")
        if r["tuition_due"] > 0 and (r["m"] % 12 + 1) not in pay_months:
            fails.append(f"{r['month']}: 납부월이 아닌 달에 등록금")
        for s in hh.salaries:
            last = hh.persons[s.owner].last_work_month
            if last is not None and r["m"] > last and r[s.id] != 0:
                fails.append(f"{r['month']}: {s.id} 근로 종료 후 급여")
            if (last is None or r["m"] <= last) and r[s.id] <= 0 and hh.work_ratio(s.owner, r["m"]) > 0:
                fails.append(f"{r['month']}: {s.id} 근로 중 급여 0 (무급 휴직으로 선언된 달 아님)")
    return _check("K03", "월·연 단위 및 지급시점 일관성", not fails, "연속 월, 세전≥세후, 급여 기간, 등록금 납부월", fails)


def k04_mortgage(hh: Household, rows: list[dict]) -> dict:
    pay, bal = indep_loan_payments(hh)
    fails = []
    for r in rows:
        exp = pay.get(r["m"], 0.0)
        if abs(r["debt_payment"] - exp) > 1e-6:
            fails.append(f"{r['month']}: 상환액 {r['debt_payment']:.4f} ≠ 독립 계산 {exp:.4f}")
        if r["m"] in bal and abs(r["debt_balance"] - bal[r["m"]]) > 1e-6:
            fails.append(f"{r['month']}: 잔액 불일치")
    total_principal = sum(d.balance for d in hh.debts)
    paid_principal = sum(r["debt_principal"] for r in rows)
    in_sim = all(hh.start + d.remaining_months - 1 <= hh.end for d in hh.debts)
    if in_sim and abs(paid_principal - total_principal) > 1e-6:
        fails.append(f"상환 원금 합 {paid_principal:.4f} ≠ 대출 원금 {total_principal}")
    return _check("K04", "주담대 상환액 반영", not fails, f"원금 {total_principal:,.0f} 상환 일정 대조", fails)


def k05_conservation(hh: Household, rows: list[dict]) -> dict:
    """금융자산 총액 변화 = 외부 유입·유출만. 계좌 간 이동(적립·보충·교육자금 해제·퇴직연금 이전)은 0이어야 한다."""
    fin = [a for a in hh.assets if a.category != "use"]
    rb = [a for a in fin if a.type == "retirement_benefit"]

    def total(r):
        return r["cash_end"] + sum(r.get(f"{a.id}_end", 0.0) for a in fin if a.id != "cash")

    prev = sum(a.balance for a in fin)
    db_by_month = indep_db_lump_sums(hh)
    fails = []
    for r in rows:
        accrual = sum(a.monthly_accrual for a in rb if r["m"] <= hh.persons[a.owner].last_work_month)
        db = db_by_month.get(r["m"], 0.0)
        if abs(r.get("db_lump_sum_gross", 0.0) - db) > 1e-6:
            fails.append(f"{r['month']}: DB 퇴직금 {r.get('db_lump_sum_gross', 0.0):.4f} ≠ 독립 계산 {db:.4f}")
        external = (r["income_net"] - r["exp_fixed"] - r["exp_variable"] - r["debt_payment"] - r["extra_outflow"]
                    - r["tuition_due"] + r["interest_cash"] + r["investment_return"] + accrual + db
                    - r["retirement_benefit_tax"] - r["pension_withdrawal_tax"])
        now = total(r)
        if abs((now - prev) - external) > 1e-6:
            fails.append(f"{r['month']}: 금융자산 변화 {now - prev:.4f} ≠ 외부 흐름 {external:.4f}")
        prev = now
    return _check("K05", "자산 인출·현금 이동의 중복 계산 여부", not fails, "계좌 간 이동 순합 0", fails)


def k06_nps(hh: Household, rows: list[dict]) -> dict:
    fails = []
    for p in hh.pensions:
        s = indep_nps_start(hh, p.owner)
        if p.start_month != s:
            fails.append(f"{p.id}: 엔진 개시월 ≠ 독립 계산")
        base = indep_nps_monthly_2026(hh, p)
        if base is not None:
            exp_start = base * (1 + hh.assumptions.inflation) ** (_ym_year(s) - hh.price_base_year)
            if abs(p.monthly_at_start - exp_start) > 1e-6:
                fails.append(f"{p.id}: 개시 월액 {p.monthly_at_start:.4f} ≠ 독립 산식 {exp_start:.4f}")
        for r in rows:
            if r["m"] < s and r[p.id] != 0:
                fails.append(f"{r['month']}: {p.id} 개시 전 유입 {r[p.id]}")
            if r["m"] >= s and r[p.id] <= 0:
                fails.append(f"{r['month']}: {p.id} 개시 후 유입 0")
    return _check("K06", "국민연금 지급개시 이전 연금수입 반영 금지", not fails,
                  ", ".join(f"{p.owner} {indep_nps_start(hh, p.owner) // 12}-{indep_nps_start(hh, p.owner) % 12 + 1:02d}"
                            for p in hh.pensions), fails)


def k07_tuition(hh: Household, rows: list[dict]) -> dict:
    sched = indep_tuition(hh)
    fails = []
    for r in rows:
        exp = sched.get(r["m"], 0.0)
        if abs(r["tuition_due"] - exp) > 1e-6:
            fails.append(f"{r['month']}: 등록금 {r['tuition_due']:.4f} ≠ 일정 {exp:.4f}")
    return _check("K07", "교육자금 지급 시점 일치", not fails, f"{len(sched)}학기 일정 대조", fails)


def k08_contributions(hh: Household, sc, breakdown_fn: Callable, rows: list[dict] | None = None) -> dict:
    """분담액은 confirmed 이거나 사람 승인 assumed 일 때만 반영 — 규칙을 여기서 직접 다시 적용.
    rows를 주면 현금흐름에 실제로 들어간 순돌봄비(extra_outflow)도 '총부담 − 허용 분담'과 대조한다."""
    if sc is None:
        return _check("K08", "미확정 분담액의 확정값 사용 금지", True, "돌봄 시나리오 없음")
    fails = []
    for i in range(max(0, sc.duration or (hh.end - sc.start + 1))):
        m = sc.start + i
        if m > hh.end:
            break
        b = breakdown_fn(hh, sc, m)
        allowed = 0.0
        for c in sc.contributions:
            active = (c.start is None or m >= c.start) and (c.end is None or m <= c.end)
            ok = c.monthly is not None and c.status in ("confirmed", "assumed") and c.approved  # 입력 승인 필수 (4차 3-1)
            if ok and active:
                allowed += c.monthly
            elif b.get(c.id, 0.0) != 0:
                fails.append(f"{b['month']}: {c.id}({c.status}) 분담액이 계산에 들어감")
        if abs(b["contributions_used"] - allowed) > EPS:
            fails.append(f"{b['month']}: 반영 분담 {b['contributions_used']} ≠ 허용 {allowed}")
        row = next((r for r in rows or () if r["m"] == m), None)
        if row is not None and abs(row["extra_outflow"] - max(0.0, b["gross_burden"] - allowed)) > EPS:
            fails.append(f"{b['month']}: 현금흐름 순부담 {row['extra_outflow']:.4f} ≠ 총부담 − 허용 분담 "
                         f"{max(0.0, b['gross_burden'] - allowed):.4f}")
    return _check("K08", "미확정 분담액의 확정값 사용 금지", not fails,
                  ", ".join(f"{c.id}:{c.status}{'(승인)' if c.approved else ''}" for c in sc.contributions), fails)


def k09_eligibility(hh: Household, sc) -> dict:
    if sc is None or sc.mode != "facility":
        return _check("K09", "재가·시설급여 이용 적격성 확인", True, "시설 시나리오 아님 (재가는 1~5등급 이용 가능)")
    ok = sc.grade in hh.policy["ltc_facility_eligible_grades"].value
    return _check("K09", "재가·시설급여 이용 적격성 확인", ok, f"{sc.grade}등급 시설급여",
                  [] if ok else [f"{sc.grade}등급은 시설급여 별도 인정 필요"])


def k10_liquidity(hh: Household, rows: list[dict], summary: dict) -> dict:
    fails = []
    first = None
    for r in rows:
        ml = indep_min_liquidity(hh, r)
        if abs(r["min_liquidity"] - ml) > 1e-6:
            fails.append(f"{r['month']}: 최소유동성 {r['min_liquidity']:.4f} ≠ 독립 {ml:.4f}")
        ok = r["cash_end"] >= ml - EPS
        if ok != r["liquidity_ok"]:
            fails.append(f"{r['month']}: 유동성 판정 불일치")
        if not ok and first is None:
            first = r["month"]
    if summary["first_violation_month"] != first:
        fails.append(f"첫 위반월 {summary['first_violation_month']} ≠ 독립 {first}")
    return _check("K10", "모든 월의 최소 유동성 유지 여부", not fails,
                  f"전 {len(rows)}개월 확인, 첫 위반 {first or '없음'}", fails)


def k11_goals(hh: Household, rows: list[dict], reported: dict, label: str) -> dict:
    g = indep_goals(hh, rows)
    fails = [f"{k}: 보고 {reported[k]} ≠ 독립 {g[k]}" for k in g if k in reported and reported[k] != g[k]]
    return _check("K11", f"필수 재무목표 충족 여부 재계산 ({label})", not fails,
                  "교육 {education_ok} / 은퇴 {retirement_ok} / 유동성 {liquidity_ok}".format(**g), fails)


REAL_ASSET_WORDS = ("주택", "아파트", "부동산", "자동차")  # 분류(category)를 믿지 않고 이름·id로 사용자산을 다시 식별


def indep_use_assets(hh: Household) -> list[str]:
    """사용자산(주택·자동차) — 입력의 category가 아니라 id·이름으로 독립 식별 (분류 오류를 잡기 위해)."""
    return [a.id for a in hh.assets if a.id in ("house", "car") or any(w in (a.name or "") for w in REAL_ASSET_WORDS)]


def k13_house(hh: Household, rows: list[dict], summary: dict) -> dict:
    use_ids = sorted({a.id for a in hh.assets if a.category == "use"} | set(indep_use_assets(hh)))
    fails = [f"{a.id}: 주택·자동차인데 분류가 {a.category} (사용자산이어야 함)" for a in hh.assets
             if a.id in indep_use_assets(hh) and a.category != "use"]
    fails += [f"행에 사용자산 {u} 잔액이 있음" for u in use_ids if any(f"{u}_end" in r for r in rows)]
    due = next((r for r in rows if r["m"] == hh.retirement.due), rows[-1])
    if abs(summary["retirement_financial_assets"] - indep_available(hh, due)) > 1e-6:
        fails.append("은퇴 판정 자산에 주택·교육자금 등 제외 대상이 섞임")
    return _check("K13", "주택(비유동자산) 미사용", not fails, f"제외: {', '.join(use_ids)}", fails)


def k15_caregiver_quit(hh: Household, rows: list[dict]) -> dict | None:
    """S8 간병퇴직 검사: 퇴직 다음 달부터 근로소득 0, 퇴직자 DB 일시금은 퇴직 다음 달 1회(정년 시점엔 없음),
    국민연금은 퇴직월 가입 종료로 재계산되어 정년 근무 기준보다 작음. 간병퇴직이 없으면 None(해당 없음)."""
    quitters = [(k, p) for k, p in hh.persons.items() if p.quit_month is not None]
    if not quitters:
        return None
    fails = []
    for key, p in quitters:
        q = p.quit_month
        normal = p.birth_month + 12 * p.retire_age  # 정년 근로 마지막 달 (엔진 함수 대신 직접)
        for sal in (x for x in hh.salaries if x.owner == key):
            for r in rows:
                if r["m"] > q and r[sal.id] != 0:
                    fails.append(f"{r['month']}: 퇴직 후 {sal.id} {r[sal.id]:.1f}")
                if r["m"] <= q and r[sal.id] <= 0:
                    fails.append(f"{r['month']}: 퇴직 전 {sal.id} 0")
        for b in (x for x in hh.retirement_benefits if x.owner == key):
            sal = next(x for x in hh.salaries if x.owner == key)
            avg = sum(sal.gross_monthly * (1 + sal.annual_growth) ** (_ym_year(mm) - hh.price_base_year)
                      for mm in (q - 2, q - 1, q)) / 3
            exp = avg * (q - b.service_start + 1) / 12
            others = {o + 1 for k2, o in ((k2, p2.last_work_month) for k2, p2 in hh.persons.items() if k2 != key)
                      if o is not None}
            row_q = next((r for r in rows if r["m"] == q + 1), None)
            if row_q is not None and q + 1 not in others and abs(row_q["db_lump_sum_gross"] - exp) > 1e-6:
                fails.append(f"{row_q['month']}: DB 일시금 {row_q['db_lump_sum_gross']:.2f} ≠ 독립 계산 {exp:.2f}")
            row_n = next((r for r in rows if r["m"] == normal + 1), None)
            if row_n is not None and normal + 1 not in others and row_n["db_lump_sum_gross"] != 0:
                fails.append(f"{row_n['month']}: 정년 시점 DB 일시금이 또 지급됨 (중복)")
            n_paid = sum(r["db_lump_sum_gross"] > 0 for r in rows)
            n_expected = sum(1 for k2, p2 in hh.persons.items() if any(x.owner == k2 for x in hh.retirement_benefits)
                             and p2.last_work_month is not None and hh.start <= p2.last_work_month + 1 <= hh.end)
            if n_paid != n_expected:
                fails.append(f"DB 일시금 지급 {n_paid}회 ≠ 퇴직자 수 {n_expected}")
        for pen in (x for x in hh.pensions if x.owner == key and x.join_month is not None):
            quit_v, normal_v = indep_nps_monthly_2026(hh, pen, q), indep_nps_monthly_2026(hh, pen, normal)
            if not quit_v < normal_v:
                fails.append(f"{pen.id}: 간병퇴직 연금 {quit_v:.2f} ≥ 정년 근무 연금 {normal_v:.2f}")
            if abs(pen.formula["monthly_2026"] - quit_v) > 1e-6:
                fails.append(f"{pen.id}: 엔진 연금(2026 가치) {pen.formula['monthly_2026']:.4f} ≠ 퇴직월 기준 독립 산식 {quit_v:.4f}")
    key, p = quitters[0]
    return _check("K15", "간병퇴직: 퇴직 후 근로소득 0·DB 1회·국민연금 재계산", not fails,
                  f"{p.label} 근로 마지막 달 {_fmt_m(p.quit_month)}", fails)


def _fmt_m(m: int) -> str:
    return f"{m // 12}-{m % 12 + 1:02d}"


def k14_threshold(hh: Household, simulate_fn: Callable, start: int, duration: int | None, growth: float,
                  value: int | None) -> dict:
    if value is None:
        return _check("K14", "임계점 경계 재확인", True, "임계점 없음 (기준선 미충족 또는 돌봄 없음)")
    y0 = _ym_year(start)

    def path(c):
        def active(m):
            return m >= start and (duration is None or m < start + duration)

        def f(m):
            return c * (1 + growth) ** (_ym_year(m) - y0) if active(m) else 0.0
        f.care_active = active
        return f
    at = indep_goals(hh, simulate_fn(hh, path(value)).rows)["goals_met"]
    above = indep_goals(hh, simulate_fn(hh, path(value + 1)).rows)["goals_met"]
    ok = at and not above and isinstance(value, int)
    return _check("K14", "임계점 경계 재확인", ok, f"{value}만원 충족={at}, {value + 1}만원 충족={above}",
                  [] if ok else ["임계점이 최대 충족 정수가 아님"])
