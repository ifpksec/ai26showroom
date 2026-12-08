"""추출 결과 검증 — LLM 출력이든 사람 정답이든 같은 규칙.

errors(사용 불가):
  - evidence_missing      : 원문 근거가 없음
  - evidence_not_in_text  : 근거 인용문이 상담 원문에 그대로 없음 (공백 정규화 후 부분문자열 비교)
  - number_not_in_evidence: 숫자 값이 근거 인용문에 없음 → LLM이 숫자를 계산·생성한 것 (예: 연 480을 월 40으로 환산)
  - text_not_in_evidence  : 문자 값('반', '내후년' 등)이 근거 인용문에 없음
  - schema                : 필드·단위·기간·status·bound·agreement 등이 스키마 밖
  - attr_not_in_evidence  : 시점 속성(effective_start/end, potential_change_from)이 근거 인용문에 원문 그대로 없음
  - human_only            : 사람만 바꾸는 속성(evidence_verified·input_approved)을 AI 출력이 true로 냄
warnings(사람 확인):
  - hedged_confirmed      : confirmed인데 근거(evidence)에 유보 표현("한다고는", "아직", "상의" 등)이 있음
                            (개인 선호 scope=individual은 의견 표현이라 제외, 미래 변화 근거는 change_evidence로 분리)
  - missing_follow_up     : confirmed가 아닌데 추가 질문이 없음
  - duplicate_field       : 같은 필드가 두 번 이상
"""
from __future__ import annotations

import re

from .schema import (AGREEMENTS, BOUNDS, CERTAINTIES, CHANGE_TYPES, COST_BASES, FIELDS, HUMAN_ONLY_ATTRS, ITEM_KEYS, PERIODS,
                     RAW_TEXT_ATTRS, SCOPES, STATUSES, TAX_BASES, UNITS, numbers_in, parse_number, with_defaults)

HEDGES = ["한다고는", "준다고는", "것 같", "아마", "정도", "모르", "아직", "미정", "상의", "확실한 건 아니",
          "대충", "수도 있", "어려울"]


def normalize_ws(s: str) -> str:
    return re.sub(r"\s+", " ", s).strip()


def validate_item(item: dict, text: str, human: bool = False) -> tuple[list[str], list[str]]:
    """human=True: 사람이 승인 속성까지 다룬 항목 (AI 출력·AI 초안은 False)."""
    errors, warnings = [], []
    for k in ITEM_KEYS:
        if k not in item:
            errors.append(f"schema: missing {k}")
    if errors:
        return errors, warnings
    item = with_defaults(item)
    for k, allowed in (("field", list(FIELDS)), ("unit", UNITS), ("period", PERIODS), ("tax_basis", TAX_BASES),
                       ("scope", SCOPES), ("status", STATUSES)):
        if item[k] not in allowed:
            errors.append(f"schema: {k}={item[k]!r}")
    for k, allowed in (("bound", BOUNDS), ("agreement", AGREEMENTS), ("change_type", CHANGE_TYPES), ("cost_basis", COST_BASES),
                       ("certainty", CERTAINTIES)):
        if item[k] is not None and item[k] not in allowed:
            errors.append(f"schema: {k}={item[k]!r}")
    if not human:
        for k in HUMAN_ONLY_ATTRS[:2]:
            if item[k]:
                errors.append(f"human_only: {k}=true (사람만 바꿈)")

    norm_text = normalize_ws(text)
    quotes = [q for q in item["evidence"] if isinstance(q, str) and q.strip()]
    change_quotes = [q for q in item["change_evidence"] or [] if isinstance(q, str) and q.strip()]
    if not quotes:
        errors.append("evidence_missing")
    for q in quotes + change_quotes:
        if normalize_ws(q) not in norm_text:
            errors.append(f"evidence_not_in_text: {q!r}")
    for k in RAW_TEXT_ATTRS:
        if item[k] and not any(item[k] in q for q in quotes + change_quotes):
            errors.append(f"attr_not_in_evidence: {k}={item[k]!r}")

    value = item["value"].strip()
    if value:
        n = parse_number(value)
        if n is not None:
            if not any(abs(n - x) < 1e-9 for q in quotes for x in numbers_in(q)):
                errors.append(f"number_not_in_evidence: {value!r}")
        elif not any(value in q for q in quotes):
            errors.append(f"text_not_in_evidence: {value!r}")

    if item["status"] == "confirmed":
        hits = sorted({h for q in quotes for h in HEDGES if h in q}) if item["scope"] != "individual" else []
        if hits:
            warnings.append(f"hedged_confirmed: {hits}")
    elif not item["follow_up_question"].strip():
        warnings.append("missing_follow_up")
    return errors, warnings


def validate_extraction(extraction: dict, text: str, human: bool = False) -> dict:
    """항목별 결과와 요약. 근거 검증을 통과한 항목만 다음 단계(사람 확인 화면)로 넘긴다."""
    results = []
    seen: dict[str, int] = {}
    for i, item in enumerate(extraction.get("items", [])):
        e, w = validate_item(item, text, human)
        f = item.get("field")
        seen[f] = seen.get(f, 0) + 1
        if seen[f] > 1:
            w.append("duplicate_field")
        results.append({"index": i, "field": f, "errors": e, "warnings": w, "valid": not e})
    n = len(results)
    n_ev = sum(not any(x.startswith(("evidence_", "number_not", "text_not")) for x in r["errors"]) for r in results)
    return {
        "items": results,
        "n_items": n,
        "n_valid": sum(r["valid"] for r in results),
        "n_evidence_valid": n_ev,
        "evidence_valid_rate": None if n == 0 else n_ev / n,
        "n_errors": sum(len(r["errors"]) for r in results),
        "n_warnings": sum(len(r["warnings"]) for r in results),
    }
