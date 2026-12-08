"""M2 돌봄비·충격 전이·역방향 스트레스 실행: outputs/m2_* 저장 후 요약 출력.

돌봄 방식·기간·가족 분담은 미확정이므로 재가/시설 × 기간(36·60·120개월·무기한)을 나란히 계산한다.
분담액은 needs_confirmation 이라 0으로 계산된다 (excluded_contributions에 표시).

    python scripts/run_m2.py
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade import months as M  # noqa: E402
from kcascade.care import breakdown, net_path, scenario_from_household  # noqa: E402
from kcascade.cashflow import simulate  # noqa: E402
from kcascade.longterm import long_term  # noqa: E402
from kcascade.model import load_household  # noqa: E402
from kcascade.stress import UNLIMITED_DEFINITION, threshold_table  # noqa: E402
from kcascade.stress import (judge, max_affordable_care_months, max_affordable_net_care_cost,  # noqa: E402
                             transmission)

DURATIONS = (36, 60, 120, None)


def _label(d):
    return "무기한" if d is None else f"{d}개월"


def main() -> None:
    hh = load_household()
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    g = hh.assumptions.care_cost_growth
    start = hh.start

    thresholds = {_label(d): max_affordable_net_care_cost(hh, start, d, g) for d in DURATIONS}
    results = {"thresholds": thresholds, "scenarios": {}, "long_term": {},
               "threshold_table": threshold_table(hh, hh.start, hh.assumptions.care_cost_growth),
               "unlimited_definition": UNLIMITED_DEFINITION}
    results["long_term"]["baseline"] = long_term(hh, simulate(hh))

    care_rows = []
    for mode in ("home", "facility"):
        open_sc = scenario_from_household(hh, mode)
        results["scenarios"][mode] = {
            "max_affordable_care_months": max_affordable_care_months(hh, open_sc),
            "by_duration": {},
        }
        for d in DURATIONS:
            sc = open_sc.with_(duration=d)
            j = judge(hh, sc, thresholds[_label(d)])
            tr = transmission(hh, sc)
            f = net_path(hh, sc)
            results["scenarios"][mode]["by_duration"][_label(d)] = {
                "judge": j,
                "transmission": {k: v for k, v in tr.items() if k not in ("monthly", "care_rows")},
                "long_term": long_term(hh, simulate(hh, f), f),
            }
        for m in M.span(hh.start, hh.end):
            care_rows.append(breakdown(hh, open_sc, m))

    with open(out / "m2_care_breakdown.csv", "w", newline="", encoding="utf-8-sig") as fh:
        cols = list(dict.fromkeys(k for r in care_rows for k in r))  # 분담 항목 열은 모드마다 다름 (시설: 임대수입)
        w = csv.DictWriter(fh, fieldnames=cols, restval=0.0)
        w.writeheader()
        for r in care_rows:
            w.writerow({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()})
    (out / "m2_stress_results.json").write_text(
        json.dumps(results, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    print(f"[금액 임계점] 감당 가능한 월 최대 순돌봄비 (2026-11 시작, 매년 {g:.0%} 증가, 분담액과 무관)")
    for k, t in thresholds.items():
        print(f"  {k:>6}: {t['value']}만원  (+1만원이면 {t.get('first_violation_month_at_value_plus_1')} 첫 위반)")
    for mode, label in (("home", "재가"), ("facility", "시설")):
        s = results["scenarios"][mode]
        first = s["by_duration"]["무기한"]["judge"]
        dm = s["max_affordable_care_months"]
        used = first["contributions_used_first_month"]
        note = "누나·어머니 분담 미확정 → 0 반영" + (f", 임대수입 가정 {used:.0f} 반영" if used else "")
        print(f"[{label}] 첫 달 순부담 {first['net_burden_first_month']:.1f}만원 ({note}) / "
              f"기간 임계점 {dm.get('label') or str(dm['value']) + '개월'} (마지막 감당 가능 월 {dm.get('last_affordable_care_month')})")
        for k, v in s["by_duration"].items():
            j, lt = v["judge"], v["long_term"]["horizons"]
            print(f"    {k:>6}: 임계점 {j['threshold']} → {j['verdict']}, 첫 위반 {j['first_violation_month']}, "
                  f"2041 이후 자금 고갈 {lt[0]['depletion_month']} (배우자 90세 기준 여유 {lt[0]['surplus']:,.0f})")
    b = results["long_term"]["baseline"]
    print(f"[S0 장기] 2041-12 가용자금 {b['available_assets']:,.0f} / 필요 PV 원값(음수 = 국민연금이 노후생활비 초과, 은퇴목표는 0) 배우자 90세 "
          f"{b['horizons'][0]['required_pv_at_as_of']:,.0f}, 95세 {b['horizons'][1]['required_pv_at_as_of']:,.0f} "
          f"/ 고갈 {b['horizons'][0]['depletion_month']}")
    print(f"출력: {out / 'm2_stress_results.json'}, {out / 'm2_care_breakdown.csv'}")


if __name__ == "__main__":
    main()
