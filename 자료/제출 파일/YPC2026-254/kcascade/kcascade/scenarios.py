"""시나리오 S0~S8 (설계서 Ⅴ, 팀 확정표 3차)과 시나리오·대안 공통 출력 형식 (설계서 Ⅳ 엔진 D).

모든 시나리오는 같은 고객 재무정보를 쓴다. 미확정 항목은 시나리오 가정으로만 다루고 결과에 표시한다.
S7(재설계 조합)은 alternatives.py에서 만든다. S8(배우자 간병퇴직)은 가구를 바꾼다(정년 전 퇴직).
"""
from __future__ import annotations

from dataclasses import dataclass, field

from . import months as M
from .care import (FACILITY, HOME, CareScenario, Contribution, breakdown, care_formula, excluded_contributions,
                   facility_eligible, net_path, scenario_from_household)
from .cashflow import simulate
from .longterm import long_term
from .model import Household
from .stress import evaluate, max_affordable_net_care_cost, with_caregiver_quit, without_caregiver_quit

KEY_QUESTION = ("부모의 장기요양 판정으로 돌봄의 직접비용과 가족의 근로소득 상실 위험이 동시에 생긴 50대 맞벌이 가구는, "
                "교육·은퇴·유동성 목표를 지키기 위해 어떤 돌봄 방식과 가족 분담·근로유지 전략을 골라야 하는가?")


def duration_note(dur: int, stress=(60, 120)) -> str:
    """돌봄기간 표현 (4차 2): 평균 생존기간에서 나온 값이 아니라 기본 계획기간(명시적 가정)."""
    return (f"돌봄기간 {dur}개월은 재무설계를 위한 기본 계획기간(명시적 시나리오 가정)이며, "
            f"{'·'.join(str(x) for x in stress)}개월을 장기화 스트레스로 비교한다")


CARE_SUITABILITY_NOTE = ("재가·시설 선택은 재무 비교만으로 정하지 않는다. 어머니의 건강·안전·본인 의사, 이용 가능한 기관을 "
                         "재무설계사·가족이 확인해 사람이 판단한다 (돌봄 적합성은 사람 판단). 비용이 낮다는 이유로 시설을 자동 추천하지 않는다.")
MODE_LABEL = {HOME: "재가", FACILITY: "시설", None: "-"}


@dataclass
class Case:
    """평가 단위: 가구(대안이 바꾼 가구 포함) + 돌봄 시나리오 + 설명."""
    id: str
    name: str
    purpose: str
    hh: Household
    care: CareScenario | None
    base: str | None = None
    assumption_notes: list[str] = field(default_factory=list)
    additional_conditions: list[str] = field(default_factory=list)
    goals_adjusted: list[str] = field(default_factory=list)
    parameters: dict = field(default_factory=dict)
    conditional: bool = False  # 미확정 자금(대출·장학금 등)에 기대는 대안 → 기본 권고 제외


def scenario_contributions(hh: Household) -> list[Contribution]:
    """S3·S4·S5용 사람 승인 시나리오 가정 분담액."""
    return [Contribution(r["id"], r["who"], r["monthly"], r["status"], bool(r.get("input_approved", r.get("approved", False))),
                         None if r.get("start") is None else M.parse(r["start"]),
                         None if r.get("end") is None else M.parse(r["end"]))
            for r in hh.care.get("scenario_assumptions", {}).get("contributions", [])]


