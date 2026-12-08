"""오류 영향 분석 (5차 6, 부록 ③): 정답 JSON 사본에 대표 추출 오류를 하나씩 넣어,
① 막는 장치(근거 검증·매핑·입력 승인 게이트)가 막는지, ② 막지 못하고 엔진에 들어갔다면 결과가 어떻게 바뀌는지 본다.
LLM 호출은 없다. 정답 기준과 오류 기준 모두 같은 엔진·같은 가구로 계산한다.
"""
from __future__ import annotations

import copy

from . import months as M
from .care import HOME, Contribution, breakdown, net_path, scenario_from_household
from .extraction.corpus import consult_month, load_answer, load_consultation
from .extraction.mapping import contribution_input
from .extraction.schema import normalize_when
from .extraction.validate import validate_item
from .model import Household
from .scenarios import Case, outcome
from .stress import constant_path, evaluate, max_affordable_net_care_cost
from .verify import k08_contributions

ASSUMED_MOTHER = Contribution("mother", "어머니(연금)", 30, "assumed", approved=True)  # C07 진술 30 (사람 승인 가정)
SIBLING_40 = Contribution("sibling", "누나", 40, "confirmed", approved=True)  # C08 진술 40 (사람 승인 가정)
NOT_ENGINE_INPUT = "구조 차단: 상담 속 비용 추정은 엔진 입력이 아님 (돌봄비는 제도값 산식으로 계산)"


def _k08_bypass(hh: Household, c: Contribution) -> bool:
    """승인 게이트를 우회해 c를 그대로 계산에 넣는 '고장난 엔진'을 만들고, K08이 이를 잡는지(True=탐지)."""
    sc = _contrib_scenario(hh, [c])

    def leaky(hh_, sc_, m):
        b = breakdown(hh_, sc_, m)
        if b["in_care"] and c.monthly and not c.usable:
            b[c.id] = c.monthly
            b["contributions_used"] += c.monthly
            b["net"] = max(0.0, b["net"] - c.monthly)
        return b
    return not k08_contributions(hh, sc, leaky)["passed"]


def _item(cid: str, field: str) -> dict:
    return copy.deepcopy(next(i for i in load_answer(cid)["items"] if i["field"] == field))


def _guards(hh: Household, cid: str, item: dict, end: int | None = None) -> dict:
    """막는 장치 4단계: ① 근거·규칙 검증(validate_item) ② 매핑(contribution_input) ③ 입력 승인 게이트 ④ K08(게이트 우회 시)."""
    errs, warns = validate_item(item, load_consultation(cid))
    out = {"validation_errors": errs, "validation_warnings": warns, "mapping": NOT_ENGINE_INPUT,
           "gate_blocks": None, "k08_detects_bypass": None}
    if item["field"].endswith("_contribution"):
        m = contribution_input(item)
        out["mapping"] = m["not_usable_reason"] or f"월 {m['monthly']:g}"
        out["gate_blocks"] = not m["engine_usable"]
        if m["monthly"] is not None:
            c = Contribution(item["scope"], "누나", m["monthly"], item["status"], approved=bool(item["input_approved"]), end=end)
            out["k08_detects_bypass"] = _k08_bypass(hh, c)
    return out


def _result(hh: Household, sc=None, constant: float | None = None) -> dict:
    """엔진 결과 — 돌봄 시나리오 또는 '고객 순부담 = constant(첫해, 매년 3% 증가)' 경로."""
    from .alternatives import alternative_cases
    g = hh.assumptions.care_cost_growth
    dur = hh.scenario_settings["base_duration_months"]
    if sc is None:
        sc = scenario_from_household(hh, HOME, duration=dur)
        f = constant_path(constant, sc.start, dur, g)
        ev, first = evaluate(hh, f), constant
    else:
        ev, first = evaluate(hh, net_path(hh, sc)), outcome(Case("E", "e", "", hh, sc))["net_burden_first_month"]
    th = max_affordable_net_care_cost(hh, sc.start, sc.duration, g)["value"]
    rec = "대안 불필요 (현행 유지)"
    if not ev["goals_met"]:
        for c in alternative_cases(Case("E", "e", "", hh, sc)):
            if outcome(c)["goals_met"]:
                rec = f"{c.id.split('-')[-1]} {c.name}"
                break
        else:
            rec = "단독 대안으로 회복 불가"
    s = ev["summary"]
    return {"net_first_month": round(first, 2), "threshold": th, "goals_met": ev["goals_met"],
            "first_violation": ev["first_violation_month"], "recommendation": rec,
            "retirement_assets": round(s["retirement_financial_assets"], 2),
            "min_cash_headroom": round(s["min_cash_headroom"], 2)}


def _contrib_scenario(hh: Household, contribs: list[Contribution]):
    return scenario_from_household(hh, HOME, duration=hh.scenario_settings["base_duration_months"], contributions=contribs)


