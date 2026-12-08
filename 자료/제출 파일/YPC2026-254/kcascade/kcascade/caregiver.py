"""간병퇴직(S8) vs 돌봄 서비스 구매(S1) 비교와 퇴직 시점 임계점 (팀 확정표 3차 1·2).

핵심 질문: 배우자가 일을 그만두고 직접 돌보는 것(S8)과, 계속 일하면서 돌봄을 돈으로 사는 것(S1)의 재무 결과 차이.
- S1: 배우자 정년까지 근로, 재가 + 주말 간병인 월 4.5일 구매 (순부담 110.9)
- S1 확대: S1에서 주말 간병인을 주말 전부(8.5일)로 늘린 경우 (순부담 164.9)
- S8: 배우자 2026-12 퇴직, 주말 간병인 0일 (순부담 50.1)
퇴직 시점 임계점: S8 돌봄비 구조에서 배우자가 가장 일찍 퇴직해도 모든 목표를 지키는 근로 마지막 달.
돈으로 사는 돌봄의 상한: S1 조건 금액 임계점 (배우자 계속 근무).
"""
from __future__ import annotations

from . import months as M
from .care import home_uncovered
from .cashflow import db_lump_sum_gross
from .model import Household
from .scenarios import Case, build_scenarios, outcome
from .stress import earliest_feasible_quit_month


def _person_terms(hh: Household, who: str) -> dict:
    pen = next(p for p in hh.pensions if p.owner == who)
    db, months = db_lump_sum_gross(hh, who)
    last = hh.persons[who].last_work_month
    adj = [(M.fmt(a), M.fmt(b), r) for w, a, b, r in hh.work_adjustments if w == who]
    avg = f"{M.fmt(last - 2)}~{M.fmt(last)}"
    overlap = any(a <= m <= b for w, a, b, _ in hh.work_adjustments if w == who for m in range(last - 2, last + 1))
    if hh.caregiver_quit:
        why = f"{M.fmt(last)} 퇴직 → 근속 {months}개월로 짧아지고 평균임금은 {avg} 급여"
    elif adj:
        span = ", ".join(f"{a}~{b}(비율 {r:g})" for a, b, r in adj)
        why = (f"휴직·단축 기간 {span}은 근속에 포함(근속 {months}개월 그대로), 평균임금 산정 3개월({avg})과 "
               + ("겹치지만 산정에서 제외해 단축 전 임금으로 계산" if overlap else "겹치지 않아") + " → 퇴직금 S1과 같음")
    else:
        why = f"정년 근무 — 근속 {months}개월, 평균임금 {avg} 급여"
    return {"last_work_month": M.fmt(last), "nps_monthly_2026": pen.formula["monthly_2026"],
            "nps_months": pen.formula["months"], "nps_excluded_months": pen.formula.get("excluded_months", 0),
            "nps_b_formula": pen.formula.get("b_formula"), "db_avg_wage_months": avg, "db_reason": why,
            "nps_at_start": pen.monthly_at_start,
            "nps_start_month": M.fmt(pen.start_month),
            "db_lump_sum_gross": db, "db_service_months": months, "db_paid_month": M.fmt(last + 1)}


