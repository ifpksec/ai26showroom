"""엔진 D — 재설계 대안 A1~A5 + 간병퇴직 기준(S8) A6 (설계서 Ⅳ, 팀 확정표 3차). 기준 시나리오(가구 + 돌봄)에 대안을 적용해 같은 형식으로 비교.

A1 지출 조정        : 비필수 소비지출 월 감축액 — 목표를 회복하는 최소 정수(만원, 2026 가격) 탐색
A2 저축 배분 변경    : 연금계좌(IRP) 적립을 돌봄 기간 중 투자자산(유동)으로 전환
A3 교육자금 조달 변경 : 등록금 일부를 자녀 명의 학자금대출로, 대학생활비 축소 — 미확정 자금이므로 조건부(기본 권고 제외)
A4 은퇴 시점 조정    : 가구주·배우자 은퇴 1~2년 연기 조합 중 목표를 회복하는 최소 연기
A5 가족 분담 조건 변경: 사람 승인 시나리오 가정 분담 반영 + 목표 회복에 필요한 추가 월 분담액 (동의 없는 강제 아님)
A6 간병퇴직 대신 돌봄 서비스 구매 (간병퇴직 기준 S8에만): 퇴직하지 않고 S1 구조(주말 간병인 구매)로 전환,
   필요 시 주말 간병을 주말 전부로 확대. 포기 목표 없음
A7 가족돌봄휴직 (S8에만): 돌봄 초기 90일 무급 휴직(주말 간병인 0일) 후 복귀해 S1 구조
A8 가족돌봄 근로시간 단축 (S8에만): 돌봄 기간 주 40 → 30시간(근로소득 75%), 주말 간병인 2일

가족 분담 대안은 임계점을 바꾸지 않는다 (가구 감당능력은 그대로, 순부담만 바뀜).
최종 선택은 재무설계사와 고객이 한다.
"""
from __future__ import annotations

import copy

from . import months as M
from .care import Contribution, breakdown, home_uncovered, net_path
from .model import Expense, Household
from .scenarios import Case, outcome, scenario_contributions
from .model import refresh_pensions
from .stress import evaluate, max_affordable_net_care_cost, min_required_int, with_retire_ages, without_caregiver_quit


def _goals_met(hh: Household, sc) -> bool:
    return evaluate(hh, net_path(hh, sc))["goals_met"]


def with_discretionary_cut(hh: Household, cut: float, start: int) -> Household:
    """start부터 비필수 지출 월 cut(기준연도 가격) 감축. 물가·은퇴 후 생활비 비율은 다른 생활비와 똑같이 적용."""
    h = copy.deepcopy(hh)
    if cut:
        h.expenses.append(Expense("a1_discretionary_cut", "비필수지출 감축(대안 A1)", -float(cut), "variable",
                                  False, start, None, "assumed"))
    return h


def with_pension_to_investments(hh: Household) -> Household:
    h = copy.deepcopy(hh)
    for sp in h.savings:
        if sp.to.startswith("pension_"):
            sp.to = "investments"
    return h


def with_education_funding_change(hh: Household, loan_share: float, living_cut: float) -> Household:
    h = copy.deepcopy(hh)
    h.education.annual_tuition_base *= 1 - loan_share
    for e in h.expenses:
        if e.id == "child_college_living":
            e.monthly *= 1 - living_cut
    return h


def a1_spending(hh: Household, base: Case) -> Case:
    sc = base.care
    cap = hh.scenario_settings["a1_max_cut_monthly"]
    r = min_required_int(lambda x: _goals_met(with_discretionary_cut(hh, x, sc.start), sc), cap)
    cut = r["value"] if r["value"] is not None else cap
    if cut == 0:
        note = "추가 지출 감축 불필요 (기준 시나리오가 이미 목표 충족)"
    else:
        note = (f"비필수지출(여가·외식·경조사) 월 {cut}만원(2026 가격) 감축, {M.fmt(sc.start)}부터 계속 "
                "(2041 이후 노후 생활비에도 반영되어 은퇴목표도 함께 낮아짐)"
                + ("" if r["value"] is not None else f" — 상한 {cap}만원까지 줄여도 단독으로는 목표 미회복"))
    return Case(f"{base.id}-A1", "지출 조정", "비필수 소비지출 감축", with_discretionary_cut(hh, cut, sc.start), sc,
                base=base.id, assumption_notes=list(base.assumption_notes),
                additional_conditions=["가계부 기반 지출 통제 실행 (분기별 점검)"],
                goals_adjusted=[note], parameters={"monthly_cut": cut, "search": r, "cap": cap})


