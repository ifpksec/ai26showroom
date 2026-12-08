"""M4 불일치 항목 검토표 + 보정 지표 (원래 지표는 그대로 두고 옆에 따로).

입력(읽기만): outputs/m4_extraction_report.json, 승인된 정답 JSON, cache/extractions/*.json.
분류 (가) AI 오류 (나) 채점 기준 문제 (다) 정답 자체 문제 의심 — AI 1차 분류, 최종 분류는 사람.

보정 지표 (요청된 두 가지만):
  1) bound: 정답 bound가 비어 있고 정답 값이 숫자면 exact로 간주
  2) value: 텍스트 값(양쪽 다 숫자가 아님)은 원문 포함관계(공백·문장부호 제거 후 한쪽이 다른 쪽에 포함)로 비교
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from ..model import ROOT
from .corpus import load_answer
from .schema import parse_number, with_defaults

REPORT = ROOT / "outputs" / "m4_extraction_report.json"
# 원래 지표(①)는 정답 v4로 채점됐다. 검토표 #1~#89 번호를 고정하려고 v4 사본으로 짝짓는다 (정답 v5는 answers/).
V4_DIR = ROOT / "data" / "consultations" / "answers_v4"
CACHE = ROOT / "cache" / "extractions"
A, B, C = "(가) AI 오류", "(나) 채점 기준 문제", "(다) 정답 자체 문제 의심"
DIMS = ["value", "status", "period", "tax_basis", "scope"]
EMPTY_LIKE = {None, "unknown", "none", ""}
PREFERENCE_FIELDS = {"retirement_age_head", "retirement_age_spouse", "min_liquidity_preference"}  # 개인 희망·선호

# (상담, field, 차원) → (분류, 사유). 규칙으로 정해지지 않는 항목만 여기 적는다 (AI 1차 판단).
TRIAGE: dict[tuple[str, str, str], tuple[str, str]] = {
    ("C01", "salary_spouse_net", "status"): (A, "바로 앞 문장이 '한 달에 560'으로 같은 맥락의 월 실수령 — 확정 진술인데 미확정으로 낮춤"),
    ("C01", "salary_spouse_net", "period"): (A, "같은 맥락(가구주 '한 달에 560')상 월 금액 — unknown으로 둠"),
    ("C01", "salary_spouse_net", "value"): (B, "값 360은 같음. period 불일치 때문에 월 환산이 안 돼 값 오답으로 중복 집계"),
    ("C01", "mother_pension", "value"): (A, "'몇십만 원 정도'의 '몇십'을 값으로 넣음 — 숫자가 아닌 표현은 값을 비워야 함"),
    ("C01", "mother_pension", "period"): (C, "C01 원문에 '월'이 없음 ('국민연금이 조금 나오시는데') — 정답 monthly는 다른 상담(C03 '월 52') 맥락"),
    ("C01", "mother_pension", "tax_basis"): (C, "연금 세전·세후가 원문에 없음 — unknown도 타당. 정답 na와 unknown의 기준 정리 필요"),
    ("C01", "mortgage_rate", "period"): (B, "금리 4.5%에 period를 annual로 볼지 na로 볼지 채점 기준이 없음"),
    ("C01", "mother_pension", "attr:bound"): (B, "정답 값이 비어 있어(금액 미확정) bound 비교 대상이 아님 — '몇십만 원 정도'의 approx 자체는 타당"),
    ("C01", "mortgage_remaining_term", "attr:bound"): (B, "'7년 반'은 정확한 기간 — 정답이 텍스트 값이라 보정 규칙(숫자 → exact)에서 빠짐. 채점 기준상 exact와 같은 뜻"),
    ("C01", "ltc_grade", "attr:effective_start"): (C, "'지난달에 2등급 판정' → AI는 판정 시점(2026-09)을 시작으로 표시. 등급 효력 시작으로 볼 수 있어 정답 null 재검토"),
    ("C02", "child_university_planned_entry_year", "status"): (A, "계획 연도 2028은 확정 진술 (재수 가능성은 실제 입학 연도 항목으로 분리하는 것이 팀 기준)"),
    ("C02", "child_university_planned_entry_year", "attr:change_type"): (A, "재수 가능성을 계획 연도의 변화 속성으로 붙임 — 팀 기준은 실제 입학 연도 항목을 따로 둠"),
    ("C02", "child_university_entry_year", "missing"): (A, "실제 입학 연도(재수 가능성) 항목 누락"),
    ("C02", "education_path", "missing"): (A, "교육 경로(재수·군 복무) 항목 누락 — 군 복무는 field=other로 따로 뺌 (근거 문구 불일치 오류도 남)"),
    ("C03", "mother_pension", "tax_basis"): (C, "'통장 보니까 월 52만 원 들어오더라고요' — 입금액이라 세후로도 볼 수 있음. 정답 na 재검토"),
    ("C03", "mother_contribution", "period"): (C, "'얼마를 쓰실지는 아직이에요' — 금액도 주기도 없음. 정답 monthly는 원문 밖 가정"),
    ("C03", "sibling_contribution", "attr:agreement"): (C, "'매형이랑도 상의해 봐야 한대요' — C05의 같은 상황(매형 동의 전)은 정답이 not_agreed. C03 정답 null과 기준 불일치"),
    ("C04", "goal_priority_head", "status"): (A, "개인 우선순위는 confirmed가 팀 기준 (가구 합의 안 됨은 household 항목에서 표시)"),
    ("C04", "goal_priority_spouse", "status"): (A, "개인 우선순위는 confirmed가 팀 기준"),
    ("C04", "goal_priority_head", "attr:agreement"): (B, "개인(individual) 항목에 agreement를 매길지 기준 없음 — 정답은 household 항목에만 not_agreed"),
    ("C04", "goal_priority_spouse", "attr:agreement"): (B, "개인(individual) 항목에 agreement를 매길지 기준 없음"),
    ("C04", "retirement_age_spouse", "status"): (A, "'저도 60까지는 다니려고요' — 정답은 확정 진술. 의도 표현('-려고요')이라 사람 판단 필요"),
    ("C04", "min_liquidity_preference", "status"): (A, "'6개월치는 항상 통장에 있었으면 좋겠어요' — 희망 수준 자체는 명확한 진술"),
    ("C05", "retirement_age_head", "status"): (A, "60세 은퇴는 confirmed, 재고용은 별도 조건부 항목이 팀 기준 (v3)"),
    ("C05", "retirement_age_head", "attr:potential_change_from"): (C, "재고용 가능성('내년에 공지')을 은퇴 연령의 변화 가능성으로도 볼 수 있음 — 별도 항목 방식과 둘 다 가능"),
    ("C05", "retirement_age_head", "attr:change_type"): (C, "위와 같음"),
    ("C05", "reemployment_until_62", "attr:bound"): (C, "'62세까지' — C03 '480만 원까지'는 정답이 upper. 같은 '까지'인데 정답 비어 있음"),
    ("C05", "reemployment_until_62", "attr:potential_change_from"): (C, "'내년에 공지가 나온대요' → 2027 확정 여부 결정 시점. 정답 null 재검토"),
    ("C05", "reemployment_until_62", "attr:change_type"): (C, "위와 같음"),
    ("C05", "sibling_contribution", "attr:change_type"): (A, "매형 동의 미정은 agreement 문제 — 금액 변화 가능성(change_type) 진술은 없음"),
    ("C07", "mother_pension", "status"): (A, "'연금 52만 원 중에' — 금액은 명확 (C03에서도 확정)"),
    ("C07", "mother_pension", "period"): (C, "C07 원문에 '월'이 없음 — 정답 monthly는 C03 맥락"),
    ("C07", "mother_pension", "tax_basis"): (C, "세전·세후 원문에 없음 — unknown도 타당"),
    ("C07", "mother_pension", "value"): (B, "값 52는 같음. period 불일치 때문에 값 오답으로 중복 집계"),
    ("C07", "mother_contribution", "status"): (A, "'30만 원은 요양비로 쓰시겠다고 하셨어요' — 어머니 본인 의사 표시 (정답 confirmed·agreed)"),
    ("C07", "mother_contribution", "period"): (C, "C07 원문에 '월'이 없음 — 정답 monthly는 맥락(연금 월 지급) 추론"),
    ("C07", "mother_contribution", "value"): (B, "값 30은 같음. period 불일치 때문에 값 오답으로 중복 집계"),
    ("C07", "mother_contribution", "attr:agreement"): (A, "어머니가 쓰시겠다고 했으므로 agreed — unknown으로 둠"),
    ("C07", "sibling_contribution_end", "attr:change_type"): (B, "종료 시점 항목에 change_type·agreement를 매길지 기준 없음 ('일단 계속 보내준다')"),
    ("C07", "sibling_contribution_end", "attr:agreement"): (B, "위와 같음"),
    ("C09", "care_cost_client_share", "attr:cost_basis"): (C, "102가 공단 부담 뺀 금액이므로 고객 몫도 after_ltc_benefit — 정답 null 재검토"),
    ("C09", "care_cost_home", "scope"): (A, "'집에서 모시면 … 140만 원 넘게' — 분담 전 전체 비용(family_total). unknown은 보수적이지만 오답"),
    ("C10", "care_mode_preference_mother", "status"): (A, "개인 선호는 confirmed가 팀 기준 (가구 결정 미정은 care_mode 항목)"),
    ("C10", "care_mode_preference_head", "status"): (A, "개인 선호는 confirmed가 팀 기준 (잠정 판단은 certainty=tentative로 표시)"),
    ("C10", "care_mode_preference_head", "attr:agreement"): (B, "개인(individual) 항목에 agreement를 매길지 기준 없음"),
}


# 정답에 없는 추출 항목 (지표에는 안 들어감) — AI 1차 분류
EXTRA_TRIAGE = {
    ("C01", "other"): (B, "어머니 나이 80 — 스키마에 해당 필드가 없어 other로 뺌"),
    ("C02", "other"): (A, "군 복무는 education_path에 넣어야 함. 값 '군 복무'가 원문('군대도 다녀와야')과 달라 근거 검증 오류"),
    ("C04", "other"): (B, "배우자의 '학자금대출' 언급 — 스키마에 해당 필드 없음"),
    ("C08", "sibling_contribution_end"): (A, "'내후년'을 종료 항목으로 만듦 — 팀 기준(v3)은 분담 항목의 변화 가능성으로만 표시"),
    ("C09", "sibling_contribution"): (C, "'누나네랑 어머니 연금에서 나오는 걸 빼면' — 분담 존재 언급(금액 미정). 정답에 항목 없음 재검토"),
    ("C09", "mother_contribution"): (C, "위와 같음"),
}


def extra_rows(report: dict | None = None) -> list[dict]:
    report = report or json.loads(REPORT.read_text(encoding="utf-8"))
    out = []
    for cid, c in report["evaluation"]["per_consultation"].items():
        gold_fields = {g["field"] for g in load_answer(cid, V4_DIR)["items"]}
        pred = json.loads((CACHE / f"{cid}.json").read_text(encoding="utf-8"))["extraction"]["items"]
        for x in pred:
            if x.get("field") not in gold_fields:
                cat = EXTRA_TRIAGE.get((cid, x["field"]), ("미분류", "AI 1차 분류 없음 — 사람이 판단"))
                out.append({"cid": cid, "field": x["field"], "pred": f"{x['value'] or '(빈 값)'} · {x['status']}",
                            "category": cat[0], "reason": cat[1], "pred_evidence": _ev(x)})
    return out


# 사람 최종 분류 (6차 결정, 검토자 팀원 B, 승인 팀원 A). 여기 없는 번호는 AI 1차 분류에 '동의'.
HUMAN_REVIEWER, HUMAN_APPROVER = "팀원 B", "팀원 A"
SCOPE_GAP = ("scope 정의 확인 결과 (나) 유지 — 추출 지시문(llm.py)에서 individual/household는 의견·선호용으로만 정의되고 "
             "금액 scope(family_total/client_share/sibling/mother)에는 개인 소득·재고용용 값이 없음 (스키마 공백)")
HUMAN_FINAL: dict[int, tuple[str, str]] = {
    9: (A, "(다)→(가): 판정 시점을 effective_start로 넣은 것은 AI 오류 — 정답 null 유지"),
    48: (A, "(다)→(가): 재고용 가능성은 별도 항목(reemployment_until_62)이 팀 기준 — 은퇴 연령에 변화 속성을 붙인 것은 AI 오류"),
    49: (A, "(다)→(가): 위와 같음"),
    52: (A, "(다)→(가): 재고용 항목 자체가 가능성 — 변화 속성을 겹쳐 붙인 것은 AI 오류"),
    53: (A, "(다)→(가): 위와 같음"),
    66: (A, "(나)→(가): 원문 '일단 계속 보내준다'에 변화 가능성 없음 — change_type 미정은 AI 오류"),
    67: (A, "(나)→(가): 종료 시점 항목에 합의 속성을 붙인 것은 AI 오류"),
    1: (B, SCOPE_GAP), 6: (B, SCOPE_GAP), 50: (B, SCOPE_GAP), 56: (B, SCOPE_GAP), 58: (B, SCOPE_GAP),
    60: (B, SCOPE_GAP), 62: (B, SCOPE_GAP),
}


def final_classification(rows: list[dict]) -> list[dict]:
    """rows(review_rows 순서, #1부터)에 사람 최종 분류를 붙인다. changed = AI 1차와 최종이 다름."""
    out = []
    for i, r in enumerate(rows, 1):
        if i in HUMAN_FINAL:
            cat, note = HUMAN_FINAL[i]
            out.append({**r, "no": i, "final": cat, "final_note": note, "reviewed": True, "changed": cat != r["category"]})
        else:
            out.append({**r, "no": i, "final": r["category"], "final_note": "동의", "reviewed": False, "changed": False})
    return out


def _norm_text(s: str) -> str:
    return re.sub(r"[\s.,!?'\"~·…()\[\]-]", "", s or "")


def text_contains(g: str, p: str) -> bool:
    """텍스트 값 포함관계 비교 — 양쪽 다 숫자가 아니고 비어 있지 않을 때만."""
    if not g or not p or parse_number(g) is not None or parse_number(p) is not None:
        return False
    a, b = _norm_text(g), _norm_text(p)
    return bool(a and b) and (a in b or b in a)


def bound_adjusted(gold_bound, gold_value: str):
    return "exact" if gold_bound is None and parse_number(gold_value or "") is not None else gold_bound


def _rule(cid: str, field: str, dim: str, r: dict, g: dict, p: dict | None) -> tuple[str, str] | None:
    if (cid, field, dim) in TRIAGE:
        return TRIAGE[(cid, field, dim)]
    if dim == "attr:bound":
        gb, pb = r["attrs"]["bound"]
        if bound_adjusted(gb, r["gold_value"]) == pb:
            return B, "정답 bound 비어 있음 + 숫자 값 → exact로 보면 일치 (보정 지표 1)"
    if dim.startswith("attr:"):
        gv, pv = r["attrs"][dim[5:]]
        if gv in EMPTY_LIKE and pv in EMPTY_LIKE:
            return B, f"정답 null과 예측 '{pv}'는 둘 다 '정보 없음' — 같은 뜻으로 채점해야 함"
    if dim == "value" and text_contains(r["gold_value"], r["pred_value"] or ""):
        return B, "텍스트 값이 원문 포함관계로 같음 (보정 지표 2)"
    if dim == "scope" and p is not None and {g["scope"], p["scope"]} == {"household", "individual"}:
        if field in PREFERENCE_FIELDS:
            return C, "개인의 희망·선호 — 스키마상 개인 선호는 individual. 정답 household 재검토"
        return B, "개인 소득·사실 항목에 household/individual 중 무엇을 쓸지 스키마 정의가 모호"
    if dim == "scope" and p is not None and {g["scope"], p["scope"]} == {"mother", "household"}:
        return B, "돌봄 시작·기간이 어머니(mother) 사항인지 가구(household) 사항인지 기준 모호"
    return None


def _ev(item: dict | None) -> str:
    return " / ".join(item["evidence"]) if item else "(추출 없음)"


def review_rows(report: dict | None = None) -> list[dict]:
    report = report or json.loads(REPORT.read_text(encoding="utf-8"))
    out = []
    for cid, c in report["evaluation"]["per_consultation"].items():
        gold = load_answer(cid, V4_DIR)
        pred = json.loads((CACHE / f"{cid}.json").read_text(encoding="utf-8"))["extraction"]
        for r, g in zip(c["rows"], gold["items"]):
            assert r["field"] == g["field"]
            g = with_defaults(g)
            p = next((with_defaults(x) for x in pred["items"] if x.get("field") == g["field"]), None) if r["found"] else None
            dims = ["missing"] if not r["found"] else \
                [d for d in DIMS if r[f"{d}_ok"] is False] + [f"attr:{a}" for a, (x, y) in r["attrs"].items() if x != y]
            for d in dims:
                if d == "missing":
                    gv, pv = g["value"] or "(빈 값)", "(항목 없음)"
                elif d.startswith("attr:"):
                    gv, pv = (str(v) for v in r["attrs"][d[5:]])
                else:
                    gv, pv = str(g[d]), str(p[d])
                cat = _rule(cid, g["field"], d, r, g, p) or ("미분류", "AI 1차 분류 없음 — 사람이 판단")
                out.append({"cid": cid, "field": g["field"], "dim": d, "gold": gv, "pred": pv, "category": cat[0],
                            "reason": cat[1], "gold_evidence": _ev(g), "pred_evidence": _ev(p)})
    return out


def adjusted_metrics(report: dict | None = None) -> dict:
    """원래 지표와 보정 지표 (value_accuracy, bound 정확도만 보정)."""
    report = report or json.loads(REPORT.read_text(encoding="utf-8"))
    rows = [r for c in report["evaluation"]["per_consultation"].values() for r in c["rows"]]
    o = report["evaluation"]["overall"]
    vrows = [r for r in rows if r.get("value_scored", True)]  # 7차: 요약 표현 값은 값 채점 제외
    v_adj = sum(bool(r["value_ok"] or (r["found"] and text_contains(r["gold_value"] or "", r["pred_value"] or "")))
                for r in vrows)
    pairs = [(bound_adjusted(r["attrs"]["bound"][0], r["gold_value"] or ""), r["attrs"]["bound"][1])
             for r in rows if r["found"]]
    pairs = [x for x in pairs if x[0] is not None]  # 7차: (보정 후에도) 정답이 비어 있으면 채점하지 않음
    return {
        "value_accuracy": {"original": o["value_accuracy"], "adjusted": v_adj / len(vrows),
                           "adjusted_n": f"{v_adj}/{len(vrows)}"},
        "bound": {"original": o["attribute_accuracy"]["bound"], "original_n": o["attribute_counts"]["bound"],
                  "adjusted": sum(g == p for g, p in pairs) / len(pairs) if pairs else None,
                  "adjusted_n": f"{sum(g == p for g, p in pairs)}/{len(pairs)}"},
    }


def unsupported_numbers(report: dict | None = None) -> list[dict]:
    """근거 없는 숫자 = 근거 검증 오류 중 숫자 관련(number_not_in_evidence 등)."""
    report = report or json.loads(REPORT.read_text(encoding="utf-8"))
    out = []
    for cid, v in report["validation"].items():
        for it in v["items"]:
            for e in it["errors"]:
                out.append({"cid": cid, "field": it["field"], "error": e,
                            "numeric": e.startswith("number_not_in_evidence")})
    return out
