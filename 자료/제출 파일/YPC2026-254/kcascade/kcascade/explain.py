"""AI 모듈 C — 재무적 위험과 대안 설명 (설계서 Ⅵ). 템플릿 우선, LLM은 선택.

설명에 나오는 숫자는 엔진 산출값(facts)에서만 온다. check_amounts 가 설명문의 모든 숫자·연월을 facts와 대조한다:
  - 설명문에 소수 d자리로 쓴 숫자 n 은 어떤 fact 값 v 를 소수 d자리로 반올림한 값과 같아야 한다
  - YYYY-MM 연월은 facts 의 연월 목록에 있어야 한다
  - 'S1', 'A4' 같은 식별자 속 숫자는 금액으로 보지 않는다
LLM 설명은 facts JSON 만 받아 문장을 쓰고, 같은 검사를 통과하지 못하면 버리고 템플릿을 쓴다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
from pathlib import Path

from .model import ROOT
from .scenarios import KEY_QUESTION

MONTH_RE = re.compile(r"(?<!\d)(\d{4})-(\d{2})(?!\d)")
NUM_RE = re.compile(r"(?<![A-Za-z\d.,])\d[\d,]*(?:\.\d+)?")


def _fmt(v: float) -> str:
    """설명문 금액 표기: 1,000 이상은 정수(쉼표), 미만은 소수 첫째 자리 (정수면 소수점 없음)."""
    if abs(v) >= 1000:
        return f"{v:,.0f}"
    r = round(v, 1)
    return f"{r:.0f}" if r == int(r) else f"{r:.1f}"


# ---------- facts ----------

def facts_from(outcome: dict, alternatives: list[dict] | None = None) -> dict:
    """설명에 쓸 수 있는 숫자·연월 (엔진 산출값만)."""
    nums = {
        "net_burden_first_month": outcome["net_burden_first_month"],
        "gross_burden_first_month": outcome["gross_burden_first_month"],
        "net_burden_max_in_sim": outcome["net_burden_max_in_sim"],
        "retirement_assets_2041_12": outcome["retirement_assets_2041_12"],
        "retirement_target_2041_12": outcome["retirement_target_2041_12"],
        "retirement_gap": outcome["retirement_target_2041_12"] - outcome["retirement_assets_2041_12"],
        "long_term_95_surplus": outcome["long_term_95_surplus"],
        "spouse_age_90": 90, "spouse_age_95": 95,
    }
    for key in ("care_formula_first_month",):  # 엔진이 만든 산식 문자열 속 중간값
        for i, tok in enumerate(NUM_RE.findall(MONTH_RE.sub(" ", outcome.get(key) or ""))):
            nums[f"{key}#{i}"] = float(tok.replace(",", ""))
    for j, cs_ in enumerate(outcome.get("contribution_stops") or []):
        for k in ("monthly", "net_before", "net_after", "net_before_2026_price", "net_after_2026_price", "price_year"):
            nums[f"stop{j}_{k}"] = cs_[k]
    rc = outcome.get("rent_check")
    if rc:
        for i, tok in enumerate(NUM_RE.findall(MONTH_RE.sub(" ", rc["text"]))):
            nums[f"rent_check#{i}"] = float(tok.replace(",", ""))
        months_extra = [rc["rent_start"]] if rc["rent_start"] else []
    else:
        months_extra = []
    for i, tok in enumerate(NUM_RE.findall(KEY_QUESTION)):  # 핵심 질문 문장의 고정 표현 ('50대')
        nums[f"key_question#{i}"] = float(tok)
    for k, v in (outcome.get("parameters") or {}).items():  # 케이스 자체의 엔진 매개변수 (예: A8 단축 12·24개월)
        if isinstance(v, (int, float)) and not isinstance(v, bool):
            nums[f"param_{k}"] = v
    nums["allowance_absorbed"] = outcome["allowance_absorbed_first_month"]
    nums["additional_outflow"] = outcome["additional_outflow_first_month"]
    if outcome["threshold_same_condition"] is not None:
        nums["threshold"] = outcome["threshold_same_condition"]
        nums["over_threshold"] = outcome["net_burden_first_month"] - outcome["threshold_same_condition"]
    if outcome["care_duration_months"] is not None:
        nums["care_duration_months"] = outcome["care_duration_months"]
    for c in outcome["contributions_used"]:
        nums[f"contribution_{c['id']}"] = c["monthly"]
    if outcome["purchase_care_threshold"] is not None:
        nums["purchase_care_threshold"] = outcome["purchase_care_threshold"]
    months = {outcome["first_violation_month"], outcome["care_start"], outcome["depletion_month"],
              outcome["retirement_due"]}
    months |= {e["month"] for e in outcome["events"]}
    months |= set(months_extra)
    months |= {m for cs_ in outcome.get("contribution_stops") or [] for m in (cs_["last_month"], cs_["first_month_without"])}
    months |= {c["end"] for c in outcome["contributions_used"]}
    if outcome["caregiver_quit"]:
        months.add(outcome["caregiver_quit"]["last_work_month"])
    for a in alternatives or []:
        p = a["parameters"]
        key = a["id"].split("-")[-1]
        months |= {p[k] for k in ("reduce_start", "reduce_end", "leave_start", "leave_end") if p.get(k)}
        for k in ("monthly_cut", "monthly_moved", "head_retire_age", "spouse_retire_age", "assumed_monthly_total"):
            if k in p:
                nums[f"{key}_{k}"] = p[k]
        if "student_loan_share" in p:
            nums[f"{key}_student_loan_pct"] = p["student_loan_share"] * 100
            nums[f"{key}_college_living_cut_pct"] = p["college_living_cut_ratio"] * 100
        add = p.get("additional_needed", {})
        if add.get("value"):
            nums[f"{key}_additional_needed"] = add["value"]
        for k in ("weekend_caregiver_days", "extended_weekend_caregiver_days", "extended_net_first_month", "leave_months",
                  "first_months", "extension_months"):
            if k in p:
                nums[f"{key}_{k}"] = p[k]
        if "income_ratio" in p:
            nums[f"{key}_income_pct"] = p["income_ratio"] * 100
            nums[f"{key}_hours_before"], nums[f"{key}_hours_after"] = p["weekly_hours"]
        if a["threshold_same_condition"] is not None:
            nums[f"{key}_threshold"] = a["threshold_same_condition"]
    nums = {k: float(v) for k, v in nums.items() if v is not None}
    return {"numbers": nums, "months": sorted(m for m in months if m)}


# ---------- 금액 일치 검사 (K12) ----------

def check_amounts(text: str, facts: dict) -> dict:
    months_found = MONTH_RE.findall(text)
    bad_months = [f"{y}-{m}" for y, m in months_found if f"{y}-{m}" not in facts["months"]]
    body = MONTH_RE.sub(" ", text)
    bad_nums = []
    tokens = NUM_RE.findall(body)
    for tok in tokens:
        clean = tok.replace(",", "")
        d = len(clean.split(".")[1]) if "." in clean else 0
        n = float(clean)
        if not any(abs(round(v, d) - n) < 1e-9 or abs(round(abs(v), d) - n) < 1e-9 for v in facts["numbers"].values()):
            bad_nums.append(tok)
    return {"ok": not bad_months and not bad_nums, "unmatched_numbers": bad_nums, "unmatched_months": bad_months,
            "n_numbers": len(tokens), "n_months": len(months_found)}


# ---------- 템플릿 설명 ----------

GOAL_KO = {"liquidity": "최소 유동성", "education": "교육자금(등록금 납부)", "retirement_gap": "은퇴 후 소득공백 구간 유동성",
           "retirement_target": "은퇴목표(2041-12 금융자산)"}
ALT_KO = {"A1": "지출 조정", "A2": "저축 배분 변경", "A3": "교육자금 마련 방식 변경", "A4": "은퇴 시점 조정",
          "A5": "가족 분담 조건 변경", "A6": "간병퇴직 대신 돌봄 서비스 구매", "A7": "가족돌봄휴직",
          "A8": "가족돌봄 근로시간 단축(12 + 연장 24개월, 연장 조건부)", "A8N": "가족돌봄 근로시간 단축 12개월(연장 불승인)"}


def template_explanation(outcome: dict, alternatives: list[dict] | None = None) -> str:
    o, f = outcome, _fmt
    lines = [f"[{o['id']} {o['name']}]"]
    if o["care_mode"] == "-":
        lines.append(f"핵심 질문: {KEY_QUESTION}")
        lines.append(f"돌봄충격 이전 기준선입니다. 2041-12 예상 금융자산 {f(o['retirement_assets_2041_12'])}만원이 "
                     f"은퇴목표 {f(o['retirement_target_2041_12'])}만원(배우자 90세까지 필요액)을 "
                     + ("충족합니다." if o["retirement_ok"] else "밑돕니다."))
        return "\n".join(lines)
    t = o["threshold_same_condition"]
    head = f"고객 가구의 첫 달 순돌봄비는 월 {f(o['net_burden_first_month'])}만원"
    if o["care_duration_months"]:
        head += f"({o['care_mode']}, {o['care_duration_months']}개월 가정)"
    if t is not None:
        over = o["net_burden_first_month"] - t
        head += (f"으로, 같은 조건에서 감당 가능한 월 최대 순돌봄비(임계점) {f(t)}만원을 "
                 + (f"{f(over)}만원 넘습니다." if over > 0 else "넘지 않습니다."))
        if over > 0 and o["goals_met"]:
            head += (" 다만 전체 경로 시뮬레이션 판정은 목표 충족인 경계선입니다 (임계점은 만원 단위 정수라 소수점 이하 차이로"
                     " 엇갈림). 판정은 전체 경로 기준을 따릅니다.")
    else:
        head += "입니다."
    lines.append(head)
    if o.get("care_formula_first_month"):
        lines.append(f"산식(첫 달): {o['care_formula_first_month']}.")
    if o.get("rent_check"):
        lines.append(f"어머니 집 임대 성사 조건부(어머니 분담으로 반영): {o['rent_check']['text']}.")
    for cs_ in o.get("contribution_stops") or []:
        lines.append(f"분담 중단: {cs_['text']}.")
    if o["allowance_absorbed_first_month"]:
        add = o["additional_outflow_first_month"]
        lines.append(f"기존 가계 대비 추가 현금유출은 월 {f(add)}만원입니다 (순돌봄비 {f(o['net_burden_first_month'])} − "
                     f"돌봄으로 흡수된 어머니 용돈 {f(o['allowance_absorbed_first_month'])} = {f(add)}"
                     + ("; 분담이 돌봄비를 넘어 기존보다 지출이 줄어듦" if add < 0 else "") + ").")
    q = o["caregiver_quit"]
    if q:
        ev = next((n for n in o["assumption_notes"] if n.startswith("상담 근거:")), None)
        if ev:
            lines.append(ev.split(" — ")[0] + ". 상담에는 간병퇴직 의사가 나오지 않았고, 아래는 간병퇴직을 선택할 경우의 고위험 스트레스 시나리오입니다.")
        lines.append(f"가정(상담 근거 없음): {q['label']}가 {q['last_work_month']}까지만 일하고 돌봄을 위해 퇴직합니다(간병퇴직). "
                     "근로소득·국민연금 가입·퇴직급여 근속이 이 달에 끝나고, 재취업·실업급여·가족돌봄휴직은 반영하지 않았습니다.")
    if o["purchase_care_threshold"] is not None:
        lines.append(f"간병퇴직 대신 간병인을 더 써도 월 순돌봄비가 {f(o['purchase_care_threshold'])}만원 이하면 "
                     f"교육·은퇴·유동성 목표를 충족합니다 ({q['label'] if q else '배우자'} 계속 근무 조건의 금액 임계점).")
    if o["contributions_used"]:
        lines.append("분담 반영: " + ", ".join(f"{c['who']} 월 {f(c['monthly'])}만원" for c in o["contributions_used"])
                     + " — 사람이 승인한 시나리오 가정이며 확정값이 아닙니다.")
    if o["excluded_contributions"]:
        lines.append("미확정 분담(" + ", ".join(c["who"] for c in o["excluded_contributions"])
                     + ")은 계산에 넣지 않았습니다.")
    if o["goals_met"]:
        lines.append("교육·은퇴·유동성 목표를 모두 지킵니다.")
    else:
        risk = [GOAL_KO.get(e["goal"], e["goal"]) for e in o["events"]]
        lines.append(f"위험해진 목표: {', '.join(dict.fromkeys(risk))}. 첫 위반 시점은 {o['first_violation_month']}입니다.")
        if not o["retirement_ok"]:
            gap = o["retirement_target_2041_12"] - o["retirement_assets_2041_12"]
            why = (f"{q['label']} 간병퇴직으로 근로소득이 끊기고 국민연금·퇴직급여가 줄어" if q
                   else "돌봄 기간의 순돌봄비가 매월 현금흐름에서 빠져")
            lines.append(f"원인: {why} 2041-12 예상 금융자산이 "
                         f"{f(o['retirement_assets_2041_12'])}만원으로 은퇴목표 {f(o['retirement_target_2041_12'])}만원보다 "
                         f"{f(gap)}만원 적습니다.")
    if not o["long_term_95_ok"]:
        lines.append(f"배우자 95세 기준 장기 노후자금은 {f(-o['long_term_95_surplus'])}만원 부족합니다"
                     + (f" (고갈 예상 {o['depletion_month']})." if o["depletion_month"] else "."))
    if alternatives:
        protect, partial = [], []
        for a in alternatives:
            key = a["id"].split("-")[-1]
            p = a["parameters"]
            desc = ALT_KO.get(key, a["name"])
            if (key == "A1" and p.get("monthly_cut") == 0) or (key == "A4" and p.get("no_change")):
                continue  # 기준이 이미 충족 → 감축 0·연기 불필요 대안은 나열하지 않음
            if key == "A1" and p.get("monthly_cut"):
                desc += f"(비필수지출 월 {f(p['monthly_cut'])}만원 감축)"
            elif key == "A2":
                desc += f"(연금계좌 적립 월 {f(p['monthly_moved'])}만원을 투자자산으로)"
            elif key == "A3":
                desc += f"(등록금 {f(p['student_loan_share'] * 100)}% 학자금대출 — 조건부)"
            elif key == "A4":
                ages = {"head": f"가구주 {p['head_retire_age']}세", "spouse": f"배우자 {p['spouse_retire_age']}세"}
                if a["caregiver_quit"]:
                    ages.pop(a["caregiver_quit"]["who"])
                desc += f"({'·'.join(ages.values())} 은퇴)"
            elif key == "A7":
                desc += (f"(돌봄 초기 {f(p['leave_months'])}개월 무급 휴직, 그동안 주말 간병인 0일 → 복귀 후 "
                         f"{f(p['weekend_caregiver_days'])}일)")
            elif key in ("A8", "A8N"):
                desc += (f"({p['reduce_start']}~{p['reduce_end']} 주 {f(p['weekly_hours'][0])} → {f(p['weekly_hours'][1])}시간, 근로소득 "
                         f"{f(p['income_ratio'] * 100)}%, 주말 간병인 {f(p['weekend_caregiver_days'])}일)")
            elif key == "A6":
                desc += (f"(퇴직하지 않고 주말 간병인 월 {f(p['weekend_caregiver_days'])}일 구매, 포기 목표 없음; "
                         f"주말 전부 {f(p['extended_weekend_caregiver_days'])}일로 늘려도 순부담 "
                         f"{f(p['extended_net_first_month'])}만원 — " + ("충족" if p["extended_goals_met"] else "미충족") + ")")
            elif key == "A5":
                add = p.get("additional_needed", {}).get("value")
                desc += f"(가정 분담 월 {f(p['assumed_monthly_total'])}만원" + (
                    f" + 추가 월 {f(add)}만원 필요)" if add else ")")
            (protect if a["goals_met"] else partial).append(desc)
        if protect and o["goals_met"]:
            lines.append("현재도 목표를 지키므로 대안은 여유를 늘리는 참고용입니다: " + "; ".join(protect) + ".")
        elif protect:
            lines.append("목표를 지키는 대안: " + "; ".join(protect) + ".")
        if partial:
            lines.append("단독으로는 부족한 대안: " + "; ".join(partial) + ".")
    confirm = []
    if o["excluded_contributions"]:
        confirm.append("누나·어머니 분담액")
    if o["care_duration_months"]:
        confirm.append("돌봄기간")
    if o["assumption_based"]:
        confirm.append("시나리오 가정 분담액의 실제 확정")
    if q:
        confirm.append(f"{q['label']}의 퇴직 의사·시점, 직장 가족돌봄휴직 제도, 간병 사유 실업급여")
    confirm.append("장기요양 제도값 고시 원문")
    lines.append("추가 확인 필요: " + ", ".join(confirm) + ".")
    if o["care_suitability_note"]:
        lines.append("돌봄 적합성은 사람 판단입니다 — 비용이 낮다는 이유로 시설을 자동 추천하지 않습니다.")
    lines.append("최종 선택은 재무설계사와 고객이 합니다.")
    return "\n".join(lines)


# ---------- 선택: LLM 설명 (키 있으면) ----------

MODEL = "claude-opus-5-5"
CACHE_DIR = ROOT / "cache" / "explanations"
LLM_SYSTEM = """당신은 AFPK 재무설계사를 돕는 설명 작성자다. 주어진 facts(계산 엔진 산출값)와 템플릿 설명만 근거로,
고객에게 보여줄 한국어 설명을 5~8문장으로 쓴다.
규칙: 새 숫자를 계산하거나 만들지 않는다. 숫자는 facts.numbers 값만, 1,000 이상은 쉼표 정수, 1,000 미만은 소수 첫째 자리까지 그대로 쓴다.
연월은 facts.months 에 있는 것만 쓴다. 대안을 대신 선택하지 않는다. 재가·시설 선택은 사람 판단이라고 밝힌다."""


def _facts_hash(facts: dict, template: str) -> str:
    return hashlib.sha256(json.dumps({"f": facts, "t": template}, sort_keys=True, ensure_ascii=False).encode()).hexdigest()


def llm_explanation(key: str, facts: dict, template: str, client=None, cache_dir: Path = CACHE_DIR) -> dict:
    """반환: text, source(live|cache|template), check, notes. 검사 실패 시 템플릿으로 대체."""
    notes = []
    h = _facts_hash(facts, template)
    path = cache_dir / f"{key}.json"
    text, source = None, None
    if client is not None or os.environ.get("ANTHROPIC_API_KEY"):
        try:
            if client is None:
                import anthropic
                client = anthropic.Anthropic()
            resp = client.beta.messages.create(
                model=MODEL, max_tokens=4000, betas=["server-side-fallback-2026-07-01"], fallbacks="default",
                output_config={"effort": "medium"}, system=LLM_SYSTEM,
                messages=[{"role": "user", "content": json.dumps({"facts": facts, "template": template},
                                                                 ensure_ascii=False)}])
            if resp.stop_reason in ("refusal", "max_tokens"):
                raise RuntimeError(f"stop_reason={resp.stop_reason}")
            text = next(b.text for b in resp.content if b.type == "text")
            source = "live"
            cache_dir.mkdir(parents=True, exist_ok=True)
            path.write_text(json.dumps({"text": text, "meta": {
                "live_api_call": True, "model_requested": MODEL, "model_served": getattr(resp, "model", None),
                "facts_sha256": h, "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds")}},
                ensure_ascii=False, indent=2), encoding="utf-8")
        except Exception as e:  # noqa: BLE001
            notes.append(f"실시간 설명 실패: {type(e).__name__}: {e}")
    if text is None and path.exists():
        rec = json.loads(path.read_text(encoding="utf-8"))
        if rec.get("meta", {}).get("live_api_call") and rec["meta"].get("facts_sha256") == h:
            text, source = rec["text"], "cache"
        else:
            notes.append("캐시가 현재 엔진 결과와 다르거나 실제 호출 결과가 아님 — 재생 거부")
    if text is None:
        return {"text": template, "source": "template", "check": check_amounts(template, facts), "notes": notes}
    chk = check_amounts(text, facts)
    if not chk["ok"]:
        notes.append(f"LLM 설명 금액 불일치 {chk['unmatched_numbers'] + chk['unmatched_months']} → 템플릿 사용")
        return {"text": template, "source": "template", "check": check_amounts(template, facts), "notes": notes,
                "rejected_llm_text": text}
    return {"text": text, "source": source, "check": chk, "notes": notes,
            "display_label": "저장된 결과 재생" if source == "cache" else "실시간 AI 설명"}