def a2_savings(hh: Household, base: Case) -> Case:
    h = with_pension_to_investments(hh)
    moved = sum(sp.monthly for sp in hh.savings if sp.to.startswith("pension_"))
    return Case(f"{base.id}-A2", "저축 배분 변경", "연금계좌 적립 → 투자자산(유동) 전환", h, base.care, base=base.id,
                assumption_notes=list(base.assumption_notes),
                additional_conditions=["IRP·연금저축 세액공제 감소분은 모형에 미반영 — 세후 효과 별도 확인"],
                goals_adjusted=[f"연금계좌 월 {moved:.0f}만원 적립 중단 (노후 연금화 비중 축소, 55세 전 인출 제약 회피)"],
                parameters={"monthly_moved": moved})


def a3_education(hh: Household, base: Case) -> Case:
    ss = hh.scenario_settings
    share, cut = ss["a3_student_loan_share"], ss["a3_college_living_cut_ratio"]
    h = with_education_funding_change(hh, share, cut)
    return Case(f"{base.id}-A3", "교육자금 마련 방식 변경", "등록금 일부 학자금대출 + 대학생활비 축소", h, base.care,
                base=base.id, conditional=True,
                assumption_notes=list(base.assumption_notes) + [
                    "학자금대출·장학금은 확정 자금이 아님 — 조건부 비교, 기본 권고안에서 제외 (설계서 Ⅰ-2 목표 A)"],
                additional_conditions=[f"등록금의 {share:.0%}를 자녀 명의 학자금대출로 조달 (승인·자녀 상환 동의 필요)",
                                       "장학금 수혜 시 대출 축소"],
                goals_adjusted=[f"자녀 대학생활비 지원 {cut:.0%} 축소", "자녀 본인 부채 발생"],
                parameters={"student_loan_share": share, "college_living_cut_ratio": cut})


def a4_retirement(hh: Household, base: Case) -> Case:
    tried = []
    chosen = None
    cur = (hh.persons["head"].retire_age, hh.persons["spouse"].retire_age)
    if _goals_met(hh, base.care):  # 기준 시나리오가 이미 충족이면 연기 불필요 (현행 은퇴연령 유지)
        tried.append({"head_retire_age": cur[0], "spouse_retire_age": cur[1], "goals_met": True})
        chosen = cur
    options = hh.scenario_settings["a4_retire_age_options"]
    if hh.caregiver_quit:  # 간병퇴직한 사람의 은퇴연령은 의미 없음 → 그 사람 연령이 현행인 조합만
        q = 0 if hh.caregiver_quit[0] == "head" else 1
        options = [o for o in options if o[q] == cur[q]]
    for ha, sa in ([] if chosen else options):
        ok = _goals_met(with_retire_ages(hh, ha, sa), base.care)
        tried.append({"head_retire_age": ha, "spouse_retire_age": sa, "goals_met": ok})
        if ok:
            chosen = (ha, sa)
            break
    ha, sa = chosen or tuple(options[-1])
    ages = {"head": f"가구주 {ha}세", "spouse": f"배우자 {sa}세"}
    kept = ""
    if hh.caregiver_quit:
        q, qm = hh.caregiver_quit
        ages.pop(q)
        kept = f", {hh.persons[q].label}는 {M.fmt(qm)} 간병퇴직 유지"
    who = "·".join(ages.values())
    if chosen == cur:
        msg = f"은퇴 연기 불필요 — {who} 유지{kept} (기준 시나리오가 이미 목표 충족)"
    else:
        msg = f"{who} 은퇴 (기본 60세{kept})" + ("" if chosen else " — 최대 연기로도 단독 목표 미회복")
    return Case(f"{base.id}-A4", "은퇴 시점 조정", "가구주·배우자 은퇴 1~2년 연기", with_retire_ages(hh, ha, sa),
                base.care, base=base.id, assumption_notes=list(base.assumption_notes),
                additional_conditions=["재고용·정년연장 가능 여부와 건강 상태 확인",
                                       "연기 기간 급여는 현재 급여 상승 경로 유지 가정"],
                goals_adjusted=[msg], parameters={"head_retire_age": ha, "spouse_retire_age": sa, "tried": tried,
                                                  "no_change": chosen == cur})