def comparison(hh: Household) -> dict:
    cases = build_scenarios(hh)
    s1, s8 = cases["S1"], cases["S8"]
    who = hh.scenario_settings["caregiver_quit_person"]
    ext_days = hh.scenario_settings["extended_weekend_caregiver_days"]
    s1x = Case("S1+", f"S1 + 주말 간병인 주말 전부({ext_days:g}일)", "돈으로 사는 돌봄 확대", hh,
                       s1.care.with_(home_uncovered=home_uncovered(hh, ext_days)), base="S1",
                       assumption_notes=list(s1.assumption_notes),
                       parameters={"weekend_caregiver_days": ext_days})
    from .alternatives import a8_reduced_hours, alternative_cases
    alts = {c.id.split("-")[-1]: c for c in alternative_cases(s8)}
    a7, a8, a8n = alts["A7"], alts["A8"], alts["A8N"]
    lab = hh.persons[who].label
    d1 = hh.care["home_uncovered_monthly"]["weekend_caregiver"]["days_per_month"]
    plan = [(s1, "S1", f"{d1:g}", "계속 근무"), (s1x, "S1+", f"{ext_days:g}", "계속 근무"),
            (a7, "A7", f"0 → {a7.parameters['weekend_caregiver_days']:g}",
             f"{a7.parameters['leave_start']}~{a7.parameters['leave_end']} 무급 휴직 후 복귀"),
            (a8, "A8", f"{a8.parameters['weekend_caregiver_days']:g}",
             f"{a8.parameters['reduce_start']}~{a8.parameters['reduce_end']} 주 {a8.parameters['weekly_hours'][0]} → "
             f"{a8.parameters['weekly_hours'][1]}시간"),
            (a8n, "A8-N", f"{a8n.parameters['weekend_caregiver_days']:g} → {d1:g}",
             f"{a8n.parameters['reduce_start']}~{a8n.parameters['reduce_end']} 주 {a8n.parameters['weekly_hours'][0]} → "
             f"{a8n.parameters['weekly_hours'][1]}시간, 연장 불승인 후 전일 복귀"),
            (s8, "S8", f"{hh.scenario_settings['s8_weekend_caregiver_days']:g}",
             f"{M.fmt(s8.hh.caregiver_quit[1])} 퇴직")]
    rows = []
    for case, rid, days, work in plan:
        o = outcome(case)
        rows.append({
            "id": rid, "name": case.name, "weekend_caregiver_days": days, "work": work,
            "spouse_works": case.hh.caregiver_quit is None,
            "net_burden_first_month": o["net_burden_first_month"],
            "additional_outflow_first_month": o["additional_outflow_first_month"],
            "education_ok": o["education_ok"], "retirement_ok": o["retirement_ok"], "liquidity_ok": o["liquidity_ok"],
            "goals_met": o["goals_met"], "first_violation_month": o["first_violation_month"],
            "goals_met_without_refill": o["goals_met_without_refill"],
            "first_violation_without_refill": o["first_violation_without_refill"],
            "retirement_assets_2041_12": o["retirement_assets_2041_12"],
            "retirement_target_2041_12": o["retirement_target_2041_12"],
            "long_term_surplus_spouse_90": o["long_term_90_surplus"],
            "long_term_surplus_spouse_95": o["long_term_95_surplus"], "depletion_month": o["depletion_month"],
            "threshold_same_condition": o["threshold_same_condition"],
            **{f"spouse_{k}": v for k, v in _person_terms(case.hh, who).items()},
        })
    base = rows[0]
    q8 = next(r for r in rows if r["id"] == "S8")
    a8_in = outcome(a8_reduced_hours(s8.hh, s8, include_in_avg_wage=True))
    a8_ex = next(r for r in rows if r["id"] == "A8")
    a8_sens = {"excluded_retirement_assets": a8_ex["retirement_assets_2041_12"],
               "included_retirement_assets": a8_in["retirement_assets_2041_12"],
               "included_goals_met": a8_in["goals_met"],
               "difference": a8_in["retirement_assets_2041_12"] - a8_ex["retirement_assets_2041_12"],
               "note": f"단축 기간({a8.parameters['reduce_start']}~{a8.parameters['reduce_end']})이 {lab} 퇴직 직전 3개월 "
                       f"({base['spouse_last_work_month']} 이전 3개월)과 겹치지 않아 평균임금 산정에 포함하든 빼든 퇴직금이 같다"}
    quit = earliest_feasible_quit_month(hh, s8.care, who, M.parse(hh.scenario_settings["caregiver_quit_month"]))
    care_end = s8.care.start + s8.care.duration - 1 if s8.care.duration else None
    if quit["value"] is not None:
        qm = M.parse(quit["value"])
        quit["age_at_value"] = (qm - hh.persons[who].birth_month) // 12
        quit["care_end_month"] = None if care_end is None else M.fmt(care_end)
        quit["after_care_ends"] = care_end is not None and qm > care_end
    return {
        "person": who, "label": hh.persons[who].label,
        "rows": rows,
        "changes_s8_vs_s1": {
            "nps_monthly_2026": (base["spouse_nps_monthly_2026"], q8["spouse_nps_monthly_2026"]),
            "nps_at_start": (base["spouse_nps_at_start"], q8["spouse_nps_at_start"]),
            "db_lump_sum_gross": (base["spouse_db_lump_sum_gross"], q8["spouse_db_lump_sum_gross"]),
            "db_paid_month": (base["spouse_db_paid_month"], q8["spouse_db_paid_month"]),
            "retirement_assets_2041_12": (base["retirement_assets_2041_12"], q8["retirement_assets_2041_12"]),
        },
        "purchase_care_threshold": base["threshold_same_condition"],
        "a8_db_sensitivity": a8_sens,
        "earliest_quit": quit,
        "not_reflected": ["간병 사유 이직 시 실업급여 (needs_confirmation, TODO)",
                          "가족돌봄휴직 연 90일·가족돌봄휴가 연 10일 (남녀고용평등법, needs_confirmation, TODO)",
                          "재취업·국민연금 임의가입 (보수적, assumed)"],
        "notes": [
            "퇴직 시점 임계점은 S8 돌봄비 구조(주말 간병인 0일)를 돌봄 기간 내내 고정한 계산 (팀 확정표 3차 2). "
            "퇴직 전 달에 필요한 주말 간병 비용은 넣지 않았다.",
            "부부 모두 근로가 끝난 다음 달부터 생활비를 노후생활비 기준으로 바꾸는 규칙은 S8에도 같게 적용 "
            "(가구주 은퇴 2034-05 → 2034-06부터).",
            "최종 선택(퇴직·휴직·서비스 구매)은 가족과 재무설계사가 한다. 돌봄 적합성은 사람 판단.",
        ],
    }
