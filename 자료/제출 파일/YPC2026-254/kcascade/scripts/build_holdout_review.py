"""미공개 평가 보고서 재료 → docs/holdout_mismatch_review.md, outputs/holdout_comparison.json

outputs/holdout/run_record.json(1회 실행 기록)은 읽기만 한다. 점수는 바꾸지 않는다.

    python scripts/build_holdout_review.py
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.extraction.holdout import HOLDOUT_DIMENSIONS, NOT_EVALUATED_NOTE  # noqa: E402
from kcascade.extraction.holdout_review import DIM_KO, extra_errors, load_record, review_rows  # noqa: E402
from kcascade.extraction.mismatch import A, B, C  # noqa: E402


def pct(x):
    return "-" if x is None else f"{x:.1%}"


def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def comparison(rec: dict) -> dict:
    st = json.loads((ROOT / "outputs" / "m4_stages.json").read_text(encoding="utf-8"))
    dev = {r["key"]: r for r in st["rows"]}
    ho = rec["evaluation"]["overall"]
    return {"dimensions": [{"key": k, "label": lab, "dev_original": dev[k]["original"], "dev_final": dev[k]["final"],
                            "holdout": ho[k]} for k, lab in HOLDOUT_DIMENSIONS],
            "not_evaluated": NOT_EVALUATED_NOTE,
            "dev": {"n_consultations": 10, "n_items": st["n_items_v5"], "n_unconfirmed": st["n_unconfirmed_v5"]},
            "holdout": {"n_consultations": len(rec["ids"]), "ids": rec["ids"], "n_items": ho["n_gold_items"],
                        "n_unconfirmed": ho["n_gold_unconfirmed"], "n_value_scored": ho["n_value_scored"],
                        "n_false_confirm": sum(r["false_confirm"] for c in rec["evaluation"]["per_consultation"].values()
                                               for r in c["rows"]),
                        "freeze_combined_sha256": rec["freeze_combined_sha256"], "prompt_version": rec["prompt_version"],
                        "model": rec["model"], "mode": rec["mode"]}}


def main() -> None:
    rec = load_record()
    rows, extras, cmp_ = review_rows(rec), extra_errors(rec), comparison(rec)
    cnt = Counter(r["category"] for r in rows)
    ho = cmp_["holdout"]
    md = ["# 미공개 상담(H01~H06) 불일치 검토표", "",
          "> **AI 1차 분류다. 최종 분류는 사람이 한다** ('최종 분류(사람)' 칸). 점수(`outputs/holdout/holdout_report.md`, "
          "`run_record.json`)는 바꾸지 않았다 — 이 표는 원인 분석용이다.",
          "> 미공개 결과를 본 뒤 작성한 분류이므로, 이 분류로 프롬프트·평가기·정답을 고치면 그 뒤 결과는 독립 평가가 아니다.", "",
          f"- 1회 실행: 동결 해시 `{ho['freeze_combined_sha256']}`, 프롬프트 {ho['prompt_version']}, 모델 `{ho['model']}`, "
          f"모드 {ho['mode']}. 상담 {ho['n_consultations']}건, 정답 {ho['n_items']}항목(미확정 {ho['n_unconfirmed']}).",
          f"- {NOT_EVALUATED_NOTE}. 값 채점 대상 {ho['n_value_scored']}항목(요약 표현 값 제외).",
          f"- 불일치 {len(rows)}건 (정답 항목 × 차원: 누락·값·status·월/연·원문 근거) — {A} {cnt[A]}건, {B} {cnt[B]}건, "
          f"{C} {cnt[C]}건" + (f", 미분류 {cnt['미분류']}건" if cnt["미분류"] else "") + ".", "",
          "## 1. 개발셋 vs 미공개 (같은 채점 차원)", "",
          "| 지표 | 개발셋 ① 원래 (C01~C10, 정답 v4) | 개발셋 ③ 최종 (정답 v5 + 보정) | 미공개 (H01~H06, 1회) |",
          "|---|---:|---:|---:|"]
    md += [f"| {d['label']} | {pct(d['dev_original'])} | {pct(d['dev_final'])} | {pct(d['holdout'])} |" for d in cmp_["dimensions"]]
    fc = [f"#{i} {r['cid']} {r['label']}" for i, r in enumerate(rows, 1)
          if r["dim"] == "status" and r["pred"] == "confirmed" and r["gold"] != "confirmed"]
    md += ["", f"- 미공개 잘못된 확정률: 미확정 {ho['n_unconfirmed']}항목 중 {ho['n_false_confirm']}항목 ({', '.join(fc)}).",
           "- 개발셋 값은 7차 평가기로 다시 채점한 값(`outputs/m4_stages.json`). 미공개는 보정 규칙 없이 7차 평가기 그대로.", "",
           "## 2. 불일치 항목", "",
           "| # | 상담 | 정답 항목 (field) | 차원 | 정답 | AI 추출 | AI 1차 분류 | 사유 | 정답 근거 원문 | AI 근거 원문 | 최종 분류(사람) |",
           "|---:|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        md.append(f"| {i} | {r['cid']} | {cell(r['label'])} (`{r['field']}`) | {DIM_KO[r['dim']]} | {cell(r['gold'])} | "
                  f"{cell(r['pred'])} | {r['category']} | {cell(r['reason'])} | {cell(r['gold_evidence'])} | "
                  f"{cell(r['pred_evidence'])} | |")
    md += ["", "## 3. 정답과 짝이 없는 예측의 근거 검증 오류 (근거 통과율에 반영)", "",
           "| 상담 | field | 오류 | AI 1차 분류 | 사유 | AI 근거 원문 |", "|---|---|---|---|---|---|"]
    md += [f"| {e['cid']} | `{e['field']}` | {cell('; '.join(e['errors']))} | {e['category']} | {cell(e['reason'])} | "
           f"{cell(e['pred_evidence'])} |" for e in extras]
    md += ["", "## 4. 분류 기준 (AI 1차, 개발셋과 같음)", "",
           f"- {A}: 원문과 개발셋 팀 기준(정답 v3~v5 결정)에 비춰 AI 출력이 틀림.",
           f"- {B}: 항목 분할·field 선택·짝짓기 등 채점 규칙 때문에 틀린 것으로 집계됨 (AI가 같은 정보를 다른 항목·속성에 담음).",
           f"- {C}: 원문만 보면 AI 쪽이 타당하거나 개발셋 정답 기준과 다름 — 정답 재검토 후보.", ""]
    (ROOT / "docs" / "holdout_mismatch_review.md").write_text("\n".join(md), encoding="utf-8")
    cmp_["mismatch_category_counts"] = dict(cnt)
    cmp_["n_mismatches"] = len(rows)
    cmp_["extra_evidence_errors"] = len(extras)
    (ROOT / "outputs" / "holdout_comparison.json").write_text(json.dumps(cmp_, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"미공개 불일치 {len(rows)}건 {dict(cnt)}, 짝 없는 예측 근거 오류 {len(extras)}건")


if __name__ == "__main__":
    main()
