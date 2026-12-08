"""교육 경로 민감도 (S0~S8과 별도): 기본 / 재수 / 군 복무 / 재수+군 복무 → outputs/edu_path_sensitivity.*

    python scripts/run_edu_paths.py
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.education import path_sensitivity  # noqa: E402
from kcascade.model import load_household  # noqa: E402


def yn(v):
    return "O" if v else "X"


def main() -> None:
    hh = load_household()
    rows = path_sensitivity(hh)
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    (out / "edu_path_sensitivity.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(out / "edu_path_sensitivity.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: round(v, 1) if isinstance(v, float) else v for k, v in r.items()})
    eg = hh.education
    md = ["# 교육 경로 민감도", "",
          f"- 기본 시나리오(S0~S8)는 `{eg.path}` 경로. 아래는 경로만 바꾼 비교 (돌봄 S1 = 재가·분담 미확정·"
          f"{hh.scenario_settings['base_duration_months']}개월).",
          f"- 재수비용 월 {eg.retake['cost_monthly']}만원 × {eg.retake['cost_months']}개월은 assumed (TODO 출처). "
          f"군 복무 {hh.policy['military_service_months'].value}개월은 needs_confirmation. 자녀 성별 남(example).",
          "",
          "| 경로 | 입학 | 휴학 | 마지막 등록금 | 가구주 은퇴 후 납부 | 은퇴까지 남은 개월 | 등록금 합계 | 재수비용 합계 | "
          f"S0 교육/은퇴/유동성 | S1 판정 (첫 위반) | 임계점({rows[0]['threshold_duration_months']}개월) | 변화 |",
          "|---|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ch = r["threshold_change_vs_base"]
        md.append(f"| {r['label']} | {r['entry_year']} | {r['leave'] or '-'} | {r['last_tuition']} | "
                  f"{'예 ' + str(r['tuition_after_head_retirement_count']) + '회' if r['tuition_after_head_retirement'] else '아니오'} | "
                  f"{r['months_last_tuition_to_head_retirement']} | {r['tuition_total']:,.0f} | {r['retake_cost_total']:,.0f} | "
                  f"{yn(r['s0_education_ok'])}/{yn(r['s0_retirement_ok'])}/{yn(r['s0_liquidity_ok'])} | "
                  f"{'충족' if r['s1_goals_met'] else '미충족'} ({r['s1_first_violation_month'] or '-'}) | "
                  f"{r['threshold_base']} | {'-' if not ch else f'{ch:+d}'} |")
    md += ["", f"가구주 근로 마지막 달: {rows[0]['head_last_work_month']}. 단위 만원."]
    (out / "edu_path_sensitivity.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
