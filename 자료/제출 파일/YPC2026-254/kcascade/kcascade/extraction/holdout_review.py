"""미공개 평가(H01~H06) 불일치 항목 + AI 1차 분류 — 보고서 재료용 (점수는 바꾸지 않는다).

입력(읽기만): outputs/holdout/run_record.json(1회 실행 기록), data/consultations_holdout/answers/, cache/extractions_holdout/.
짝지은 예측은 동결된 평가기(evaluate.pair_items)로 같은 방식으로 다시 찾아 근거 원문만 붙인다.
분류 (가) AI 오류 (나) 채점 기준 문제 (다) 정답 자체 문제 의심 — AI 1차, 최종 분류는 사람.
"""
from __future__ import annotations

import json

from ..model import ROOT
from .corpus import load_answer
from .evaluate import pair_items
from .holdout import HOLDOUT_DIR, RUN_RECORD
from .mismatch import A, B, C

CACHE = ROOT / "cache" / "extractions_holdout"

# (상담, 정답 index, 차원) → (분류, 사유). AI 1차 판단 — 미공개 결과를 본 뒤 작성했으며 점수에는 반영하지 않는다.
TRIAGE: dict[tuple[str, int, str], tuple[str, str]] = {
    ("H01", 0, "status"): (A, "배우자가 '견적 받았다'를 같은 상담 안에서 바로 정정 — 200은 인터넷 가격(추정)이라 needs_confirmation. "
                              "모순은 '견적 수령 여부' 쪽이며 금액 자체를 conflicting으로 둔 것은 AI 오류"),
    ("H01", 1, "status"): (B, "정답 '견적 수령 여부(미수령)'는 AI가 200 항목의 conflicting으로 묶어 별도 항목이 없음. 1:1 짝짓기에서 "
                              "그 근거 문장을 가진 예측이 이미 #200과 짝지어져, 근거가 일부만 겹치는 다른 150 예측과 짝지어짐 (짝짓기 한계)"),
    ("H01", 1, "period"): (B, "위와 같음 — 엉뚱한 예측과 짝지어져 생긴 불일치"),
    ("H01", 2, "status"): (C, "'150만 원까지만 썼으면 좋겠어요'는 가구주 개인 희망의 명확한 진술 — 개발셋 기준(개인 선호 진술은 confirmed)과 "
                              "정답 needs_confirmation이 다름. 부부 금액이 갈려 가구 기준으로는 미확정이라 사람 판단 필요 (잘못된 확정률 1건)"),
    ("H02", 1, "missing"): (B, "'공단 부담 포함 여부 미확인'을 AI는 90 항목의 cost_basis=unknown 속성으로 표현 — 정답은 별도 항목. 항목 분할 기준 차이"),
    ("H02", 2, "period"): (C, "'내 연금에서 30만 원 보태기로' — 원문에 '월' 없음. 6차 정답 v5 기준(C07: '월'이 없으면 unknown)과 정답 monthly가 다름"),
    ("H02", 2, "value"): (B, "값 30은 같음. period 불일치 때문에 월 환산이 안 돼 값 오답으로 중복 집계"),
    ("H02", 3, "missing"): (B, "'이번 달 실제 사용액 미확인'을 AI는 mother_contribution(needs_confirmation)의 근거로 묶음 — 항목 분할 기준 차이"),
    ("H02", 4, "missing"): (B, "'연금 전부 쓸 수는 없다'를 AI는 mother_contribution 근거와 mother_pension 항목으로 표현. 개발셋 C03 정답도 같은 "
                              "진술을 mother_contribution 근거로 묶음 — 항목 분할 기준 차이"),
    ("H03", 2, "status"): (A, "'세전은 450만 원' — 명확한 진술(개발셋 C06 기준 confirmed). 미확정으로 낮춤"),
    ("H03", 3, "status"): (A, "'통장에는 360만 원 들어와요' — 명확한 진술. 미확정으로 낮춤"),
    ("H03", 4, "status"): (A, "개인 우선순위 진술은 confirmed가 개발셋 기준 (부부 불일치는 household 항목에서)"),
    ("H03", 4, "evidence"): (A, "값 '주택대출 조기상환'이 원문에 그대로 없음 — 원문 표기 그대로 옮기라는 지시 위반 (근거 검증 오류)"),
    ("H03", 5, "status"): (A, "개인 우선순위 진술은 confirmed가 개발셋 기준"),
    ("H03", 5, "evidence"): (A, "값 '당장 쓸 수 있는 돈(등록금·비상금) 확보'가 원문 요약 — 근거 검증 오류"),
    ("H04", 2, "evidence"): (A, "근거 문장에 없는 '첫해'를 effective_start로 붙임 (속성 근거 없음)"),
    ("H04", 3, "missing"): (B, "'실견적 확인 안 함'을 AI는 250 항목의 needs_confirmation·근거로 묶음 — 항목 분할 기준 차이"),
    ("H04", 4, "status"): (A, "'일단 내후년 입학하는 걸 기준으로 준비' — 계획 연도 진술은 confirmed가 개발셋 기준(C02)"),
    ("H05", 3, "missing"): (B, "배우자의 '웬만하면 안 건드렸으면'을 AI는 goal_priority_spouse로, 정답은 other로 둠 — field가 달라 짝이 안 됨. "
                              "정답 field 매핑(Claude 제안·사람 확인)과 AI의 field 선택 차이"),
    ("H05", 4, "missing"): (B, "'1,000만 원을 무조건 빼겠다는 건 아니다'를 AI는 1,000(upper) 항목의 근거로 묶음 — 항목 분할 기준 차이"),
    ("H06", 3, "status"): (A, "어머니 개인 선호 진술은 confirmed가 개발셋 기준(C10)"),
}
# 정답과 짝이 없는 예측의 근거 검증 오류 (근거 통과율에 반영됨)
EXTRA_TRIAGE: dict[tuple[str, str], tuple[str, str]] = {
    ("H03", "other"): (A, "값 '투자 적립 유지 희망(가구주)'이 원문 요약 — 근거 검증 오류"),
    ("H05", "goal_priority_head"): (A, "값이 두 발화를 이어 붙인 요약 — 원문에 그대로 없음 (근거 검증 오류)"),
}
DIM_KO = {"missing": "항목 누락", "value": "값", "status": "status", "period": "월/연", "evidence": "원문 근거"}


