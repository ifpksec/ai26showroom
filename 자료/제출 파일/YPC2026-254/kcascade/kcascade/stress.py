"""엔진 B(충격 전이) · 엔진 C(역방향 스트레스 테스트) — 설계서 Ⅳ.

목표 충족 = 모든 월 최소유동성 유지 AND 교육(등록금 납부월 유동성 유지) AND 은퇴(2041-12 금융자산 목표).

금액 임계점 max_affordable_net_care_cost:
  돌봄 시작월·기간·상승률 고정, 월 순돌봄비 C(만원, 정수)를 바꿔 목표를 모두 지키는 최대 C.
  경로: 돌봄 시작연도 C, 이후 매년 1월 상승률만큼 증가. 누나·어머니 분담액은 임계점 계산에 들어가지 않는다.
기간 임계점 max_affordable_care_months: 순돌봄비 경로 고정, 지속개월 D(정수)를 바꿔 목표를 지키는 최대 D.

두 탐색 모두 정수 이분탐색. 추가유출이 클수록(길수록) 모든 계좌 잔액이 줄어드는 단조성을 전제로 하되,
격자 점검으로 단조성을 확인하고 깨지면 정수 전수 탐색으로 바꾼다. 경계값(C, C+1)은 직접 재평가해 남긴다.
"""
from __future__ import annotations

import copy
from typing import Callable

from . import months as M
from .care import CareScenario, breakdown, excluded_contributions, net_path, policy_basis
from .cashflow import EPS, simulate
from .model import Household, refresh_pensions

CAP_MONTHLY = 100_000  # 만원. 이보다 커도 충족이면 상한으로 보고


def violation_events(hh: Household, sim) -> list[dict]:
    rows, s = sim.rows, sim.summary
    head_last = hh.persons["head"].last_work_month
    ev = []
    liq = next((r for r in rows if not r["liquidity_ok"]), None)
    if liq:
        ev.append({"month": liq["month"], "goal": "liquidity",
                   "detail": f"월말 현금 {liq['cash_end']:.0f} < 최소유동성 {liq['min_liquidity']:.0f}"})
    edu = next((r for r in rows if r["tuition_due"] > 0 and not r["liquidity_ok"]), None)
    if edu:
        ev.append({"month": edu["month"], "goal": "education",
                   "detail": f"등록금 {edu['tuition_due']:.0f} 납부월 최소유동성 미달"})
    gap = next((r for r in rows if r["m"] > head_last and not r["liquidity_ok"]), None)
    if gap:
        ev.append({"month": gap["month"], "goal": "retirement_gap",
                   "detail": "가구주 은퇴 후 국민연금 개시 전후 소득공백 구간 최소유동성 미달"})
    if s["retirement_shortfall"] > EPS:
        ev.append({"month": s["retirement_due"], "goal": "retirement_target",
                   "detail": f"금융자산 {s['retirement_financial_assets']:.0f} < 목표 {s['retirement_target']:.0f}"})
    return sorted(ev, key=lambda e: M.parse(e["month"]))


def evaluate(hh: Household, extra: Callable[[int], float] | None = None) -> dict:
    sim = simulate(hh, extra)
    s = sim.summary
    events = violation_events(hh, sim)
    return {
        "goals_met": s["liquidity_ok_all_months"] and s["education_ok"] and s["retirement_shortfall"] <= EPS,
        "liquidity_ok": s["liquidity_ok_all_months"],
        "education_ok": s["education_ok"],
        "retirement_ok": s["retirement_shortfall"] <= EPS,
        "first_violation_month": events[0]["month"] if events else None,
        "events": events,
        "summary": s,
        "sim": sim,
    }


def constant_path(amount: float, start: int, duration: int | None, growth: float) -> Callable[[int], float]:
    """돌봄 시작연도 월 amount, 매년 1월 growth만큼 증가. 기간 밖 0."""
    y0 = M.year_of(start)

    def active(m: int) -> bool:
        return m >= start and (duration is None or m < start + duration)

    def f(m: int) -> float:
        return amount * (1 + growth) ** (M.year_of(m) - y0) if active(m) else 0.0
    f.care_active = active  # 임계점 경로도 돌봄 기간에는 어머니 용돈을 흡수 (실제 시나리오와 같은 규칙)
    return f


