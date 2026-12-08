"""사람 전용: 정답 초안을 검토한 뒤 승인한다. AI·자동화로 실행하지 말 것.

    python scripts/approve_answer.py C01 --reviewer "검토자 이름"

- 터미널에서 직접 실행해야 한다 (표준입력이 터미널이 아니면 거부).
- 항목을 보여 준 뒤 '승인' 을 직접 입력해야 승인된다.
- 승인 시 현재 내용의 해시(approved_sha256)를 저장한다. 이후 정답을 고치면 승인이 무효가 되어 다시 승인해야 한다.
"""
import argparse
import datetime as dt
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.extraction.corpus import AI_NAMES, ANSWER_DIR, content_hash, load_answer  # noqa: E402
from kcascade.extraction.holdout import HOLDOUT_DIR  # noqa: E402


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("cid")
    ap.add_argument("--reviewer", required=True)
    args = ap.parse_args()
    if not sys.stdin.isatty():
        sys.exit("거부: 사람이 터미널에서 직접 실행해야 합니다 (대화형 확인 필요).")
    if any(n in args.reviewer.lower() for n in AI_NAMES):
        sys.exit("거부: 검토자는 사람이어야 합니다.")
    # 미공개 상담(H01…)은 data/consultations_holdout/answers/
    adir = HOLDOUT_DIR / "answers" if args.cid.upper().startswith("H") else ANSWER_DIR
    ans = load_answer(args.cid, adir)
    if ans is None:
        sys.exit(f"{args.cid}: 정답 파일 없음")
    for i, it in enumerate(ans["items"], 1):
        print(f"{i}. {it['field']} = {it['value']!r} {it['unit']} / {it['period']} / {it['tax_basis']} / "
              f"{it['scope']} / {it['status']}\n   근거: {it['evidence']}")
    print(f"누락 정보: {ans['missing_info']}")
    if input("상담 원문과 대조해 위 정답이 맞으면 '승인' 을 입력하세요: ").strip() != "승인":
        sys.exit("승인하지 않음")
    ans["review"] = {**ans["review"], "status": "approved", "label": "사람 승인",
                     "reviewed_by": args.reviewer, "reviewed_at": dt.datetime.now().isoformat(timespec="seconds"),
                     "approved_sha256": content_hash(ans)}
    (adir / f"{args.cid}.json").write_text(json.dumps(ans, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{args.cid} 승인 완료 ({args.reviewer})")


if __name__ == "__main__":
    main()