def build_scenarios(hh: Household) -> dict[str, Case]:
    ss = hh.scenario_settings
    dur = ss["base_duration_months"]
    assumed = scenario_contributions(hh)
    dur_note = duration_note(dur, tuple(ss.get("stress_durations", (60, 120))))
    share_note = "분담액(누나 월 {0}만원, 어머니 연금 월 {1}만원)은 사람이 승인한 시나리오 가정 — 확정값 아님".format(
        *[c.monthly for c in sorted(assumed, key=lambda c: c.id != "sibling")])
    home = scenario_from_household(hh, HOME, duration=dur)
    fac = scenario_from_household(hh, FACILITY, duration=dur)
    fac_shared = scenario_from_household(hh, FACILITY, duration=dur, contributions=assumed)
    stop_first = M.parse(ss["s5_sibling_stop_month"])  # 이 달부터 누나 분담 없음
    s5_contribs = [Contribution(c.id, c.who, c.monthly, c.status, c.approved, c.start,
                                stop_first - 1 if c.id == "sibling" else c.end) for c in assumed]
    s6 = home.with_(duration=ss["s6_duration_months"], growth=ss["s6_care_cost_growth"],
                    contributions=tuple(assumed))
    fac_notes = [dur_note, "시설입소(요양원)는 이 가족의 결정(재가)과 다른 비교 대안 — 어머니 의사·누나 동의 필요",
                 "어머니 집 임대수입은 반영하지 않음 (조건부 S2-R·S4-R에서 따로 계산)"]
    fac_r = scenario_from_household(hh, FACILITY, duration=dur, include_house_rent=True)
    fac_shared_r = scenario_from_household(hh, FACILITY, duration=dur, contributions=assumed, include_house_rent=True)
    rent = next(c for c in fac_r.contributions if c.id == "mother_house_rent")
    opt = hh.care["facility_house_option"]
    rent_notes = [dur_note, "시설입소(요양원)는 이 가족의 결정(재가)과 다른 비교 대안",
                  f"조건부: 어머니 집 임대 성사 — 어머니 동의·임대 가능·돌봄비 사용 동의가 모두 필요 (승인 게이트). "
                  f"임대수입은 고객 소득이 아니라 어머니 분담(출처 = {rent.source})",
                  f"순임대수입 월 {rent.monthly:.0f}만원 (공실·유지비 차감 가정, assumed, TODO), "
                  f"{opt.get('start_delay_note', '')} → {M.fmt(rent.start)}부터"]
    rent_params = {"rent_monthly": rent.monthly, "rent_start": M.fmt(rent.start), "rent_gate_approved": rent.approved,
                   "rent_source": rent.source}
    who, quit = ss["caregiver_quit_person"], M.parse(ss["caregiver_quit_month"])
    hq = with_caregiver_quit(hh, who, quit)
    s8 = scenario_from_household(hq, HOME, duration=dur, weekend_caregiver_days=ss["s8_weekend_caregiver_days"])
    label = hh.persons[who].label
    return ordered({
        "S0": Case("S0", "돌봄충격 이전 기준선", "기존 재무설계와 비교 (돌봄을 제공하지 않는 해결책이 아님)", hh, None),
        "S1": Case("S1", "재가돌봄·가족 분담 미확정", "기본 돌봄 방식(재가), 미확정 분담 0 반영", hh, home,
                   assumption_notes=[dur_note]),
        "S2": Case("S2", "시설입소(비교 대안)·가족 분담 미확정", "돌봄방식 차이 분석 (분담 0 반영)", hh, fac,
                   assumption_notes=fac_notes),
        "S3": Case("S3", "재가돌봄·분담액 확인(가정)", "정보 확인에 따른 결과 변화", hh,
                   home.with_(contributions=tuple(assumed)), assumption_notes=[dur_note, share_note]),
        "S2-R": Case("S2-R", "시설입소 + 어머니 집 임대 성사(조건부)·가족 분담 미확정", "임대수입을 어머니 분담으로 넣는 조건부 비교",
                     hh, fac_r, assumption_notes=rent_notes, parameters=rent_params),
        "S4": Case("S4", "시설입소(비교 대안)·분담액 확인(가정)", "시설 비교 대안 가능성 검토", hh, fac_shared,
                   assumption_notes=fac_notes + [share_note]),
        "S4-R": Case("S4-R", "시설입소 + 분담액 확인(가정) + 어머니 집 임대 성사(조건부)", "임대수입까지 더한 조건부 비교",
                     hh, fac_shared_r, assumption_notes=rent_notes + [share_note], parameters=rent_params),
        "S5": Case("S5", "분담 중단 (재가, 누나 분담 첫 등록금 달부터 중단)", "가장 취약한 시점에 누나 분담이 끊기는 상황", hh,
                   home.with_(contributions=tuple(s5_contribs)),
                   assumption_notes=[dur_note, share_note,
                                     f"누나 분담 {M.fmt(stop_first)}(첫 등록금 납부월)부터 중단 (시나리오 가정)"]),
        "S6": Case("S6", "돌봄기간 장기화·비용 증가 (재가, 분담 가정)", "장기충격 민감도", hh, s6,
                   assumption_notes=[f"돌봄기간 {ss['s6_duration_months']}개월, 돌봄비 상승률 연 "
                                     f"{ss['s6_care_cost_growth']:.0%} (민감도 가정)", share_note]),
        "S8": Case("S8", f"{label} 간병퇴직 — {ss['s8_framing']} (재가, 주말 직접 돌봄, 분담 미확정)",
                   "간병퇴직을 선택할 경우의 위험 — 돈으로 돌봄을 사는 S1·근로 유지 대안 A7·A8과 비교", hq, s8,
                   assumption_notes=[f"상담 근거: {ss['s8_evidence']['meaning']} — {ss['s8_evidence']['consultation']} "
                                     f"원문 \"{ss['s8_evidence']['quote']}\"",
                                     f"발생 조건 예시: {' / '.join(ss['s8_condition_examples'])} — {ss['s8_condition_note']}",
                                     dur_note,
                                     f"{label} 근로 마지막 달 {M.fmt(quit)} (caregiver_quit_month, assumed) — 이후 근로소득 0, "
                                     "재취업·국민연금 임의가입 미반영 (보수적)",
                                     f"주말 간병인 {ss['s8_weekend_caregiver_days']}일 ({label}이 주말 직접 돌봄)",
                                     "간병 사유 실업급여·가족돌봄휴직(연 90일)·가족돌봄휴가(연 10일) 미반영 "
                                     "(needs_confirmation, TODO)"],
                   parameters={"caregiver_quit_person": who, "caregiver_quit_month": M.fmt(quit),
                               "weekend_caregiver_days": ss["s8_weekend_caregiver_days"]}),
    })