def _max_feasible_int(feasible: Callable[[int], bool], lo: int, hi_cap: int, start_hi: int) -> dict:
    """feasible(lo)가 참일 때 feasible(x)가 참인 최대 정수 x (단조 가정, 격자 점검, 깨지면 전수)."""
    calls = 0

    def fz(x: int) -> bool:
        nonlocal calls
        calls += 1
        return feasible(x)

    hi = min(max(start_hi, lo + 1), hi_cap)
    while fz(hi):
        if hi == hi_cap:
            return {"value": hi_cap, "capped": True, "method": "binary", "evaluations": calls}
        lo, hi = hi, min(hi * 2, hi_cap)
    upper = hi  # 처음 확인된 불충족 지점
    a, b = lo, hi  # fz(a) True, fz(b) False
    while b - a > 1:
        mid = (a + b) // 2
        if fz(mid):
            a = mid
        else:
            b = mid
    # 단조성 격자 점검: 0..upper 9점이 True…True False…False 형태인지. 깨지면 0..upper 정수 전수 탐색
    grid = sorted({round(i * upper / 8) for i in range(9)} | {a, b})
    pattern = [fz(x) for x in grid]
    monotone = all(not (not pattern[i] and pattern[i + 1]) for i in range(len(pattern) - 1))
    if not monotone:
        best = max(x for x in range(0, upper + 1) if fz(x))
        return {"value": best, "capped": False, "method": "linear_scan(non-monotone)", "evaluations": calls}
    return {"value": a, "capped": False, "method": "binary", "evaluations": calls}


def min_required_int(feasible: Callable[[int], bool], hi: int) -> dict:
    """feasible(x)가 참인 최소 정수 x ∈ [0, hi] (x가 클수록 유리한 단조성 가정, 격자 점검, 깨지면 전수).
    hi에서도 불충족이면 value=None."""
    calls = 0

    def fz(x: int) -> bool:
        nonlocal calls
        calls += 1
        return feasible(x)

    if fz(0):
        return {"value": 0, "method": "direct", "evaluations": calls}
    if not fz(hi):
        return {"value": None, "method": "direct", "evaluations": calls, "reason": f"상한 {hi}에서도 목표 미충족"}
    a, b = 0, hi  # fz(a) False, fz(b) True
    while b - a > 1:
        mid = (a + b) // 2
        if fz(mid):
            b = mid
        else:
            a = mid
    grid = sorted({round(i * hi / 8) for i in range(9)} | {a, b})
    pattern = [fz(x) for x in grid]
    monotone = all(not (pattern[i] and not pattern[i + 1]) for i in range(len(pattern) - 1))
    if not monotone:
        best = min(x for x in range(0, hi + 1) if fz(x))
        return {"value": best, "method": "linear_scan(non-monotone)", "evaluations": calls}
    return {"value": b, "method": "binary", "evaluations": calls}


def max_affordable_net_care_cost(hh: Household, start: int, duration: int | None, growth: float) -> dict:
    def feasible(c: int) -> bool:
        return evaluate(hh, constant_path(c, start, duration, growth))["goals_met"]

    base = evaluate(hh)
    common = {"start": M.fmt(start), "duration": duration, "growth": growth,
              "basis": "돌봄 시작연도 월 순돌봄비(만원), 이후 매년 1월 상승률만큼 증가. 가족 분담액과 무관"}
    if not base["goals_met"]:
        return {"value": None, "reason": "돌봄 충격 이전 기준선에서 이미 목표 미충족", "baseline_events": base["events"], **common}
    res = _max_feasible_int(feasible, 0, CAP_MONTHLY, 64)
    v = res["value"]
    above = evaluate(hh, constant_path(v + 1, start, duration, growth))
    return {**res, **common,
            "check_value_feasible": feasible(v),
            "check_value_plus_1_feasible": above["goals_met"],
            "first_violation_month_at_value_plus_1": above["first_violation_month"],
            "events_at_value_plus_1": above["events"]}


