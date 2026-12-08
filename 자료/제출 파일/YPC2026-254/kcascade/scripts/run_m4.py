"""M4 AI 상담정보 추출 → 원문 근거 검증 → (승인된 정답 대비) 정확도 리포트.

    python scripts/run_m4.py            # 키 있으면 실시간, 없으면 cache/ 재생
    python scripts/run_m4.py --live     # 실시간 강제 (ANTHROPIC_API_KEY 필요) — 결과는 cache/extractions/ 에 저장
    python scripts/run_m4.py --cache    # 캐시만

출력: outputs/m4_extraction_report.json, outputs/m4_extraction_report.md
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.extraction.corpus import approved_answers, consultation_ids, load_answer, load_consultation  # noqa: E402
from kcascade.extraction.evaluate import evaluate  # noqa: E402
from kcascade.extraction.llm import MODEL, extract  # noqa: E402
from kcascade.extraction.validate import validate_extraction  # noqa: E402


def _pct(x):
    return "-" if x is None else f"{x:.1%}"


def main() -> None:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group()
    g.add_argument("--live", action="store_true")
    g.add_argument("--cache", action="store_true")
    args = ap.parse_args()
    mode = "live" if args.live else "cache" if args.cache else "auto"

    ids = consultation_ids()
    texts = {c: load_consultation(c) for c in ids}
    runs = {c: extract(c, texts[c], mode=mode) for c in ids}
    validations = {c: validate_extraction(r["extraction"], texts[c]) for c, r in runs.items() if r["extraction"]}
    draft_checks = {c: validate_extraction(load_answer(c), texts[c]) for c in ids if load_answer(c)}
    answers, excluded = approved_answers(ids=ids)
    ev = evaluate(answers, {c: r["extraction"] for c, r in runs.items() if r["extraction"]}, texts)

    report = {
        "model": MODEL, "mode": mode,
        "runs": {c: {k: r[k] for k in ("source", "display_label", "notes", "meta")} for c, r in runs.items()},
        "validation": validations,
        "answer_key_drafts_validation": {c: {"n_items": v["n_items"], "n_valid": v["n_valid"],
                                             "n_warnings": v["n_warnings"]} for c, v in draft_checks.items()},
        "answers_used": sorted(answers), "answers_excluded": excluded,
        "evaluation": ev,
    }
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    (out / "m4_extraction_report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2, default=str),
                                                   encoding="utf-8")

    md = ["# M4 AI 상담정보 추출 리포트", "", f"- 모델: `{MODEL}` / 실행 모드: {mode}", ""]
    md += ["## 추출 실행", "| 상담 | 출처 | 비고 |", "|---|---|---|"]
    for c, r in runs.items():
        md.append(f"| {c} | {r['display_label']} | {'; '.join(n for n in r['notes'] if n)} |")
    md += ["", "## 원문 근거 검증 (추출 결과)"]
    if validations:
        md += ["| 상담 | 항목 | 통과 | 오류 | 경고 |", "|---|---|---|---|---|"]
        for c, v in validations.items():
            md.append(f"| {c} | {v['n_items']} | {v['n_valid']} | {v['n_errors']} | {v['n_warnings']} |")
    else:
        md.append("추출 결과가 없어 검증할 대상 없음 (API 키 없음·캐시 없음).")
    md += ["", "## 정답 대비 평가", f"- 평가에 쓴 정답(사람 승인): {len(answers)}건 / 제외: {len(excluded)}건"]
    for c, why in excluded.items():
        md.append(f"  - {c}: {why}")
    o = ev["overall"]
    if o:
        md += ["", "| 지표 | 값 |", "|---|---|"]
        for k in ("field_recall", "value_accuracy", "status_accuracy", "period_accuracy", "tax_basis_accuracy",
                  "scope_accuracy", "false_confirmation_rate", "false_confirm_share", "evidence_valid_rate"):
            md.append(f"| {k} | {_pct(o[k])} |")
        md.append(f"| 정답 항목 수 / 미확정 항목 수 | {o['n_gold_items']} / {o['n_gold_unconfirmed']} |")
        md += ["", "속성별 정확도 (4차 3-1, 시점은 상담일 기준 코드 환산 후 비교)", "", "| 속성 | 정확도 | 대상 항목 |", "|---|---|---|"]
        for k, val in o["attribute_accuracy"].items():
            md.append(f"| {k} | {_pct(val)} | {o['attribute_counts'][k]} |")
    else:
        md.append("- 평가 보류: 승인된 정답과 추출 결과가 함께 있는 상담이 없음")
        md.append("- 평가 지표: field_recall, value/status/period/tax_basis/scope 정확도, 잘못된 확정률, 원문 근거 통과율, "
                  "속성별 정확도(bound, effective_start/end, potential_change_from, change_type, agreement, cost_basis). "
                  "evidence_verified·input_approved는 사람 전용이라 평가하지 않음")
    md += ["", "> 10건 규모의 MVP 기능 검증용이며 현장 성능 일반화 목적이 아니다 (설계서 Ⅶ-2)."]
    (out / "m4_extraction_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