def a5_family(hh: Household, base: Case) -> Case:
    sc = base.care
    assumed = scenario_contributions(hh)
    sc_shared = sc.with_(contributions=tuple(assumed))
    hi = hh.scenario_settings["a5_max_contribution_monthly"]

    def need(x: int) -> bool:
        extra = Contribution("a5_extra", "추가 가족 분담(가상)", float(x), "assumed", approved=True)
        return _goals_met(hh, sc.with_(contributions=tuple(assumed) + ((extra,) if x else ())))
    r = min_required_int(need, hi)
    total = sum(c.monthly for c in assumed)
    if r["value"] == 0:
        gap = "승인된 가정 분담만으로 목표 충족"
    elif r["value"] is None:
        gap = f"가정 분담에 월 {hi}만원을 더해도 목표 미충족"
    else:
        gap = f"가정 분담 외 월 {r['value']}만원 추가 분담이 있어야 목표 충족"
    return Case(f"{base.id}-A5", "가족 분담 조건 변경", "누나·어머니 확인된 분담 조건 반영", hh, sc_shared, base=base.id,
                assumption_notes=list(base.assumption_notes) + [
                    f"누나·어머니 분담 월 {total:.0f}만원은 사람이 승인한 시나리오 가정 — 확정 후 재계산 필요"],
                additional_conditions=["누나·어머니의 동의와 분담액 확정 필요 (분담 강제 아님)", gap],
                goals_adjusted=[], parameters={"assumed_monthly_total": total, "additional_needed": r})


def _without_quit_care(hh: Household, base: Case):
    """간병퇴직을 되돌린 가구와 S1 구조(주말 간병인 데이터 값)의 돌봄 시나리오."""
    h = without_caregiver_quit(hh)
    days = h.care["home_uncovered_monthly"]["weekend_caregiver"]["days_per_month"]
    return h, base.care.with_(home_uncovered=home_uncovered(h, days), weekend_caregiver_days=days), days


def a6_buy_care(hh: Household, base: Case) -> Case:
    """간병퇴직(S8) 대신 돌봄 서비스 구매: 퇴직하지 않고(정년까지 근로) 주말 간병인을 산다 = S1 구조.
    추가로 주말 간병을 주말 전부(extended_weekend_caregiver_days)로 늘린 경우도 판정해 둔다."""
    who, quit = hh.caregiver_quit
    ss = hh.scenario_settings
    h, sc, days = _without_quit_care(hh, base)
    ext_days = ss["extended_weekend_caregiver_days"]
    ext = base.care.with_(home_uncovered=home_uncovered(h, ext_days), weekend_caregiver_days=ext_days)
    ext_net = breakdown(h, ext, ext.start)["net"]
    ext_ok = _goals_met(h, ext)
    cap = max_affordable_net_care_cost(h, sc.start, sc.duration, sc.growth)["value"]
    label = h.persons[who].label
    return Case(f"{base.id}-A6", "간병퇴직 대신 돌봄 서비스 구매",
                f"{label} 근로 유지 + 주말 간병인 구매 ({base.id} → S1 구조 전환)", h, sc, base=base.id,
                assumption_notes=[n for n in base.assumption_notes if "근로 마지막 달" not in n and "주말 간병인" not in n]
                + [f"주말 간병인 월 {days:g}일 구매 (S1과 같은 비용 구조)"],
                additional_conditions=[
                    f"{label} 직장의 가족돌봄휴직(연 90일)·가족돌봄휴가(연 10일) 제도 확인 (needs_confirmation)",
                    f"필요 시 주말 간병을 월 {ext_days:g}일(주말 전부)로 확대: 첫 달 순부담 {ext_net:,.1f}만원 — "
                    + ("목표 충족" if ext_ok else "목표 미충족")],
                goals_adjusted=["없음 (포기 목표 없음)"],
                parameters={"weekend_caregiver_days": days, "extended_weekend_caregiver_days": ext_days,
                            "extended_net_first_month": ext_net, "extended_goals_met": ext_ok,
                            "purchase_care_threshold": cap, "quit_month_avoided": M.fmt(quit)})