def max_affordable_care_months(hh: Household, cost: float | CareScenario, start: int | None = None,
                               growth: float | None = None) -> dict:
    """cost: 고정 월 순돌봄비(시작연도 금액, growth로 증가) 또는 CareScenario(분담 반영 순부담 경로)."""
    if isinstance(cost, CareScenario):
        start = cost.start

        def path(d: int):
            return net_path(hh, cost.with_(duration=d))
    else:
        if start is None or growth is None:
            raise ValueError("start and growth required for a constant monthly cost")

        def path(d: int):
            return constant_path(cost, start, d, growth)

    horizon = hh.end - start + 1

    def feasible(d: int) -> bool:
        return evaluate(hh, path(d))["goals_met"]

    common = {"start": M.fmt(start), "horizon_months": horizon}
    if not feasible(0):
        return {"value": None, "reason": "돌봄 충격 이전 기준선에서 이미 목표 미충족", **common}
    if feasible(horizon):
        from .longterm import long_term
        f_open = path(None)  # 2041-12 이후에도 돌봄이 계속된다고 보고 장기 보조계산
        h90 = long_term(hh, simulate(hh, f_open), f_open)["horizons"][0]
        dep = h90["depletion_month"]
        ref = None if dep is None else M.parse(dep) - start
        return {"value": horizon, "censored": True, "method": "direct", **common,
                "label": f"분석기간 내 실패 없음(≥{horizon}개월, censored)",
                "note": (f"분석기간({M.fmt(hh.end)}) 끝까지 실패가 없다는 우측 절단(censored) 결과 — 최대 지속기간이 "
                         f"{horizon}개월이라는 뜻이 아니다"),
                "long_term_reference_months": ref, "long_term_depletion_month": dep,
                "long_term_reference_note": ("장기 보조계산(배우자 90세, 돌봄이 2041 이후에도 계속) 참고: "
                                             + (f"{dep} 자금 고갈 → 돌봄 시작 후 약 {ref}개월" if dep else
                                                "배우자 90세까지 고갈 없음"))}
    res = _max_feasible_int(feasible, 0, horizon, 12)
    v = res["value"]
    above = evaluate(hh, path(v + 1))
    return {**res, **common, "censored": False,
            "last_affordable_care_month": M.fmt(start + v - 1) if v > 0 else None,
            "check_value_feasible": feasible(v),
            "check_value_plus_1_feasible": above["goals_met"],
            "first_violation_month_at_value_plus_1": above["first_violation_month"]}


def with_retire_ages(hh: Household, head_age: int, spouse_age: int) -> Household:
    h = copy.deepcopy(hh)
    h.persons["head"].retire_age = head_age
    h.persons["spouse"].retire_age = spouse_age
    refresh_pensions(h)  # 가입기간이 바뀌므로 국민연금 산식 재계산
    return h


def with_caregiver_quit(hh: Household, who: str, last_work_month: int) -> Household:
    """간병퇴직: who가 last_work_month까지만 근로 (다음 달부터 근로소득 0). DB 근속·국민연금 가입도 이 달에 끝나므로
    국민연금을 다시 계산한다. 퇴직급여는 cashflow가 퇴직 다음 달 지급."""
    h = copy.deepcopy(hh)
    p = h.persons[who]
    if p.normal_last_work_month is not None and last_work_month > p.normal_last_work_month:
        raise ValueError(f"{who}: 퇴직월 {M.fmt(last_work_month)}이 정년 근로 마지막 달보다 늦음")
    p.quit_month = last_work_month
    refresh_pensions(h)
    return h


def without_caregiver_quit(hh: Household) -> Household:
    """간병퇴직을 되돌린 가구 (모두 정년까지 근로)."""
    if hh.caregiver_quit is None:
        return hh
    h = copy.deepcopy(hh)
    for p in h.persons.values():
        p.quit_month = None
    refresh_pensions(h)
    return h


