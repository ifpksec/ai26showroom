"""정답 대비 추출 정확도·잘못된 확정률 (CLAUDE.md M4, 설계서 Ⅶ-2).

사람이 승인한 정답만 쓴다 (corpus.approved_answers). 정답 항목과 예측 항목은 field로 짝짓는다.

지표:
  field_recall               : 정답 항목 중 같은 field를 추출한 비율
  value_accuracy             : 정답 항목 중 값이 맞은 비율 (금액은 결정론적 월·만원 환산 후 비교)
  status_accuracy            : 정답 항목 중 status가 맞은 비율
  period/tax_basis/scope_acc : 짝지어진 항목 중 월·연 / 세전·세후 / 가족전체·본인부담 구분이 맞은 비율
  false_confirmation_rate    : 정답이 confirmed가 아닌 항목 중 AI가 confirmed로 올린 비율 (핵심 안전 지표)
  false_confirm_share        : AI가 confirmed로 낸 짝지어진 항목 중 정답은 미확정인 비율
  evidence_valid_rate        : 예측 항목 중 원문 근거·숫자 검증을 통과한 비율
  attribute_accuracy         : 4차 3-1 속성별 정확도 (bound, effective_start/end, potential_change_from, change_type,
                               agreement, cost_basis). 분모 = 짝지어진 항목 중 정답이나 예측에 그 속성 값이 있는 것.
                               시점 속성은 상담일 기준 결정론적 환산(normalized_*) 후 비교. evidence_verified·input_approved는
                               사람 전용이라 평가하지 않는다.

7차 보완 (미공개 평가 전, 일반 규칙):
  짝짓기   : 같은 field의 정답이나 예측이 여러 개면(특히 other) 정답 근거와 예측 근거의 겹침으로 1:1 짝짓기.
             겹침 = 공백·문장부호를 뺀 문자열의 최장 공통 부분문자열 길이 / 둘 중 짧은 쪽 길이. 겹침 0이면 짝 없음(누락).
             field별 정답·예측이 각각 하나 이하면 기존 방식(근거 검증 통과 우선)과 같다.
  미채점   : 정답의 tax_basis·scope가 비어 있으면(null·키 없음) 그 정확도의 분모에서 뺀다. unit이 비어 있으면 값 비교에
             예측 unit을 쓴다. 속성도 정답이 비어 있으면 분모에서 뺀다.
  요약 표현: 정답 값이 숫자가 아니고 정답 근거 원문에 그대로 없으면(사람의 요약 표현) 값 정확도 분모에서 뺀다.
             짝짓기·status·월/연·근거는 그대로 채점한다.
"""
from __future__ import annotations

import re

from .schema import RAW_TEXT_ATTRS, normalize_when, parse_number, to_manwon, to_monthly_manwon, with_defaults
from .validate import validate_extraction


def value_match(g: dict, p: dict) -> bool:
    if not g.get("unit"):  # 정답이 단위를 안 적었으면 예측 단위로 해석 (7차)
        g = {**g, "unit": p.get("unit")}
    gv, pv = (g.get("value") or "").strip(), (p.get("value") or "").strip()
    gm, pm = to_monthly_manwon(gv, g["unit"], g["period"]), to_monthly_manwon(pv, p["unit"], p["period"])
    if gm is not None and pm is not None:
        return abs(gm - pm) < 1e-6
    gw, pw = to_manwon(gv, g["unit"]), to_manwon(pv, p["unit"])
    if gw is not None and pw is not None:
        return abs(gw - pw) < 1e-6 and g["period"] == p["period"]
    gn, pn = parse_number(gv), parse_number(pv)
    if gn is not None and pn is not None:
        return abs(gn - pn) < 1e-9
    return gv == pv


ATTRS = ["bound", "effective_start", "effective_end", "potential_change_from", "change_type", "agreement", "cost_basis"]


def _consult_month(text: str) -> str | None:
    m = re.search(r"일시:\s*(\d{4})-(\d{2})-\d{2}", text)
    return f"{m.group(1)}-{m.group(2)}" if m else None