def a7_family_care_leave(hh: Household, base: Case) -> Case:
    """A7 가족돌봄휴직 (남녀고용평등법 제22조의2): 돌봄 초기 연 90일(≈ a7_leave_months개월) 무급 휴직, 그동안 주말 간병인 0일,
    복귀 후 S1 구조. 국민연금·DB 영향은 단순화(반영 안 함)."""
    who, _ = hh.caregiver_quit
    ss = hh.scenario_settings
    h, sc, days = _without_quit_care(hh, base)
    n = int(ss["a7_leave_months"])
    leave = (sc.start, sc.start + n - 1)
    h.work_adjustments = list(h.work_adjustments) + [(who, leave[0], leave[1], 0.0)]
    refresh_pensions(h)  # 무급 휴직 = 국민연금 납부예외 (가입기간 제외, 추후납부 미반영 — assumed)
    sc = sc.with_(weekend_days_windows=((leave[0], leave[1], 0.0),))
    label = h.persons[who].label
    pol = h.policy["family_care_leave"]
    return Case(f"{base.id}-A7", "가족돌봄휴직", f"{label} 돌봄 초기 휴직 후 복귀 ({base.id} 대안)", h, sc, base=base.id,
                assumption_notes=[n_ for n_ in base.assumption_notes if "근로 마지막 달" not in n_ and "주말 간병인" not in n_]
                + [f"{label} 가족돌봄휴직 {pol.value['family_care_leave_days_per_year']}일 ≈ {n}개월({M.fmt(leave[0])}~"
                   f"{M.fmt(leave[1])}) 무급 가정 — 제도값 {pol.status}",
                   f"휴직 중 주말 간병인 0일({label} 직접 돌봄), 복귀 후 {days:g}일",
                   "국민연금: 무급 휴직 기간은 납부예외로 가입기간에서 제외, 추후납부 미반영 (assumed)",
                   "퇴직금: 휴직 기간은 근속에 포함, 평균임금 산정에서 제외 (needs_confirmation)"],
                additional_conditions=[f"{label} 직장의 가족돌봄휴직 제도 확인 (needs_confirmation)",
                                       "휴직 기간 무급 — 그 기간 생활비는 현금·투자자산에서"],
                goals_adjusted=["없음 (포기 목표 없음)"],
                parameters={"leave_start": M.fmt(leave[0]), "leave_end": M.fmt(leave[1]), "leave_months": n,
                            "unpaid": True, "weekend_caregiver_days_leave": 0.0, "weekend_caregiver_days": days})


