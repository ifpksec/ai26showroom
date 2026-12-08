"""조기경보 규칙 (설계서 Ⅶ-3) — AFPK 6단계(실행 내용·고객 상황 모니터링)와 연결.

경보마다: 규칙, 긴급도, 예상 시점, 기준 시점부터 남은 개월, 원인, 다시 분석해야 하는 입력값.
긴급도(urgency)는 중요도가 아니라 "예상 시점까지 남은 시간"이다: 12개월 이내 high, 36개월 이내 medium,
그 이후 low, 시점이 없는 확인 요청은 info. 먼 시점의 은퇴자금 부족도 대응은 지금부터 필요할 수 있다.
borderline: 첫 달 순부담은 임계점을 넘지만 전체 경로 시뮬레이션 판정은 목표 충족 — 임계점은 만원 단위 정수
(최대 충족 정수)라 소수 순부담과 소수점 이하 차이로 엇갈릴 수 있고, 분담액은 명목 고정이라 경로 모양도 다를 수 있다.
판정은 항상 전체 경로 시뮬레이션을 따른다 (E04).

R1 최소 유동성 미달 예상          R4 돌봄비 급격한 증가 (전월 대비 +20% 이상 또는 임계점 초과)
R2 가까운 교육자금 지급 시점 부족   R5 가족 분담액 중단
R3 은퇴 후 현금흐름·은퇴자금 부족   R6 장기요양등급·급여종류 등 중요 조건 변경·미확정
R7 가족 중 근로자가 돌봄을 이유로 퇴직·휴직을 검토 (간병퇴직 시나리오, 고객 데이터·상담 추출의 caregiver_quit_intent)
"""
from __future__ import annotations

from . import months as M
from .care import breakdown
from .model import Household

SPIKE_RATIO = 0.20


def _sev(lead: int) -> str:
    return "high" if lead <= 12 else "medium" if lead <= 36 else "low"


def _alert(rule, title, month, as_of, cause, inputs, urgency=None):
    lead = None if month is None else M.parse(month) - as_of
    return {"rule": rule, "title": title, "month": month, "lead_months": lead,
            "urgency": urgency or ("info" if lead is None else _sev(max(lead, 0))),
            "cause": cause, "reanalyze_inputs": inputs, "afpk_step": "6단계 실행 내용·고객 상황 모니터링"}


def alerts_for(hh: Household, sc, outcome: dict, rows: list[dict], as_of: int | None = None) -> list[dict]:
    as_of = hh.start if as_of is None else as_of
    out = []
    # R1
    liq = next((r for r in rows if not r["liquidity_ok"]), None)
    if liq:
        out.append(_alert("R1", "최소 유동성 미달 예상", liq["month"], as_of,
                          f"월말 현금 {liq['cash_end']:,.0f}만원 < 최소유동성 {liq['min_liquidity']:,.0f}만원 (투자·연금계좌 보충 후에도)",
                          ["월 순돌봄비", "가족 분담액", "비필수 지출", "최소 유동성 기준"]))
    # R2: 처음으로 교육자금 적립이 모자라 현금에서 메우는 학기, 또는 납부월 유동성 미달
    for r in rows:
        if r["tuition_due"] <= 0:
            continue
        if not r["liquidity_ok"]:
            out.append(_alert("R2", "등록금 납부월 유동성 부족", r["month"], as_of,
                              f"등록금 {r['tuition_due']:,.1f}만원 납부 후 최소 유동성 미달",
                              ["교육자금 적립액", "등록금(학교 유형·장학금)", "월 순돌봄비"]))
            break
        if r["tuition_from_cash"] > 1e-6:
            out.append(_alert("R2", "교육자금 적립 부족 (현금으로 충당)", r["month"], as_of,
                              f"등록금 {r['tuition_due']:,.1f}만원 중 {r['tuition_from_cash']:,.1f}만원을 현금에서 충당",
                              ["교육자금 적립액", "적립 월액"], urgency="info"))
            break
    # R3
    if not outcome["retirement_ok"]:
        out.append(_alert("R3", "은퇴자금 부족 (2041-12 은퇴목표 미달)", outcome["retirement_due"], as_of,
                          f"예상 금융자산 {outcome['retirement_assets_2041_12']:,.0f}만원 < 목표 {outcome['retirement_target_2041_12']:,.0f}만원",
                          ["은퇴 시점", "은퇴 후 생활비 비율", "돌봄기간", "저축 배분"]))
    if outcome["depletion_month"]:
        out.append(_alert("R3", "장기 노후자금 고갈 예상 (배우자 95세 기준)", outcome["depletion_month"], as_of,
                          f"배우자 95세 기준 부족 {-outcome['long_term_95_surplus']:,.0f}만원",
                          ["은퇴 후 생활비", "기대수명 가정", "수익률 가정", "주택 활용(확장 대안)"]))
    out += r7_caregiver_quit(hh, as_of)
    if sc is None:
        return out
    # R4
    threshold = outcome["threshold_same_condition"]
    prev = None
    for i in range(sc.duration or (hh.end - sc.start + 1)):
        m = sc.start + i
        if m > hh.end:
            break
        net = breakdown(hh, sc, m)["net"]
        if prev is not None and prev > 0 and net >= prev * (1 + SPIKE_RATIO):
            out.append(_alert("R4", "돌봄비 급격한 증가", M.fmt(m), as_of,
                              f"고객 순부담 월 {prev:,.1f} → {net:,.1f}만원 (+{net / prev - 1:.0%})",
                              ["돌봄비 구성(수가·비급여)", "가족 분담액"]))
            break
        prev = net
    if threshold is not None and outcome["net_burden_first_month"] > threshold:
        cause = f"첫 달 순부담 {outcome['net_burden_first_month']:,.1f}만원 > 임계점 {threshold}만원"
        if outcome["goals_met"]:
            out.append(_alert("R4", "경계선 (첫 달 기준 초과, 전체 경로 충족)", M.fmt(sc.start), as_of,
                              cause + " — 전체 경로 판정은 교육·은퇴·유동성 충족. 작은 비용 증가에도 판정이 바뀔 수 있음",
                              ["돌봄비 구성", "가족 분담액", "돌봄비 상승률"], urgency="borderline"))
        else:
            out.append(_alert("R4", "순돌봄비가 임계점 초과", M.fmt(sc.start), as_of, cause,
                              ["돌봄 방식", "가족 분담액", "재설계 대안"]))
    # R5
    for c in sc.contributions:
        usable = c.monthly is not None and c.status in ("confirmed", "assumed") and c.approved
        if usable and c.end is not None and c.end < hh.end:
            out.append(_alert("R5", f"가족 분담 중단 ({c.who})", M.fmt(c.end + 1), as_of,
                              f"{c.who} 월 {c.monthly:,.0f}만원 분담이 {M.fmt(c.end)} 이후 끊김 → 고객 순부담 증가",
                              ["가족 분담액·기간", "돌봄 방식", "비필수 지출"]))
    # R6
    base_grade = int(hh.care["ltc_grade"]["value"])
    if sc.grade != base_grade:
        out.append(_alert("R6", "장기요양등급 변경", M.fmt(sc.start), as_of,
                          f"분석 등급 {sc.grade}등급 ≠ 판정 등급 {base_grade}등급",
                          ["장기요양등급", "급여 종류(재가/시설) 적격성", "월 한도액"]))
    for c in sc.contributions:
        if c.status in ("needs_confirmation", "conflicting"):
            out.append(_alert("R6", f"미확정 조건: {c.who} 분담", None, as_of,
                              f"{c.who} 분담 status={c.status} → 0으로 계산 중. 확정되면 재계산",
                              ["가족 분담액"], urgency="info"))
    unconf_policy = sorted(k for k, v in hh.policy.items() if k.startswith("ltc_") and v.status != "confirmed")
    if unconf_policy:
        out.append(_alert("R6", "장기요양 제도값 원문 미확인", None, as_of,
                          f"{len(unconf_policy)}개 제도값 status≠confirmed (매년 1월 고시 개정 시 재확인)",
                          unconf_policy, urgency="info"))
    return out