def earliest_feasible_quit_month(hh: Household, sc: CareScenario, who: str, first_quit: int) -> dict:
    """퇴직 시점 임계점 (역방향): 돌봄비 경로 sc를 고정하고, who가 가장 일찍 퇴직(근로 마지막 달)해도
    교육·은퇴·유동성을 모두 지키는 달. 탐색 범위 first_quit ~ 정년 근로 마지막 달 (월 정수).
    늦게 퇴직할수록 유리하다는 단조성을 격자로 점검하고, 깨지면 전수 탐색 (stress.min_required_int)."""
    normal = hh.persons[who].normal_last_work_month
    f = net_path(hh, sc)

    def feasible(x: int) -> bool:
        return evaluate(with_caregiver_quit(hh, who, first_quit + x), f)["goals_met"]
    r = min_required_int(feasible, normal - first_quit)
    month = None if r["value"] is None else first_quit + r["value"]
    out = {"who": who, "search_from": M.fmt(first_quit), "search_to": M.fmt(normal),
           "value": None if month is None else M.fmt(month), "search": r}
    if month is not None:
        out["check_value_feasible"] = feasible(r["value"])
        out["check_value_minus_1_feasible"] = None if r["value"] == 0 else feasible(r["value"] - 1)
        if r["value"]:
            ev = evaluate(with_caregiver_quit(hh, who, month - 1), f)
            out["first_violation_month_at_value_minus_1"] = ev["first_violation_month"]
            out["events_at_value_minus_1"] = ev["events"]
    return out


def transmission(hh: Household, sc: CareScenario, retire_variants=((60, 60), (61, 60), (62, 60), (60, 62))) -> dict:
    """엔진 B: 돌봄비 전후 현금흐름 차이와 목표별 영향."""
    f = net_path(hh, sc)
    base, shock = evaluate(hh), evaluate(hh, f)
    br, sr = base["sim"].rows, shock["sim"].rows
    monthly = [{"month": b["month"], "net_care": s["extra_outflow"],
                "allowance_absorbed": s["allowance_absorbed_by_care"],  # 돌봄 기간 어머니 용돈 → 순부담에 흡수
                "net_cashflow_diff": s["net_cashflow"] - b["net_cashflow"],
                "cash_end_diff": s["cash_end"] - b["cash_end"],
                "financial_assets_diff": s["financial_assets_ex_edu"] - b["financial_assets_ex_edu"],
                "liquidity_ok": s["liquidity_ok"]} for b, s in zip(br, sr)]
    care_rows = [breakdown(hh, sc, r["m"]) for r in sr if sc.in_care(r["m"])]
    bs, ss = base["summary"], shock["summary"]
    variants = []
    for ha, sa in retire_variants:
        h2 = with_retire_ages(hh, ha, sa)
        b2, s2 = evaluate(h2), evaluate(h2, f)
        variants.append({"head_retire_age": ha, "spouse_retire_age": sa,
                         "baseline_goals_met": b2["goals_met"], "shock_goals_met": s2["goals_met"],
                         "shock_first_violation_month": s2["first_violation_month"],
                         "shock_retirement_assets": s2["summary"]["retirement_financial_assets"]})
    return {
        "scenario": {"mode": sc.mode, "grade": sc.grade, "start": M.fmt(sc.start), "duration": sc.duration},
        "care_first_month": care_rows[0] if care_rows else None,
        "care_total_net_in_sim": sum(r["net"] for r in care_rows),
        "excluded_contributions": excluded_contributions(sc),
        "policy_basis": policy_basis(hh, sc),
        "baseline": {k: base[k] for k in ("goals_met", "first_violation_month", "events")},
        "shock": {k: shock[k] for k in ("goals_met", "first_violation_month", "events")},
        "education": {"edu_fund_shortfall_base": bs["edu_fund_shortfall_total"],
                      "edu_fund_shortfall_shock": ss["edu_fund_shortfall_total"],
                      "education_ok_base": bs["education_ok"], "education_ok_shock": ss["education_ok"]},
        "retirement": {"assets_base": bs["retirement_financial_assets"], "assets_shock": ss["retirement_financial_assets"],
                       "shortfall_base": bs["retirement_shortfall"], "shortfall_shock": ss["retirement_shortfall"]},
        "first_drawdown": {"base": bs["first_drawdown_month"], "shock": ss["first_drawdown_month"]},
        "retire_timing": variants,
        "monthly": monthly,
        "care_rows": care_rows,
    }


