"""S8 배우자 간병퇴직 vs S1 돌봄 서비스 구매 비교 + 퇴직 시점 임계점 → outputs/s8_caregiver_quit.*

    python scripts/run_s8.py
"""
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.caregiver import comparison  # noqa: E402
from kcascade.model import load_household  # noqa: E402


def ok(v):
    return "충족" if v else "미충족"


def main() -> None:
    hh = load_household()
    c = comparison(hh)
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    (out / "s8_caregiver_quit.json").write_text(json.dumps(c, ensure_ascii=False, indent=2, default=str),
                                                encoding="utf-8")
    rows = c["rows"]
    with open(out / "s8_caregiver_quit.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: round(v, 2) if isinstance(v, float) else v for k, v in r.items()})

    lab = c["label"]
    q = c["earliest_quit"]
    cols = [r["id"] for r in rows]
    table = [
        (f"{lab} 근로", [r["work"] for r in rows]),
        ("주말 간병인 (일/월)", [r["weekend_caregiver_days"] for r in rows]),
        ("첫 달 순돌봄비", [f"{r['net_burden_first_month']:,.1f}" for r in rows]),
        ("기존 대비 추가 현금유출", [f"{r['additional_outflow_first_month']:,.1f}" for r in rows]),
        ("교육 / 은퇴 / 유동성", [f"{ok(r['education_ok'])} / {ok(r['retirement_ok'])} / {ok(r['liquidity_ok'])}"
                              for r in rows]),
        ("first_violation_month", [r["first_violation_month"] or "-" for r in rows]),
        ("2041-12 은퇴자산 (세후 가용)", [f"{r['retirement_assets_2041_12']:,.0f}" for r in rows]),
        ("2041-12 은퇴목표", [f"{r['retirement_target_2041_12']:,.0f}" for r in rows]),
        ("배우자 90세 장기 여유", [f"{r['long_term_surplus_spouse_90']:,.0f}" for r in rows]),
        ("배우자 95세 장기 여유", [f"{r['long_term_surplus_spouse_95']:,.0f}" for r in rows]),
        (f"{lab} 국민연금 월액 (2026 가치)", [f"{r['spouse_nps_monthly_2026']:,.2f} ({r['spouse_nps_months']}개월 가입)"
                                        for r in rows]),
        (f"{lab} 국민연금 S1 대비 차이 (2026 가치)", [f"{r['spouse_nps_monthly_2026'] - rows[0]['spouse_nps_monthly_2026']:+,.2f}"
                                                for r in rows]),
        (f"{lab} 국민연금 반영 근거", [("납부예외 " + str(r["spouse_nps_excluded_months"]) + "개월 제외"
                                   if r["spouse_nps_excluded_months"] else (r["spouse_nps_b_formula"] or "-")) for r in rows]),
        (f"{lab} 국민연금 개시월 월액", [f"{r['spouse_nps_at_start']:,.2f} ({r['spouse_nps_start_month']})" for r in rows]),
        (f"{lab} 퇴직급여 (DB, 세전)", [f"{r['spouse_db_lump_sum_gross']:,.2f} ({r['spouse_db_paid_month']} 지급, "
                                      f"근속 {r['spouse_db_service_months']}개월)" for r in rows]),
        (f"{lab} 퇴직급여 평균임금 산정 3개월", [r["spouse_db_avg_wage_months"] for r in rows]),
        (f"{lab} 퇴직급여 결과 이유", [r["spouse_db_reason"] for r in rows]),
    ]
    md = ["# 간병퇴직(S8) vs 근로 유지 대안 (S1·S1+·A7·A8) — 팀 확정표 3·4차", "",
          f"S1 = {lab} 계속 근무 + 주말 간병인 구매, S1+ = 주말 간병인 주말 전부, A7 = 가족돌봄휴직(돌봄 초기 무급) 후 복귀, "
          f"A8 = 가족돌봄 근로시간 단축, S8 = {lab} 퇴직 후 주말 직접 돌봄(간병퇴직을 선택할 경우의 고위험 스트레스 시나리오). "
          f"돌봄 2026-11부터 "
          f"{hh.scenario_settings['base_duration_months']}개월, 재가 2등급, 누나·어머니 분담 미확정(0). 단위 만원.", "",
          "| 항목 | " + " | ".join(cols) + " |", "|---|" + "---|" * len(cols)]
    md += [f"| {name} | " + " | ".join(vals) + " |" for name, vals in table]
    md += ["", "## 역방향 분석",
           f"- 돈으로 사는 돌봄의 상한 (S1 조건 금액 임계점): 월 순돌봄비 **{c['purchase_care_threshold']}만원** 이하면 "
           "간병퇴직 없이 목표 충족.",
           f"- 퇴직 시점 임계점: {lab}가 **{q['value']} 이후**(근로 마지막 달이 {q['value']} 이상) 퇴직하면 충족 "
           f"(탐색 {q['search_from']}~{q['search_to']}, {q['search']['method']}, 평가 {q['search']['evaluations']}회). "
           f"한 달 앞({q.get('first_violation_month_at_value_minus_1')} 첫 위반): "
           + "; ".join(e["detail"] for e in q.get("events_at_value_minus_1", []))]
    if q.get("value") and not q.get("after_care_ends"):
        md.append(f"- 임계점({q['value']}, {lab} 만 {q['age_at_value']}세)이 돌봄 종료월({q['care_end_month']})보다 앞이다 → "
                  f"돌봄 시작 후 {q['value']} 전에 퇴직하면 목표 미충족.")
    if q.get("after_care_ends"):
        md.append(f"- 임계점({q['value']}, {lab} 만 {q['age_at_value']}세)이 돌봄 종료월({q['care_end_month']}) 뒤다 → "
                  f"돌봄 기간 중 어느 달에 퇴직해도 목표 미충족. 재무적으로는 돌봄을 돈으로 사는 쪽(S1)만 목표를 지킨다 "
                  "(최종 선택은 가족·재무설계사).")
    sens = c["a8_db_sensitivity"]
    md += ["", "## A8 민감도 — 단축 기간을 퇴직금 평균임금 산정에 넣는 경우 (needs_confirmation)",
           f"- 기본(제외) 2041-12 은퇴자산 {sens['excluded_retirement_assets']:,.0f} / 포함 {sens['included_retirement_assets']:,.0f} "
           f"(차이 {sens['difference']:,.0f}). {sens['note']}."]
    md += ["", "## 반영하지 않은 것 (보수적)"] + [f"- {x}" for x in c["not_reflected"]]
    md += ["", "## 주의"] + [f"- {x}" for x in c["notes"]]
    (out / "s8_caregiver_quit.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
