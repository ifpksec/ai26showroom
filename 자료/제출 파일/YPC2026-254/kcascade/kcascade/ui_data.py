"""Streamlit 화면용 데이터 계층 (UI 없이 테스트 가능). 계산은 전부 엔진 함수 호출이다.

화면 ① 상담정보 확인 — AI 추출 결과(실시간/저장된 결과 재생/없음), 원문 근거 검증, 정답 초안·승인 상태, 미확정 입력,
                      사람이 입력·승인한 시나리오 가정과 변경 이력 (설계서 Ⅵ AI 모듈 B)
화면 ② 재무진단·돌봄 충격 — 엔진 A·B·C (재무상태표·비율·현금흐름, 임계점, 첫 위반월, 장기 90/95세)
화면 ③ 대안 비교·검증·경보 — 엔진 D + M5 (S0~S8, 대안 A1~A6, 독립 검증, 조기경보, 설명, 교육 경로 민감도)
"""
from __future__ import annotations

import datetime as dt
import json
import os
from pathlib import Path

from . import months as M
from .alerts import r7_from_extraction
from .care import FACILITY, HOME, Contribution, breakdown, excluded_contributions, net_path, scenario_from_household
from .cashflow import simulate
from .diagnosis import diagnose
from .education import PATHS, with_path
from .extraction import llm
from .extraction.corpus import approval_problem, consult_month, consultation_ids, load_answer, load_consultation
from .extraction.schema import FIELDS, normalized_times
from .extraction.validate import validate_extraction
from .longterm import long_term
from .model import ROOT, Household, load_household
from .scenarios import CARE_SUITABILITY_NOTE, outcome, Case
from .stress import evaluate, judge, max_affordable_care_months, max_affordable_net_care_cost

HISTORY_PATH = ROOT / "outputs" / "ui_edit_history.jsonl"
DURATIONS = {"36개월": 36, "60개월": 60, "120개월": 120, "무기한(2041-12까지)": None}
SHARE_MODES = ("미확정 — 0으로 계산", "승인된 시나리오 가정 (누나 40·어머니 30)", "화면에서 입력한 가정 (사람 승인)")
MODE_LABEL = {HOME: "재가", FACILITY: "시설"}


def api_key_present() -> bool:
    return bool(os.environ.get("ANTHROPIC_API_KEY"))


# ---------- 화면 ① ----------

def extraction_view(cid: str, demo: bool, live_client=None) -> dict:
    """demo=True면 캐시만 재생 (실시간 호출 없음)."""
    text = load_consultation(cid)
    run = llm.extract(cid, text, mode="cache" if demo else "auto", client=live_client)
    validation = validate_extraction(run["extraction"], text) if run["extraction"] else None
    answer = load_answer(cid)
    month = consult_month(cid)
    normalized = [{k.replace("normalized_", ""): v for k, v in normalized_times(it, month).items()}
                  for it in (answer["items"] if answer else [])]
    return {"text": text, "run": run, "validation": validation, "answer": answer, "normalized": normalized,
            "answer_status": approval_problem(answer) or "사람 승인됨 (평가에 사용)",
            "field_labels": FIELDS,
            "quit_alerts": r7_from_extraction(run["extraction"], build_household().start)}  # caregiver_quit_intent → R7


def unconfirmed_inputs(hh: Household) -> list[dict]:
    return [{"항목": p, "status": s} for p, s in hh.statuses if s in ("needs_confirmation", "conflicting", "assumed")]


def record_edit(field: str, before, after, reviewer: str, note: str = "", path: Path = HISTORY_PATH) -> dict:
    """사람이 화면에서 바꾼 값의 변경 전후 이력 (설계서 Ⅵ AI 모듈 B). 고객 원본 JSON은 바꾸지 않는다."""
    rec = {"at": dt.datetime.now().isoformat(timespec="seconds"), "field": field, "before": before,
           "after": after, "reviewer": reviewer, "note": note}
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "a", encoding="utf-8") as fh:
        fh.write(json.dumps(rec, ensure_ascii=False) + "\n")
    return rec


def read_history(path: Path = HISTORY_PATH) -> list[dict]:
    if not path.exists():
        return []
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()]