R7_INPUTS = ["퇴직·휴직 의사와 시점", "가족돌봄휴직(연 90일)·가족돌봄휴가(연 10일) 제도", "간병 사유 실업급여 수급 가능성",
             "돌봄 서비스 구매로 전환 (대안 A6)"]


def r7_caregiver_quit(hh: Household, as_of: int) -> list[dict]:
    """R7: 간병퇴직을 가정한 가구이거나, 고객 데이터의 caregiver_quit_intent 값이 있으면 경보."""
    from .nps import basic_monthly_2026
    out = []
    if hh.caregiver_quit:
        who, last = hh.caregiver_quit
        p = hh.persons[who]
        a = hh.policy["nps_A_value_2026"].value
        lost = ""
        for pen in hh.pensions:
            if pen.owner == who and pen.join_month is not None:
                normal = basic_monthly_2026(a, pen.b_ratio, pen.join_month, p.normal_last_work_month)["monthly_2026"]
                lost = (f", 국민연금 월액(2026 가치) {normal:,.1f} → {pen.formula['monthly_2026']:,.1f}만원")
        out.append(_alert("R7", f"돌봄 사유 퇴직 ({p.label})", M.fmt(last + 1), as_of,
                          f"{p.label} 근로 마지막 달 {M.fmt(last)} → {M.fmt(last + 1)}부터 근로소득 0{lost}, "
                          "퇴직급여 근속 단축. 퇴직 전에 휴직·서비스 구매와 비교 필요", R7_INPUTS))
    intent = hh.care.get("caregiver_quit_intent", {}).get("value")
    if intent:
        out.append(_alert("R7", "돌봄 사유 퇴직·휴직 검토 중 (상담)", None, as_of,
                          f"caregiver_quit_intent = {intent} — 결정 전에 간병퇴직(S8)·서비스 구매(A6)를 재분석",
                          R7_INPUTS, urgency="high"))
    return out


def r7_from_extraction(extraction: dict | None, as_of: int) -> list[dict]:
    """상담 추출 결과에 caregiver_quit_intent 항목(값 있음)이 있으면 R7 경보 (원문 근거 포함)."""
    out = []
    for it in (extraction or {}).get("items", []):
        if it["field"] == "caregiver_quit_intent" and it["value"]:
            out.append(_alert("R7", "돌봄 사유 퇴직·휴직 검토 중 (상담 추출)", None, as_of,
                              f"원문: {' / '.join(it['evidence'])} (status={it['status']}) — 사람 확인 후 S8·A6 재분석",
                              R7_INPUTS, urgency="high"))
    return out
