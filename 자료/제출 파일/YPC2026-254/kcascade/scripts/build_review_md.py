"""사람 검토용 한 장짜리 markdown: 상담 원문 + 정답 초안 + 검증 결과 → docs/m4_review.md

    python scripts/build_review_md.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.extraction.corpus import (approval_problem, consult_month, consultation_ids, load_answer,  # noqa: E402
                                        load_consultation)
from kcascade.extraction.schema import FIELDS, normalized_times, with_defaults  # noqa: E402
from kcascade.extraction.validate import validate_extraction  # noqa: E402

FAILURE_CASES = ["금액 미확정", "가족 전체 비용과 본인 부담액 혼동", "월 금액과 연 금액 혼동", "가족 분담액 미확정",
                 "어머니 연금 사용액 미확정", "재무목표의 우선순위 상충", "상담 내용의 변경·모순"]


def _cell(s: str) -> str:
    return str(s).replace("|", "\\|").replace("\n", " ")


def main() -> None:
    ids = consultation_ids()
    answers = {c: load_answer(c) for c in ids}
    out = ["# M4 상담 기록·정답 초안 검토표",
           "",
           "> 모든 상담 기록은 **가상**이다 (실존 인물·기관 아님). 정답은 AI(Claude Code)가 쓴 **draft — 사람 검토 필요** 초안이다.",
           "> 사람이 원문과 대조해 고친 뒤 `python scripts/approve_answer.py <ID> --reviewer \"이름\"` 으로 승인한 정답만 정확도 평가에 쓰인다.",
           "> 이 파일은 `python scripts/build_review_md.py` 로 다시 만든다 (직접 고치지 말고 `data/consultations/answers/*.json` 을 고칠 것).",
           "",
           "## 검토 방법",
           "1. 각 상담 원문을 읽고, 표의 값·단위·월/연·세전/세후·범위·status 가 원문과 맞는지 확인",
           "2. status 기준: confirmed(상담에서 명확히 진술됨 — 증빙 확인·계산 입력 승인과 다름) / needs_confirmation(미정·유보 표현·전언) / conflicting(같은 사람이 같은 상담 안에서 앞뒤로 모순 — 서로 다른 사람의 선호 차이는 needs_confirmation + 미합의) / assumed(추출 단계에선 쓰지 않음)",
           "   속성(4차 3-1): bound(정확/상한/하한/추정), 시점(원문 표기 → 상담일 기준 코드 환산), 변화 가능성, scope(individual 개인 선호 / household 가구 합의), agreement, cost_basis, 증빙 확인·입력 승인(사람만)",
           "3. 값은 원문 표기 그대로 (계산·환산 금지: 연 480 → \"480\" + annual). 빈 값은 원문에 금액이 없다는 뜻",
           "4. 빠진 항목·불필요한 항목이 있으면 JSON 수정 → 이 파일 재생성 → 승인",
           "",
           "## 설계서 Ⅶ-2 실패사례 포함 현황",
           "| 실패사례 | 상담 |", "|---|---|"]
    for f in FAILURE_CASES:
        hits = [c for c in ids if answers[c] and any(f in cv for cv in answers[c].get("covers", []))]
        out.append(f"| {f} | {', '.join(hits) or '**없음**'} |")
    s13 = [c for c in ids if answers[c] and any(cv.startswith(("S1→S3", "S5")) for cv in answers[c].get("covers", []))]
    out += [f"| S1→S3·S5 차이를 만드는 정보 | {', '.join(s13)} |", ""]
    out += ["## 승인 현황", "| 상담 | 상태 |", "|---|---|"]
    for c in ids:
        out.append(f"| {c} | {approval_problem(answers[c]) or '승인됨 (평가에 사용)'} |")
    out.append("")

    for c in ids:
        text = load_consultation(c)
        a = answers[c]
        v = validate_extraction(a, text) if a else None
        out += [f"## {c}", "", "### 상담 원문", "```text", text.rstrip(), "```", ""]
        if not a:
            out += ["(정답 파일 없음)", ""]
            continue
        out += [f"**포함 사례:** {', '.join(a.get('covers', []))}", "",
                "### 정답 초안 (draft — 사람 검토 필요)",
                "| # | 항목 | 값 | 단위 | 월/연 | 세전/세후 | 범위 | status | 속성 | 원문 근거 | 추가 질문 | 메모 | 검증 |",
                "|---|---|---|---|---|---|---|---|---|---|---|---|---|"]
        month = consult_month(c)
        for i, (raw, r) in enumerate(zip(a["items"], v["items"]), 1):
            it = with_defaults(raw)
            n = normalized_times(it, month)
            attrs = [f"{k}={it[k]}" for k in ("bound", "agreement", "cost_basis", "change_type", "certainty") if it[k]]
            attrs += [f"{k}={str(it[k]).lower()}" for k in ("bound_inclusive", "stakeholder_disagreement") if it[k] is not None]
            attrs += [f"{k}='{it[k]}' → {n['normalized_' + k]}" for k in ("effective_start", "effective_end",
                                                                          "potential_change_from") if it[k]]
            attrs += [f"증빙 확인={'예' if it['evidence_verified'] else '아니오'}",
                      f"입력 승인={'예' if it['input_approved'] else '아니오'}"]
            ev = " / ".join(f"「{q}」" for q in it["evidence"])
            if it["change_evidence"]:
                ev += " / 변화 근거: " + " / ".join(f"「{q}」" for q in it["change_evidence"])
            check = "OK" if r["valid"] and not r["warnings"] else "; ".join(r["errors"] + r["warnings"])
            out.append("| " + " | ".join(_cell(x) for x in [
                i, f"{FIELDS[it['field']]} (`{it['field']}`)", it["value"] or "(없음)", it["unit"], it["period"],
                it["tax_basis"], it["scope"], f"**{it['status']}**", ", ".join(attrs), ev,
                it["follow_up_question"] or "-", it["note"] or "-", check]) + " |")
        out += ["", f"**누락 정보:** {', '.join(a['missing_info']) or '-'}", "",
                "- [ ] 원문 대조 완료  - [ ] 수정 필요 없음/수정 반영  - [ ] 승인 스크립트 실행", ""]
    path = ROOT / "docs" / "m4_review.md"
    path.write_text("\n".join(out) + "\n", encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()
