"""추출 프롬프트·코드 동결 해시 기록/확인 (5차 7, 미공개 평가 절차 1단계).

    python scripts/freeze_extraction.py --record --by 홍길동   # 동결 (미공개 상담 추가 전)
    python scripts/freeze_extraction.py --check                # 동결 이후 바뀐 파일이 없는지 (바뀌면 종료코드 1)
"""
import argparse
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.extraction.holdout import FREEZE_PATH, HoldoutError, check_freeze, record_freeze  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    g = ap.add_mutually_exclusive_group(required=True)
    g.add_argument("--record", action="store_true")
    g.add_argument("--check", action="store_true")
    ap.add_argument("--by", default="", help="동결한 사람 (팀원 이름 이니셜 등, 실명 금지)")
    ap.add_argument("--note", default="", help="동결 사유·변경 요약")
    ap.add_argument("--previous-commit", default="", help="이전 동결 커밋 (기록에 남김)")
    a = ap.parse_args()
    if a.record:
        try:
            rec = record_freeze(by=a.by, note=a.note, previous_commit=a.previous_commit)
        except HoldoutError as e:
            print(f"거부: {e}")
            return 1
        print(f"동결 기록: {FREEZE_PATH.relative_to(ROOT)}  combined_sha256={rec['combined_sha256']}")
        for f, h in rec["files"].items():
            mark = " (변경)" if f in rec.get("changed_since_previous", []) else ""
            print(f"  {h[:16]}  {f}{mark}")
        return 0
    chk = check_freeze()
    if chk["missing_record"]:
        print("동결 기록 없음 — --record 먼저")
        return 1
    print(f"{'일치' if chk['ok'] else '불일치'}  combined_sha256={chk['combined_sha256']}")
    for f in chk["changed"]:
        print(f"  바뀜: {f}")
    return 0 if chk["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
