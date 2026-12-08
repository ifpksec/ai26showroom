"""민감도 분석: 물가·임금·수익률 ±1%p, 임금 동결, 국가장학금 360, 최소 노후생활비 → outputs/sensitivity.*

    python scripts/run_sensitivity.py
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.sensitivity import run  # noqa: E402


def ok(v):
    return "충족" if v else "미충족"


def main() -> None:
    rows = run()
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    (out / "sensitivity.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2), encoding="utf-8")
    with open(out / "sensitivity.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 1) if isinstance(v, float) else ("|".join(v) if isinstance(v, list) else v))
                        for k, v in r.items()})
    md = ["# 민감도 분석 (팀 확정표 1차 A-3, 2차)", "",
          "| 변형 | S0 | S1 (첫 위반) | S3 | 임계점(기본 기간) | 변화 | S1 기간 임계점 | 결론 뒤집힘 |",
          "|---|---|---|---|---|---|---|---|"]
    for r in rows:
        mm = f"{r['max_care_months_s1']}개월" + (" 이상(2041-12까지)" if r["max_care_months_censored"] else "")
        ch = r["threshold_change"]
        md.append(f"| {r['label']} | {ok(r['s0_goals_met'])} | {ok(r['s1_goals_met'])} ({r['s1_first_violation'] or '-'}) | "
                  f"{ok(r['s3_goals_met'])} | {r['threshold_base_duration']} | {'-' if not ch else f'{ch:+d}'} | {mm} | "
                  f"{', '.join(r['flips']) or '없음'} |")
    md += ["", "단위 만원. 각 변형은 한 가지 가정만 바꾸고 나머지는 기준과 같다."]
    (out / "sensitivity.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