def _contribution_stops(hh: Household, sc: CareScenario | None) -> list[dict]:
    """분담 중단 직전·직후 달 순부담 (4차 1-6). 명목 = 엔진 값(돌봄비 상승 반영), 2026 가격 = 상승률 0으로 같은 달 계산."""
    out = []
    for c in (sc.contributions if sc else ()):
        if not (c.usable and c.end is not None and sc.in_care(c.end + 1)):
            continue
        before, after = c.end, c.end + 1
        flat = sc.with_(growth=0.0)
        nb, na = breakdown(hh, sc, before)["net"], breakdown(hh, sc, after)["net"]
        rb, ra = breakdown(hh, flat, before)["net"], breakdown(hh, flat, after)["net"]
        out.append({"id": c.id, "who": c.who, "monthly": c.monthly, "last_month": M.fmt(before), "first_month_without": M.fmt(after),
                    "price_year": sc.price_base_year,
                    "net_before": nb, "net_after": na, "net_before_2026_price": rb, "net_after_2026_price": ra,
                    "text": f"{c.who} 월 {c.monthly:,.0f}만원 분담이 {M.fmt(before)}까지 → {M.fmt(after)}부터 순부담 "
                            f"{nb:,.1f} → {na:,.1f}만원 (명목, 돌봄비 상승 반영; {sc.price_base_year} 가격 {rb:,.1f} → {ra:,.1f})"})
    return out


def _rent_check(hh: Household, sc: CareScenario | None) -> dict | None:
    """조건부 임대(S2-R·S4-R) 검산: 2026 가격 기준 순부담 − 임대수입, 그리고 실제 반영 첫 달 엔진 값."""
    rent = next((c for c in (sc.contributions if sc else ()) if c.id == "mother_house_rent"), None)
    if rent is None:
        return None
    other = sum(c.monthly for c in sc.contributions if c.usable and c.id != rent.id and c.active(sc.start))
    base = breakdown(hh, sc.with_(growth=0.0), sc.start)["gross_burden"] - other
    at = breakdown(hh, sc, rent.start) if rent.start is not None else None
    return {"usable": rent.usable, "rent_monthly": rent.monthly, "rent_start": None if rent.start is None else M.fmt(rent.start),
            "base_net_2026_price": base, "net_after_rent_2026_price": max(0.0, base - rent.monthly),
            "text": f"2026 가격 검산: {base:,.2f} − 임대수입 {rent.monthly:,.0f} = {max(0.0, base - rent.monthly):,.2f}"
                    + ("" if at is None else f" (실제 반영 첫 달 {M.fmt(rent.start)} 엔진 값: {care_formula(hh, sc, rent.start)})")
                    + ("" if rent.usable else " — 승인 게이트 미충족이라 반영 안 함")}