def ui_contributions(sibling: float | None, mother: float | None, reviewer: str, approved: bool) -> list[Contribution]:
    """화면 입력 분담액: 검토자 이름과 승인 체크가 모두 있어야 assumed+approved, 아니면 needs_confirmation (0 반영)."""
    ok = approved and bool(reviewer.strip())
    st = "assumed" if ok else "needs_confirmation"
    out = []
    for cid, who, v in (("sibling", "누나", sibling), ("mother", "어머니(연금)", mother)):
        if v is not None:
            out.append(Contribution(cid, who, float(v), st, ok))
    return out


# ---------- 화면 ② ----------

def build_household(education_path: str = "base") -> Household:
    hh = load_household()
    return hh if education_path == hh.education.path else with_path(hh, education_path)


def build_care(hh: Household, mode: str, duration: int | None, share_mode: str,
               ui_contribs: list[Contribution] | None = None):
    from .scenarios import scenario_contributions
    if share_mode == SHARE_MODES[1]:
        contribs = scenario_contributions(hh)
    elif share_mode == SHARE_MODES[2]:
        contribs = ui_contribs or []
    else:
        contribs = None  # 고객 데이터의 미확정 분담 (0 반영)
    return scenario_from_household(hh, mode, duration=duration, contributions=contribs)


def diagnosis_view(hh: Household, sc=None) -> dict:
    """화면 ② 상단 재무진단. sc(선택한 돌봄 시나리오)를 주면 돌봄비 순부담을 반영한 같은 경로로 진단한다.

    sc=None이면 돌봄 없음(S0) 기본 진단. 화면에는 둘을 구분해 표시한다 (팀원 B 11/16 검토: 같은 화면에
    S0 진단값과 S1 돌봄 분석이 구분 없이 섞이던 문제).
    """
    sim = evaluate(hh, net_path(hh, sc))["sim"] if sc is not None else None
    d = diagnose(hh, sim)
    return {"diagnosis": d, "basis": "선택 돌봄 반영" if sc is not None else "돌봄 없음(S0)", "kpi": {
        "net_worth": d["balance_sheet"]["net_worth"], "income_net": d["cashflow_statement"]["income_net"],
        "household_balance": next(r["value"] for r in d["ratios"] if r["key"] == "household_balance"),
        "emergency_months": d["emergency_fund"]["afpk"]["months"]}}


def shock_view(hh: Household, sc) -> dict:
    f = net_path(hh, sc)
    ev = evaluate(hh, f)
    base = evaluate(hh)
    th = max_affordable_net_care_cost(hh, sc.start, sc.duration, sc.growth)
    j = judge(hh, sc, th)
    months = max_affordable_care_months(hh, sc)
    lt = long_term(hh, ev["sim"], f)
    first = breakdown(hh, sc, sc.start)
    verdict = "충족" if ev["goals_met"] else "초과"
    if ev["goals_met"] and th["value"] is not None and first["net"] > th["value"]:
        verdict = "경계선 (첫 달 기준 초과, 전체 경로 충족)"
    rows = [{"month": r["month"], "월말 현금": r["cash_end"], "최소 유동성": r["min_liquidity"],
             "기준선 월말 현금": b["cash_end"], "순돌봄비": r["extra_outflow"], "liquidity_ok": r["liquidity_ok"]}
            for r, b in zip(ev["sim"].rows, base["sim"].rows)]
    by_duration = []
    for label, d in DURATIONS.items():
        t = max_affordable_net_care_cost(hh, sc.start, d, sc.growth)["value"]
        by_duration.append({"기간": label, "임계점(만원/월)": t})
    absorbed = next(r["allowance_absorbed_by_care"] for r in ev["sim"].rows if r["m"] == sc.start)
    return {"care_first_month": first, "threshold": th, "judge": j, "verdict": verdict, "goals": ev,
            "additional_outflow_first_month": first["net"] - absorbed,
            "max_months": months, "long_term": lt, "rows": rows, "by_duration": by_duration,
            "excluded": excluded_contributions(sc),
            "used": [{"who": c.who, "monthly": c.monthly, "status": c.status} for c in sc.contributions
                     if c.usable], "suitability_note": CARE_SUITABILITY_NOTE}


def path_options() -> dict:
    return dict(PATHS)


def fmt_month(m: int) -> str:
    return M.fmt(m)


def case_outcome(hh: Household, sc) -> dict:
    return outcome(Case("UI", "화면 선택 시나리오", "", hh, sc))


def contribution_timeline() -> list[dict]:
    """화면 ①: 누나·어머니 분담 정보 타임라인 (4차 3-3)."""
    from .report import timeline_rows
    return timeline_rows()