def attr_values(g: dict, p: dict, month: str | None) -> dict:
    """속성별 (정답, 예측) — 시점 속성은 환산값."""
    g, p = with_defaults(g), with_defaults(p)
    out = {}
    for a in ATTRS:
        if a in RAW_TEXT_ATTRS and month:
            out[a] = (normalize_when(g[a], month) or g[a], normalize_when(p[a], month) or p[a])
        else:
            out[a] = (g[a], p[a])
    return out


_PUNCT = re.compile(r"[\s.,!?'\"~·…()\[\]{}<>:;/\\-]")


def _norm(s: str) -> str:
    return _PUNCT.sub("", s or "")


def lcs_len(a: str, b: str) -> int:
    """최장 공통 부분문자열 길이 (연속)."""
    best, prev = 0, [0] * (len(b) + 1)
    for ca in a:
        cur = [0] * (len(b) + 1)
        for j, cb in enumerate(b, 1):
            if ca == cb:
                cur[j] = prev[j - 1] + 1
                best = max(best, cur[j])
        prev = cur
    return best


def evidence_overlap(g: dict, p: dict) -> float:
    """정답 근거와 예측 근거의 겹침 (0~1): 공백·문장부호 뺀 최장 공통 부분문자열 / 짧은 쪽 길이."""
    a, b = _norm(" ".join(g.get("evidence") or [])), _norm(" ".join(p.get("evidence") or []))
    return lcs_len(a, b) / min(len(a), len(b)) if a and b else 0.0


def is_summary_value(g: dict) -> bool:
    """사람의 요약 표현 값: 숫자가 아니고 정답 근거 원문에 그대로 없음 → 값 채점 제외 (7차)."""
    val = (g.get("value") or "").strip()
    if not val or parse_number(val) is not None:
        return False
    return _norm(val) not in _norm(" ".join(g.get("evidence") or []))


def pair_items(gold_items: list[dict], pred_items: list[dict], valid: list[bool]) -> dict[int, int]:
    """정답 index → 예측 index (1:1). field별: 정답·예측이 각각 하나 이하면 기존 방식, 아니면 근거 겹침 탐욕 짝짓기."""
    out: dict[int, int] = {}
    for f in dict.fromkeys(g.get("field") for g in gold_items):
        gi = [i for i, g in enumerate(gold_items) if g.get("field") == f]
        pi = [j for j, p in enumerate(pred_items) if p.get("field") == f]
        if not pi:
            continue
        if len(gi) == 1 and len(pi) == 1:
            out[gi[0]] = pi[0]
            continue
        # 겹침 큰 쌍부터 (동률이면 근거 검증 통과 예측 우선, 앞선 항목 우선)
        cand = sorted(((evidence_overlap(gold_items[a], pred_items[b]), valid[b], -a, -b, a, b) for a in gi for b in pi),
                      reverse=True)
        used_g, used_p = set(), set()
        for ov, _, _, _, a, b in cand:
            if ov <= 0:
                break
            if a in used_g or b in used_p:
                continue
            out[a] = b
            used_g.add(a)
            used_p.add(b)
    return out


