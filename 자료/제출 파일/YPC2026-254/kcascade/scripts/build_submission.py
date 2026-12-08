"""제출용 zip 만들기 + 자동 검사 (리허설; 실제 제출은 11/5).

    python scripts/build_submission.py            # dist/kcascade_submission.zip + dist/submission_check.json
    python scripts/build_submission.py --out other.zip

git이 추적하는 파일만 넣는다(.git·__pycache__·.env 제외). 금칙어 목록 scripts/blocklist.txt 는 zip에 넣지 않는다.
검사에 걸리면 종료 코드 1.
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.submission import build_zip, check_zip, load_blocklist  # noqa: E402


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--out", default=str(ROOT / "dist" / "kcascade_submission.zip"))
    a = ap.parse_args()
    out = build_zip(Path(a.out))
    rep = check_zip(out)
    (out.parent / "submission_check.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2), encoding="utf-8")
    print(f"zip: {out} — 파일 {rep['n_files']}개, {rep['bytes'] / 1e6:.2f} MB")
    words = len(load_blocklist())
    print(f"금칙어 목록: {words}개" + ("" if words else " (비어 있음 — 팀이 scripts/blocklist.txt 를 로컬에서 채운 뒤 다시 실행)"))
    print("검사: " + ("통과 (API 키·이메일·PDF·대용량 표·금칙어 없음)" if rep["ok"] else f"위반 {len(rep['violations'])}건"))
    for x in rep["violations"]:
        print(f"  - {x['rule']}: {x['file']} ({x['detail']})")
    return 0 if rep["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