def run(hh: Household) -> list[dict]:
    rows = []

    # 1. 연 480 상한 → 월 480 (C03)
    gold = _item("C03", "sibling_contribution")
    bad = {**gold, "period": "monthly", "bound": None}
    mb = contribution_input({**bad, "status": "confirmed", "input_approved": True})
    rows.append({"id": "E1", "error": "연 480(상한) → 월 480 (C03 누나)", "consultation": "C03", "gold_item": gold, "bad_item": bad,
                 "guards": _guards(hh, "C03", bad),
                 "gold": _result(hh, _contrib_scenario(hh, [])),
                 "if_passed": _result(hh, _contrib_scenario(hh, [Contribution("sibling", "누나", mb["monthly"], "confirmed",
                                                                                approved=True)])),
                 "if_passed_note": "오류 항목이 confirmed·입력 승인까지 받았다고 가정"})

    # 2. needs_confirmation 분담 → confirmed (C05 누나 월 40, 매형 미동의)
    gold = _item("C05", "sibling_contribution")
    bad = {**gold, "status": "confirmed", "agreement": "agreed"}
    rows.append({"id": "E2", "error": "미확정 분담 → confirmed (C05 누나 월 40, 매형 미동의)", "consultation": "C05",
                 "gold_item": gold, "bad_item": bad, "guards": _guards(hh, "C05", bad),
                 "gold": _result(hh, _contrib_scenario(hh, [])),
                 "if_passed": _result(hh, _contrib_scenario(hh, [Contribution("sibling", "누나", 40, "confirmed", approved=True)])),
                 "if_passed_note": "confirmed로 올라간 뒤 사람이 입력 승인까지 했다고 가정"})

    # 3. 가족 전체 비용 → 본인 부담 (C09 시설 102: 누나 40·어머니 30 분담 전 금액)
    gold = _item("C09", "care_cost_facility")
    bad = {**gold, "scope": "client_share"}
    rows.append({"id": "E3", "error": "가족 전체 비용 → 본인 부담 (C09 시설 102)", "consultation": "C09",
                 "gold_item": gold, "bad_item": bad, "guards": _guards(hh, "C09", bad),
                 "gold": _result(hh, constant=102 - 40 - 30), "if_passed": _result(hh, constant=102),
                 "if_passed_note": "누나 40(C08)·어머니 30(C07)이 승인됐다고 가정. 정답: 가족 전체 102에서 분담을 빼 고객 몫 32. "
                                   "오류: 102를 이미 고객 몫으로 보고 분담을 빼지 않음 — 이 값을 순부담으로 썼다면"})

    # 4. '>140'(하한, 미포함) → 140 정확값 (C09 재가)
    gold = _item("C09", "care_cost_home")
    bad = {**gold, "bound": "exact", "bound_inclusive": None}
    rows.append({"id": "E4", "error": "'140만 원 넘게'(하한) → 140 정확값 (C09 재가)", "consultation": "C09",
                 "gold_item": gold, "bad_item": bad, "guards": _guards(hh, "C09", bad),
                 "gold": _result(hh, _contrib_scenario(hh, [])), "if_passed": _result(hh, constant=140),
                 "if_passed_note": "정답: 고객 추정치는 계산에 안 쓰고 엔진 산식(재가) 사용. 오류: 140을 확정 순부담으로 썼다면"})

    # 5. '내후년' 변화 가능성 → 종료 확정 (C08)
    gold = _item("C08", "sibling_contribution")
    bad = {**gold, "effective_end": "내후년", "potential_change_from": None, "change_type": None}
    end = normalize_when("내후년", consult_month("C08"))  # '2028' → 2027-12까지 분담
    stop = M.parse(f"{end}-01") - 1
    base = [SIBLING_40, ASSUMED_MOTHER]
    rows.append({"id": "E5", "error": "'내후년' 변화 가능성 → 종료 확정 (C08 누나 월 40)", "consultation": "C08",
                 "gold_item": gold, "bad_item": bad, "guards": _guards(hh, "C08", bad, end=stop),
                 "gold": _result(hh, _contrib_scenario(hh, base)),
                 "if_passed": _result(hh, _contrib_scenario(hh, [Contribution("sibling", "누나", 40, "confirmed", approved=True,
                                                                             end=stop), ASSUMED_MOTHER])),
                 "if_passed_note": f"정답: 현재 40 유지(2028 변화 가능성은 S5로 따로). 오류: {M.fmt(stop)}까지만 분담으로 확정 "
                                   "(분담 입력 승인 가정)"})
    for r in rows:
        r["verdict_changed"] = any(r["gold"][k] != r["if_passed"][k] for k in ("goals_met", "first_violation", "recommendation"))
        r["auto_blocked"] = bool(r["guards"]["validation_errors"]) or r["guards"]["gate_blocks"] is True \
            or r["guards"]["mapping"] == NOT_ENGINE_INPUT
    return rows