def outcome(case: Case) -> dict:
    """시나리오·대안 공통 출력 형식."""
    hh, sc = case.hh, case.care
    f = net_path(hh, sc) if sc else None
    ev = evaluate(hh, f)
    sim = ev["sim"]
    lt = long_term(hh, sim, f)
    care_rows = [breakdown(hh, sc, r["m"]) for r in sim.rows if sc.in_care(r["m"])] if sc else []
    used = [c for c in (sc.contributions if sc else ()) if c.usable and any(c.active(r["m"]) for r in sim.rows)]
    threshold = max_affordable_net_care_cost(hh, sc.start, sc.duration, sc.growth)["value"] if sc else None
    quit = hh.caregiver_quit
    # 간병퇴직 가구: 같은 돌봄 조건에서 퇴직하지 않고 돌봄을 돈으로 살 때의 상한 (S1 조건 금액 임계점)
    purchase = (max_affordable_net_care_cost(without_caregiver_quit(hh), sc.start, sc.duration, sc.growth)["value"]
                if quit and sc else None)

    first_row = next((r for r in sim.rows if sc and r["m"] == sc.start), None)
    import copy as _copy
    h0 = _copy.copy(hh)
    h0.refill_enabled = False  # 참고: 보충 이체 없이 판정 (기본 판정은 이체 후)
    ev0 = evaluate(h0, f)
    absorbed = first_row["allowance_absorbed_by_care"] if first_row else 0.0
    violations = []
    if sc and sc.mode == FACILITY and not facility_eligible(hh, sc.grade):
        violations.append("시설급여 적격성 미충족")
    if any(not (c.status in ("confirmed", "assumed") and c.approved) for c in used):
        violations.append("미확정 분담액 사용")  # care.Contribution.usable 규칙상 발생하지 않아야 함
    # 주택은 시뮬레이션에서 매각·인출 재원으로 쓰지 않으므로 주거 유지 제약은 구조적으로 지켜진다
    failed = [e["goal"] for e in ev["events"]]
    assumption_based = case.conditional or any(c.status == "assumed" for c in used)
    h90, h95 = lt["horizons"]
    return {
        "id": case.id,
        "name": case.name,
        "base": case.base,
        "purpose": case.purpose,
        "care_mode": MODE_LABEL[sc.mode if sc else None],
        "care_start": M.fmt(sc.start) if sc else None,
        "care_duration_months": sc.duration if sc else None,
        "care_cost_growth": sc.growth if sc else None,
        "net_burden_first_month": care_rows[0]["net"] if care_rows else 0.0,
        # 기존 가계 대비 추가 현금유출 = 순돌봄비 − 돌봄으로 흡수된 어머니 용돈 (4차 1-4). 임계점은 순돌봄비 기준 그대로
        "allowance_absorbed_first_month": absorbed,
        "care_formula_first_month": care_formula(hh, sc, sc.start) if sc else None,
        "rent_check": _rent_check(hh, sc),
        "contribution_stops": _contribution_stops(hh, sc),
        "additional_outflow_first_month": (care_rows[0]["net"] - absorbed) if care_rows else 0.0,
        "gross_burden_first_month": care_rows[0]["gross_burden"] if care_rows else 0.0,
        "net_burden_avg_in_sim": (sum(r["net"] for r in care_rows) / len(care_rows)) if care_rows else 0.0,
        "net_burden_max_in_sim": max((r["net"] for r in care_rows), default=0.0),
        "contributions_used": [{"id": c.id, "who": c.who, "monthly": c.monthly, "status": c.status,
                                "end": None if c.end is None else M.fmt(c.end)} for c in used],
        "excluded_contributions": excluded_contributions(sc) if sc else [],
        "threshold_same_condition": threshold,
        "caregiver_quit": None if quit is None else {"who": quit[0], "label": hh.persons[quit[0]].label,
                                                     "last_work_month": M.fmt(quit[1])},
        "purchase_care_threshold": purchase,
        "education_ok": ev["education_ok"],
        "retirement_ok": ev["retirement_ok"],
        "liquidity_ok": ev["liquidity_ok"],
        "goals_met": ev["goals_met"],
        "verdict_basis": "보충 이체 후 (월말 CMA ≥ 최소 유동성, 부족분은 같은 달 투자자산에서 이체)",
        "goals_met_without_refill": ev0["goals_met"],
        "first_violation_without_refill": ev0["first_violation_month"],
        "first_violation_month": ev["first_violation_month"],
        "events": ev["events"],
        "retirement_due": ev["summary"]["retirement_due"],
        "retirement_assets_2041_12": ev["summary"]["retirement_financial_assets"],
        "retirement_target_2041_12": ev["summary"]["retirement_target"],
        "long_term_90_ok": h90["ok"], "long_term_95_ok": h95["ok"],
        "long_term_90_surplus": h90["surplus"], "long_term_95_surplus": h95["surplus"],
        "depletion_month": h95["depletion_month"],
        "constraint_violations": violations,
        "goals_failed": failed,
        "additional_conditions": case.additional_conditions,
        "goals_adjusted_or_given_up": case.goals_adjusted,
        "assumption_based": assumption_based,
        "assumption_notes": case.assumption_notes,
        "conditional_not_default_recommendation": case.conditional,
        "care_suitability_note": CARE_SUITABILITY_NOTE if sc else None,
        "parameters": case.parameters,
        "final_choice": "재무설계사와 고객이 판단 (AI·엔진이 자동 결정하지 않음)",
    }


def run_scenarios(hh: Household) -> dict[str, dict]:
    return {sid: outcome(c) for sid, c in build_scenarios(hh).items()}


def scenario_sort_key(sid: str) -> tuple[int, str]:
    """'S2' < 'S2-R' < 'S3' (번호, 꼬리표)."""
    num, _, tail = sid[1:].partition("-")
    return int(num), tail


def ordered(cases: dict) -> dict:
    """S0, S1, S2, S2-R, …, S8 순서 (S7을 나중에 붙여도 번호순)."""
    return dict(sorted(cases.items(), key=lambda kv: scenario_sort_key(kv[0])))