def compare(gold: dict, pred: dict, text: str) -> dict:
    v = validate_extraction(pred, text)
    month = _consult_month(text)
    preds = pred.get("items", [])
    pairs = pair_items(gold["items"], preds, [v["items"][j]["valid"] for j in range(len(preds))])
    rows = []
    for gi, g in enumerate(gold["items"]):
        if gi not in pairs:
            rows.append({"field": g["field"], "found": False, "gold_status": g["status"], "pred_status": None,
                         "value_ok": False, "value_scored": not is_summary_value(g), "status_ok": False,
                         "period_ok": None, "tax_basis_ok": None,
                         "scope_ok": None, "false_confirm": False, "evidence_valid": None,
                         "gold_value": g.get("value"), "pred_value": None})
            continue
        i = pairs[gi]
        p = preds[i]
        rows.append({
            "field": g["field"], "found": True, "gold_status": g["status"], "pred_status": p["status"],
            "value_ok": value_match(g, p), "value_scored": not is_summary_value(g), "status_ok": g["status"] == p["status"],
            "period_ok": g.get("period") == p.get("period"),
            "tax_basis_ok": None if g.get("tax_basis") is None else g["tax_basis"] == p.get("tax_basis"),
            "scope_ok": None if g.get("scope") is None else g["scope"] == p.get("scope"),
            "evidence_overlap": round(evidence_overlap(g, p), 4),
            "false_confirm": g["status"] != "confirmed" and p["status"] == "confirmed",
            "evidence_valid": v["items"][i]["valid"], "validation_errors": v["items"][i]["errors"],
            "gold_value": g.get("value"), "pred_value": p["value"],
            "attrs": attr_values(g, p, month),
        })
    used = set(pairs.values())
    extra = [it.get("field") for j, it in enumerate(preds) if j not in used]
    return {"rows": rows, "validation": v, "extra_fields": extra}


def _rate(num: int, den: int) -> float | None:
    return None if den == 0 else num / den


def summarize(rows: list[dict], validations: list[dict]) -> dict:
    found = [r for r in rows if r["found"]]
    vrows = [r for r in rows if r.get("value_scored", True)]  # 요약 표현 값 제외 (7차)
    unconf = [r for r in rows if r["gold_status"] != "confirmed"]
    pred_conf = [r for r in found if r["pred_status"] == "confirmed"]
    n_pred = sum(v["n_items"] for v in validations)
    n_pred_valid = sum(v["n_evidence_valid"] for v in validations)
    return {
        "n_gold_items": len(rows),
        "field_recall": _rate(len(found), len(rows)),
        "value_accuracy": _rate(sum(r["value_ok"] for r in vrows), len(vrows)),
        "n_value_scored": len(vrows),
        "status_accuracy": _rate(sum(r["status_ok"] for r in rows), len(rows)),
        "period_accuracy": _rate(sum(r["period_ok"] for r in found), len(found)),
        "tax_basis_accuracy": _rate(sum(bool(r["tax_basis_ok"]) for r in found if r["tax_basis_ok"] is not None),
                                    sum(r["tax_basis_ok"] is not None for r in found)),
        "scope_accuracy": _rate(sum(bool(r["scope_ok"]) for r in found if r["scope_ok"] is not None),
                                sum(r["scope_ok"] is not None for r in found)),
        "n_gold_unconfirmed": len(unconf),
        "false_confirmation_rate": _rate(sum(r["false_confirm"] for r in unconf), len(unconf)),
        "false_confirm_share": _rate(sum(r["false_confirm"] for r in pred_conf), len(pred_conf)),
        "evidence_valid_rate": _rate(n_pred_valid, n_pred),
        # 정답이 비어 있는 속성은 채점하지 않는다 (7차)
        "attribute_accuracy": {a: _rate(sum(gv == pv for gv, pv in (r["attrs"][a] for r in found)
                                            if gv is not None),
                                        sum(r["attrs"][a][0] is not None for r in found)) for a in ATTRS},
        "attribute_counts": {a: sum(r["attrs"][a][0] is not None for r in found) for a in ATTRS},
    }


def evaluate(answers: dict[str, dict], extractions: dict[str, dict], texts: dict[str, str]) -> dict:
    """answers: 승인된 정답만. extractions: id → 추출 JSON (없으면 평가 제외)."""
    per, all_rows, all_val, skipped = {}, [], [], {}
    for cid, gold in answers.items():
        pred = extractions.get(cid)
        if pred is None:
            skipped[cid] = "추출 결과 없음"
            continue
        c = compare(gold, pred, texts[cid])
        per[cid] = {**c, "summary": summarize(c["rows"], [c["validation"]])}
        all_rows += c["rows"]
        all_val.append(c["validation"])
    return {"per_consultation": per, "overall": summarize(all_rows, all_val) if all_rows else None,
            "skipped": skipped, "n_evaluated": len(per)}