def load_record() -> dict:
    return json.loads(RUN_RECORD.read_text(encoding="utf-8"))


def _ev(item: dict | None) -> str:
    return " / ".join(item["evidence"]) if item else "(짝 없음)"


def review_rows(rec: dict | None = None) -> list[dict]:
    rec = rec or load_record()
    out = []
    for cid, c in rec["evaluation"]["per_consultation"].items():
        gold = load_answer(cid, HOLDOUT_DIR / "answers")
        preds = json.loads((CACHE / f"{cid}.json").read_text(encoding="utf-8"))["extraction"]["items"]
        valid = [it["valid"] for it in rec["validation"][cid]["items"]]
        pairs = pair_items(gold["items"], preds, valid)
        for gi, (row, g) in enumerate(zip(c["rows"], gold["items"])):
            assert row["field"] == g["field"]
            p = preds[pairs[gi]] if gi in pairs else None
            if not row["found"]:
                dims = ["missing"]
            else:
                dims = [d for d in ("value", "status", "period") if row[f"{d}_ok"] is False
                        and not (d == "value" and not row["value_scored"])]
                if row["evidence_valid"] is False:
                    dims.append("evidence")
            for d in dims:
                cat, why = TRIAGE.get((cid, gi, d), ("미분류", "AI 1차 분류 없음 — 사람이 판단"))
                gv = {"missing": g.get("value") or "(빈 값)", "value": g.get("value"), "status": g["status"],
                      "period": g.get("period"), "evidence": "—"}[d]
                pv = "(항목 없음)" if p is None else {"missing": "", "value": p["value"], "status": p["status"],
                                                     "period": p["period"],
                                                     "evidence": "; ".join(row.get("validation_errors") or [])}[d]
                out.append({"cid": cid, "gi": gi, "field": g["field"], "label": (g.get("note") or "").replace(
                    "팀원 B 항목명: ", ""), "dim": d, "gold": gv, "pred": pv, "category": cat, "reason": why,
                    "gold_evidence": _ev(g), "pred_evidence": _ev(p)})
    return out


def extra_errors(rec: dict | None = None) -> list[dict]:
    """짝이 없는 예측 중 근거 검증 오류가 난 것."""
    rec = rec or load_record()
    out = []
    for cid, c in rec["evaluation"]["per_consultation"].items():
        gold = load_answer(cid, HOLDOUT_DIR / "answers")
        preds = json.loads((CACHE / f"{cid}.json").read_text(encoding="utf-8"))["extraction"]["items"]
        vitems = rec["validation"][cid]["items"]
        used = set(pair_items(gold["items"], preds, [it["valid"] for it in vitems]).values())
        for j, it in enumerate(vitems):
            if j not in used and it["errors"]:
                cat, why = EXTRA_TRIAGE.get((cid, it["field"]), ("미분류", "AI 1차 분류 없음 — 사람이 판단"))
                out.append({"cid": cid, "field": it["field"], "errors": it["errors"], "category": cat, "reason": why,
                            "pred_evidence": _ev(preds[j])})
    return out
