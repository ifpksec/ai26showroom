"""보고서 재료: 그림 fig1~fig6 + 원자료 CSV + 캡션 (+ 표·모니터링 계획) → outputs/report/, 마지막에 엔진 출력과 자동 대조.

먼저 엔진 출력이 최신이어야 한다: run_m1 → run_m2 → run_m3 → run_sensitivity → run_s8 → 이 스크립트.

    python scripts/build_report.py
"""
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade import report as R  # noqa: E402
from kcascade.model import load_household  # noqa: E402
from kcascade.report_figs import draw_all, setup_font  # noqa: E402


def main() -> int:
    hh = load_household()
    R.build_fig_data(hh)
    facts = R.key_facts()
    font = setup_font()
    files = draw_all(facts)
    text, _ = R.captions(facts)
    (R.REPORT / "captions.md").write_text(text, encoding="utf-8")
    (R.REPORT / "tables.md").write_text(R.tables(hh, facts), encoding="utf-8")
    (R.REPORT / "monitoring_plan.md").write_text(R.monitoring_plan(), encoding="utf-8")
    (R.REPORT / "liquidity_note.md").write_text(R.liquidity_note(), encoding="utf-8")
    (R.REPORT / "contribution_timeline.md").write_text(R.contribution_timeline(), encoding="utf-8")
    (R.REPORT / "threshold_note.md").write_text(R.threshold_note(), encoding="utf-8")
    checks = R.cross_check(facts)
    bad = [c for c in checks if not c["ok"]]
    print(f"한글 폰트: {font or '없음 (라벨 깨질 수 있음)'}")
    print("그림:", ", ".join(files))
    print(f"자동 대조 {len(checks)}건 중 불일치 {len(bad)}건")
    for c in bad:
        print("  불일치:", c["check"], c["detail"])
    return 1 if bad else 0


if __name__ == "__main__":
    sys.exit(main())
