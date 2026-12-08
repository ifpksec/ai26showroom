"""미공개 상담 1회 평가 (5차 7, 절차 3·4단계) → outputs/holdout/ (C01~C10 결과와 분리)

    python scripts/run_holdout.py            # 키 있으면 실시간 1회, 결과는 cache/extractions_holdout/ 에 저장
    python scripts/run_holdout.py --cache    # 이미 실행한 저장 결과 재생은 run_record가 있으면 거부됨

점검: 동결 기록 존재 + 해시 일치 + 미공개 상담 존재 + 이전 실행 기록 없음. 하나라도 어긋나면 실행하지 않는다.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.extraction.corpus import approved_answers, load_consultation  # noqa: E402
from kcascade.extraction.evaluate import evaluate  # noqa: E402
from kcascade.extraction.holdout import (HOLDOUT_DIMENSIONS, HOLDOUT_DIR, NOT_EVALUATED_NOTE, RUN_RECORD,  # noqa: E402
                                        HoldoutError, preflight, write_run_record)
from kcascade.extraction.llm import MODEL, extract  # noqa: E402
from kcascade.extraction.validate import validate_extraction  # noqa: E402

CACHE = ROOT / "cache" / "extractions_holdout"


def _pct(x):
    return "-" if x is None else f"{x:.1%}"


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--cache", action="store_true")
    mode = "cache" if ap.parse_args().cache else "live"
    try:
        pf = preflight()
    except HoldoutError as e:
        print(f"실행 안 함: {e}")
        return 1
    ids = pf["ids"]
    texts = {c: load_consultation(c, HOLDOUT_DIR) for c in ids}
    runs = {c: extract(c, texts[c], mode=mode, cache_dir=CACHE) for c in ids}
    answers, excluded = approved_answers(HOLDOUT_DIR / "answers", ids=ids)
    ev = evaluate(answers, {c: r["extraction"] for c, r in runs.items() if r["extraction"]}, texts)
    rec = {"dimensions": [k for k, _ in HOLDOUT_DIMENSIONS], "not_evaluated": NOT_EVALUATED_NOTE,
           "freeze_combined_sha256": pf["combined_sha256"], "prompt_version": pf.get("prompt_version"), "model": MODEL,
           "mode": mode, "ids": ids, "answers_used": sorted(answers), "answers_excluded": excluded,
           "runs": {c: {k: r[k] for k in ("source", "display_label", "notes")} for c, r in runs.items()},
           "validation": {c: validate_extraction(r["extraction"], texts[c]) for c, r in runs.items() if r["extraction"]},
           "evaluation": ev}
    write_run_record(rec)  # 이 파일이 생기면 재실행 거부
    o = ev["overall"]
    md = ["# 미공개 상담 독립 평가 (holdout) — C01~C10과 분리", "",
          f"- 동결 해시 `{pf['combined_sha256']}` / 프롬프트 {pf.get('prompt_version')} / 모델 `{MODEL}` / 모드 {mode}",
          f"- 상담 {len(ids)}건, 평가에 쓴 정답(사람 승인) {len(answers)}건, 제외 {len(excluded)}건", ""]
    md += ["채점 차원: " + ", ".join(lab for _, lab in HOLDOUT_DIMENSIONS) + f". **{NOT_EVALUATED_NOTE}.**", ""]
    if o:
        md += ["| 지표 | 값 |", "|---|---|"] + [f"| {lab} | {_pct(o[k])} |" for k, lab in HOLDOUT_DIMENSIONS]
        md.append(f"| 값 채점 대상 / 정답 항목 | {o['n_value_scored']} / {o['n_gold_items']} (요약 표현 값 제외) |")
    else:
        md.append("평가 보류: 승인된 정답과 추출 결과가 함께 있는 상담이 없음")
    md += ["", "> 3~5건 규모. 개발용 C01~C10과 합산하지 않는다."]
    (RUN_RECORD.parent / "holdout_report.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))
    return 0


if __name__ == "__main__":
    sys.exit(main())
