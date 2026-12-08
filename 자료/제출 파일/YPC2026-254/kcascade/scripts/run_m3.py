"""M3 시나리오 S0~S8 + 재설계 대안 (A1~A5, 간병퇴직 S8에는 A6 추가): outputs/m3_* 저장 후 요약 출력.

대안은 분담 미확정 재가(S1)·시설(S2)·장기화(S6)·간병퇴직(S8)에 각각 적용한다. S7은 S1 기준 조합 예시.

    python scripts/run_m3.py
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.alternatives import run_alternatives, s7_redesign  # noqa: E402
from kcascade.model import load_household  # noqa: E402
from kcascade.audit import ALT_BASES  # noqa: E402
from kcascade.scenarios import CARE_SUITABILITY_NOTE, build_scenarios, ordered, outcome  # noqa: E402

CSV_COLS = ["id", "name", "base", "care_mode", "care_duration_months", "net_burden_first_month",
            "allowance_absorbed_first_month", "additional_outflow_first_month",
            "net_burden_avg_in_sim", "net_burden_max_in_sim", "threshold_same_condition", "education_ok", "retirement_ok", "liquidity_ok",
            "goals_met", "first_violation_month", "goals_met_without_refill", "first_violation_without_refill", "retirement_assets_2041_12", "retirement_target_2041_12",
            "long_term_90_ok", "long_term_95_ok", "depletion_month", "constraint_violations", "goals_failed",
            "additional_conditions", "goals_adjusted_or_given_up", "assumption_based",
            "conditional_not_default_recommendation", "assumption_notes", "care_suitability_note"]


def _cell(v):
    if isinstance(v, float):
        return round(v, 1)
    if isinstance(v, list):
        return " | ".join(str(x) for x in v)
    return v


def _write_csv(path: Path, rows: list[dict]) -> None:
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=CSV_COLS, extrasaction="ignore")
        w.writeheader()
        for r in rows:
            w.writerow({k: _cell(r.get(k)) for k in CSV_COLS})


def _mode_comparison(sc: dict, a: str, b: str) -> dict:
    x, y = sc[a], sc[b]
    cheaper = a if x["net_burden_first_month"] < y["net_burden_first_month"] else b
    return {"compare": [a, b],
            "net_burden_first_month": {a: x["net_burden_first_month"], b: y["net_burden_first_month"]},
            "goals_met": {a: x["goals_met"], b: y["goals_met"]},
            "lower_cost": cheaper,
            "note": CARE_SUITABILITY_NOTE}


def main() -> None:
    hh = load_household()
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    cases = build_scenarios(hh)
    cases["S7"] = s7_redesign(hh, cases["S1"])
    scen = {sid: outcome(c) for sid, c in ordered(cases).items()}
    alts = {b: run_alternatives(cases[b]) for b in ALT_BASES}
    comparisons = [_mode_comparison(scen, "S1", "S2"), _mode_comparison(scen, "S3", "S4")]

    _write_csv(out / "m3_scenarios.csv", list(scen.values()))
    _write_csv(out / "m3_alternatives.csv", [r for rows in alts.values() for r in rows])
    (out / "m3_results.json").write_text(json.dumps(
        {"scenarios": scen, "alternatives": alts, "care_mode_comparison": comparisons,
         "notes": ["최종 선택은 재무설계사와 고객이 한다 (AI·엔진이 자동 결정하지 않음)", CARE_SUITABILITY_NOTE]},
        ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    def yn(v):
        return "O" if v else "X"
    print("[시나리오] 교육/은퇴/유동성 · 첫 위반 · 장기 90/95세")
    for r in scen.values():
        tag = " [가정 기반]" if r["assumption_based"] else ""
        print(f"  {r['id']} {r['name']}{tag}: 순부담 {r['net_burden_first_month']:.1f} (임계점 {r['threshold_same_condition']}) "
              f"→ {yn(r['education_ok'])}/{yn(r['retirement_ok'])}/{yn(r['liquidity_ok'])} · {r['first_violation_month']} "
              f"· {yn(r['long_term_90_ok'])}/{yn(r['long_term_95_ok'])}")
    for b, rows in alts.items():
        print(f"[대안 — 기준 {b}]")
        for r in rows:
            tag = " [조건부]" if r["conditional_not_default_recommendation"] else (" [가정 기반]" if r["assumption_based"] else "")
            adj = "; ".join(r["goals_adjusted_or_given_up"] + ([r["additional_conditions"][-1]] if r["id"].endswith("A5") else []))
            print(f"  {r['id']} {r['name']}{tag}: 목표 {'충족' if r['goals_met'] else '미충족'} (임계점 {r['threshold_same_condition']}) — {adj}")
    for c in comparisons:
        print(f"[재가·시설 비교 {c['compare']}] 비용이 낮은 쪽 {c['lower_cost']} — {c['note']}")
    print(f"출력: {out / 'm3_scenarios.csv'}, {out / 'm3_alternatives.csv'}, {out / 'm3_results.json'}")


if __name__ == "__main__":
    main()