def a8_reduced_hours(hh: Household, base: Case, include_in_avg_wage: bool = False, extension: bool = True) -> Case:
    """A8 가족돌봄 근로시간 단축 (같은 법 제22조의3): 원칙 12개월 + 합리적 이유가 있을 때 24개월 연장(조건부) = 36개월.
    주 40 → 30시간, 근로소득 75%(비례), 단축 기간 주말 간병인 2일.
    extension=False → A8-N: 12개월만 승인(연장 불승인), 그 뒤 전일 근무 복귀·주말 간병인 데이터 값(4.5일).
    단축 기간은 퇴직금 근속에 포함, 평균임금 산정에서 제외(기본, needs_confirmation) — include_in_avg_wage=True가 반대 경우.
    국민연금: 단축 기간 기준소득월액 75% → 생애 평균소득 B를 그 비중만큼 낮춤 (model.refresh_pensions)."""
    who, _ = hh.caregiver_quit
    ss = hh.scenario_settings
    h, sc, base_days = _without_quit_care(hh, base)
    before, after = ss["a8_weekly_hours"]
    ratio = after / before
    first, ext = int(ss["a8_first_months"]), int(ss["a8_extension_months"])
    months = first + (ext if extension else 0)
    care_end = sc.start + sc.duration - 1 if sc.duration else h.end
    end = min(sc.start + months - 1, care_end)
    h.work_adjustments = list(h.work_adjustments) + [(who, sc.start, end, ratio)]
    h.db_include_adjusted_wage = include_in_avg_wage
    refresh_pensions(h)
    wd = float(ss["a8_weekend_caregiver_days"])
    sc = sc.with_(weekend_days_windows=((sc.start, end, wd),))
    label = h.persons[who].label
    pol = h.policy["family_care_reduced_hours"]
    cid, name = (f"{base.id}-A8", "가족돌봄 근로시간 단축 (12개월 + 연장 24개월, 연장은 조건부)") if extension else \
        (f"{base.id}-A8N", "가족돌봄 근로시간 단축 12개월 (연장 불승인)")
    nps = next(p for p in h.pensions if p.owner == who).formula
    return Case(cid, name, f"{label} 주 {before} → {after}시간 {M.fmt(sc.start)}~{M.fmt(end)} ({base.id} 대안)", h, sc,
                base=base.id,
                assumption_notes=[n_ for n_ in base.assumption_notes if "근로 마지막 달" not in n_ and "주말 간병인" not in n_]
                + [f"{label} 근로시간 단축 {M.fmt(sc.start)}~{M.fmt(end)}: 주 {before} → {after}시간, 근로소득 {ratio:.0%} "
                   f"(비례, 세후도 같은 비율 — 단순화) — 제도값 {pol.status}",
                   (f"원칙 {first}개월 + 연장 {ext}개월은 합리적 이유가 있을 때만 (조건부)" if extension
                    else f"{first}개월만 승인, 연장 불승인 → {M.fmt(end + 1)}부터 전일 근무 복귀, 주말 간병인 {base_days:g}일"),
                   f"단축 기간 주말 간병인 {wd:g}일 (assumed)",
                   f"국민연금: 단축 기간 기준소득월액 {ratio:.0%} → {nps['b_formula']} (단순 가정)",
                   "단축 기간은 퇴직금 근속에 포함, 평균임금 산정에서 " + ("포함(민감도)" if include_in_avg_wage
                                                                 else "제외(기본, needs_confirmation)")],
                additional_conditions=[f"{label} 직장의 근로시간 단축 제도·기간 확인 (needs_confirmation)"]
                + ([f"연장 {ext}개월은 합리적 이유 인정 시 (조건부)"] if extension else []),
                goals_adjusted=["없음 (포기 목표 없음) — 단축 기간 근로소득 감소"],
                parameters={"reduce_start": M.fmt(sc.start), "reduce_end": M.fmt(end), "weekly_hours": [before, after],
                            "income_ratio": ratio, "weekend_caregiver_days": wd, "first_months": first,
                            "extension_months": ext if extension else 0, "extension_conditional": extension,
                            "db_include_adjusted_wage": include_in_avg_wage})


def a8n_reduced_hours_no_extension(hh: Household, base: Case) -> Case:
    return a8_reduced_hours(hh, base, extension=False)


ALTERNATIVES = (a1_spending, a2_savings, a3_education, a4_retirement, a5_family)
CAREGIVER_ALTERNATIVES = (a6_buy_care, a7_family_care_leave, a8_reduced_hours, a8n_reduced_hours_no_extension)  # 간병퇴직 기준(S8)에만


def alternative_cases(base: Case) -> list[Case]:
    """기준 시나리오의 가구(base.hh)에 대안을 적용. 간병퇴직 기준(S8)에는 A6을 더한다."""
    if base.care is None:
        raise ValueError("대안은 돌봄 시나리오(S1~S8)에 적용한다")
    fns = ALTERNATIVES + (CAREGIVER_ALTERNATIVES if base.hh.caregiver_quit else ())
    return [fn(base.hh, base) for fn in fns]


def run_alternatives(base: Case) -> list[dict]:
    return [outcome(c) for c in alternative_cases(base)]


def s7_redesign(hh: Household, base: Case) -> Case:
    """S7 재설계 조합 예시: 저축 배분 변경(A2) + 그 위에서 필요한 최소 지출 조정(A1). 최종 선택은 사람."""
    h2 = with_pension_to_investments(hh)
    a1 = a1_spending(h2, Case(base.id, base.name, base.purpose, h2, base.care, assumption_notes=base.assumption_notes))
    return Case("S7", "재설계 대안 (A2 저축 배분 + A1 지출 조정)", f"{base.id}에 지출·저축 변경 후 결과 — 조합 예시",
                a1.hh, base.care, base=base.id, assumption_notes=list(base.assumption_notes),
                additional_conditions=a1.additional_conditions + ["IRP·연금저축 세액공제 감소분 미반영"],
                goals_adjusted=a1.goals_adjusted + ["연금계좌 적립을 투자자산으로 전환"],
                parameters={"monthly_cut": a1.parameters["monthly_cut"], "pension_to_investments": True})