def judge(hh: Household, sc: CareScenario, threshold: dict | None = None) -> dict:
    """시나리오 판정. 임계점은 분담액과 무관하게 같은 값이고, 고객 순부담과 판정만 달라진다 (설계서 Ⅱ-3).
    최종 판정은 순부담 경로 전체를 넣은 시뮬레이션 결과(goals_met)다."""
    if threshold is None:
        threshold = max_affordable_net_care_cost(hh, sc.start, sc.duration, sc.growth)
    f = net_path(hh, sc)
    ev = evaluate(hh, f)
    first = breakdown(hh, sc, sc.start)
    t = threshold["value"]
    within = None if t is None else first["net"] <= t
    return {
        "threshold": t,
        "net_burden_first_month": first["net"],
        "gross_burden_first_month": first["gross_burden"],
        "contributions_used_first_month": first["contributions_used"],
        "within_threshold_first_month": within,
        "goals_met": ev["goals_met"],
        "verdict": "충족" if ev["goals_met"] else "초과",
        "first_violation_month": ev["first_violation_month"],
        "events": ev["events"],
        "excluded_contributions": excluded_contributions(sc),
        "conditional_on_assumptions": any(c.usable and c.status == "assumed" for c in sc.contributions),
        "consistency_note": None if within is None or within == ev["goals_met"] else
            "첫 달 순부담-임계점 비교와 전체 경로 시뮬레이션 판정이 다름: 분담액은 명목 고정이라 순부담 증가율이 돌봄비 상승률과 달라짐. 시뮬레이션 판정을 따른다",
    }


UNLIMITED_DEFINITION = ("'무기한' = 돌봄이 시뮬레이션 종료(2041-12)까지 계속된다는 뜻이다. 금액 임계점은 2041-12까지의 월별 목표"
                        "(유동성·교육·2041-12 은퇴목표)로 판정하고, 2041-12 은퇴목표(배우자 90세까지 필요액)에는 2041 이후 돌봄비를 "
                        "넣지 않는다. 2041 이후 돌봄비는 장기 보조계산(배우자 90·95세)에만 넣는다")


_GOAL_KO = {"liquidity": "최소 유동성", "education": "등록금 납부월 유동성", "retirement_gap": "은퇴 후 소득공백 유동성",
            "retirement_target": "2041-12 은퇴목표"}


def threshold_table(hh: Household, start: int, growth: float, durations=(36, 60, 120, None)) -> list[dict]:
    """기간별 금액 임계점과 결속 제약 (5차 4): 임계점+1에서 처음 깨지는 달·목표, 그 달이 돌봄 종료월보다 앞인지.
    결속 월이 돌봄 종료 전이면, 그 뒤 돌봄 기간이 더 길어도 그 달까지의 경로가 같아 임계점이 같을 수 있다."""
    rows = []
    for d in durations:
        t = max_affordable_net_care_cost(hh, start, d, growth)
        end = None if d is None else start + d - 1
        bind = t.get("first_violation_month_at_value_plus_1")
        rows.append({"duration": d, "label": "무기한" if d is None else f"{d}개월", "threshold": t["value"],
                     "care_end_month": M.fmt(end) if end is not None else M.fmt(hh.end) + " 이후",
                     "binding_month_at_plus_1": bind,
                          "binding_goals": sorted({_GOAL_KO.get(e["goal"], e["goal"]) for e in t.get("events_at_value_plus_1", [])
                                              if e["month"] == bind}),
                     "binding_before_care_end": None if bind is None else (end is None or M.parse(bind) <= end)})
    for a, b in zip(rows, rows[1:]):
        if a["threshold"] == b["threshold"] and a["binding_month_at_plus_1"] == b["binding_month_at_plus_1"]:
            b["same_as_previous_reason"] = (
                f"{a['label']}·{b['label']} 모두 임계점+1에서 처음 깨지는 달이 {a['binding_month_at_plus_1']}"
                f"({', '.join(a['binding_goals'])})로, {a['label']} 돌봄 종료월({a['care_end_month']})보다 앞이다. "
                "그 달까지의 돌봄비 경로가 두 기간에서 같아 임계점이 같다 (그 뒤 남은 돌봄 기간은 결속하지 않음)")
    return rows

