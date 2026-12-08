"""pytest 전체를 돌리고 출력·커밋 해시를 logs/test_runs/YYYY-MM-DD_HHMM.txt 에 남긴다.
주요 손계산 검산 결과(엔진 값·기대값·오차)는 logs/test_runs/hand_checks.md 에 표로 남긴다.

    python scripts/run_tests_logged.py
"""
import datetime as dt
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
OUT = ROOT / "logs" / "test_runs"


def git(*args: str) -> str:
    r = subprocess.run(["git", *args], cwd=ROOT, capture_output=True, text=True)
    return r.stdout.strip() if r.returncode == 0 else "(git 없음)"


def hand_checks() -> list[tuple[str, float, float, str]]:
    """(항목, 엔진 값, 손계산 기대값, 손계산 식)."""
    from kcascade import months as M
    from kcascade.care import breakdown, scenario_from_household
    from kcascade.cashflow import db_lump_sum_gross, simulate
    from kcascade.diagnosis import diagnose
    from kcascade.model import load_household
    from kcascade.scenarios import build_scenarios
    hh = load_household()
    row = simulate(hh).rows[0]
    d = diagnose(hh)
    i = 0.045 / 12
    cases = build_scenarios(hh)
    nov = M.parse("2026-11")
    nps = {p.owner: p.formula["monthly_2026"] for p in hh.pensions}
    return [
        ("주담대 월 원리금 (12,000·4.5%·90개월)", row["debt_payment"], 12000 * i / (1 - (1 + i) ** -90), "12,000 × i / (1 − (1+i)^−90), i = 0.045/12"),
        ("월 총지출 2026-11", d["cashflow_statement"]["total_spending"], 108.11 + 45 + 412.79, "고정 108.11 + 이자 45 + 변동 412.79"),
        ("최소 유동성 2026-11", row["min_liquidity"], 6 * (285.77 + 12000 * i / (1 - (1 + i) ** -90)), "6 × (필수 285.77 + 원리금)"),
        ("국민연금 가구주 (2026 가치)", nps["head"], 599.55 / 413 * 862.24797 * (1 + 0.05 * 173 / 12) / 12, "599.55/413 × (A+B) × (1+0.05×173/12) / 12"),
        ("국민연금 배우자 (2026 가치)", nps["spouse"], 635.67 / 441 * 702.57242 * (1 + 0.05 * 201 / 12) / 12, "635.67/441 × (A+B) × (1+0.05×201/12) / 12"),
        ("DB 퇴직금 가구주 (세전)", db_lump_sum_gross(hh, "head")[0], 720 * 1.02 ** 8 * 233 / 12, "720 × 1.02^8 × 233 / 12"),
        ("DB 퇴직금 배우자 (세전)", db_lump_sum_gross(hh, "spouse")[0], 450 * 1.02 ** 10 * 249 / 12, "450 × 1.02^10 × 249 / 12"),
        ("재가 S1 첫 달 순부담", breakdown(hh, cases["S1"].care, nov)["net"], 227.628 * 0.15 + 11 + 5 + 4.5 * 13.5, "(142.098 + 85.53) × 15% + 11 + 5 + (4.5 × 13.5)"),
        ("재가 S8 첫 달 순부담", breakdown(cases["S8"].hh, cases["S8"].care, nov)["net"], 227.628 * 0.15 + 11 + 5, "34.1442 + 11 + 5"),
        ("시설 S2 첫 달 (30일)", breakdown(hh, cases["S2"].care, nov)["net"], 8.634 * 30 * 0.2 + 50, "8.634 × 30일 × 20% + 50"),
        ("시설 2026-12 (31일)", breakdown(hh, scenario_from_household(hh, "facility"), M.parse("2026-12"))["net"],
         8.634 * 31 * 0.2 + 50, "8.634 × 31일 × 20% + 50"),
        ("등록금 2028-02 학기", simulate(hh).row(M.parse("2028-02"))["tuition_due"], 823.15 * 1.03 ** 2 / 2, "823.15 × 1.03² / 2"),
    ]


def main() -> int:
    OUT.mkdir(parents=True, exist_ok=True)
    now = dt.datetime.now()
    cmd = [sys.executable, "-m", "pytest", "-v", "-rA", "--tb=short", "-p", "no:cacheprovider"]
    r = subprocess.run(cmd, cwd=ROOT, capture_output=True, text=True)
    head = [f"# pytest 실행 로그 {now:%Y-%m-%d %H:%M}", f"commit: {git('rev-parse', 'HEAD')}",
            f"branch: {git('rev-parse', '--abbrev-ref', 'HEAD')}", f"작업 트리 변경: {'있음' if git('status', '--porcelain') else '없음'}",
            f"command: {' '.join(cmd[1:])}", f"exit code: {r.returncode}", "", ""]
    path = OUT / f"{now:%Y-%m-%d_%H%M}.txt"
    path.write_text("\n".join(head) + r.stdout + r.stderr, encoding="utf-8")
    md = ["# 주요 손계산 검산 결과", "", f"{now:%Y-%m-%d %H:%M} · commit {git('rev-parse', '--short', 'HEAD')}. 단위 만원.", "",
          "| 항목 | 엔진 값 | 손계산 기대값 | 오차 | 손계산 식 |", "|---|---:|---:|---:|---|"]
    for name, eng, exp, how in hand_checks():
        md.append(f"| {name} | {eng:,.4f} | {exp:,.4f} | {eng - exp:+.2e} | {how} |")
    (OUT / "hand_checks.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(path.relative_to(ROOT), "·", r.stdout.strip().splitlines()[-1] if r.stdout.strip() else "")
    return r.returncode


if __name__ == "__main__":
    sys.exit(main())
