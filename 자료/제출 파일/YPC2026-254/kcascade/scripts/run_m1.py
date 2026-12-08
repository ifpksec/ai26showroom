"""M1 기준선(S0) 진단 실행: outputs/m1_* 저장 후 요약 출력.

    python scripts/run_m1.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.cashflow import simulate  # noqa: E402
from kcascade.diagnosis import diagnose  # noqa: E402
from kcascade.model import load_household  # noqa: E402


def main() -> None:
    hh = load_household()
    sim = simulate(hh)
    diag = diagnose(hh, sim)
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    sim.to_dataframe().round(2).to_csv(out / "m1_baseline_cashflow.csv", index=False, encoding="utf-8-sig")
    (out / "m1_baseline_diagnosis.json").write_text(
        json.dumps({"summary": sim.summary, "diagnosis": diag}, ensure_ascii=False, indent=2, default=str),
        encoding="utf-8")

    bs = diag["balance_sheet"]
    print(f"[재무상태표 {diag['as_of']} 기준] 총자산 {bs['total_assets']:,.0f} / 총부채 {bs['total_debts']:,.0f} "
          f"/ 순자산 {bs['net_worth']:,.0f} 만원")
    cf = diag["cashflow_statement"]
    print(f"[월 현금흐름] 순수입 {cf['income_net']:,.0f} / 총지출 {cf['total_spending']:,.1f} "
          f"/ 저축·투자 {cf['savings_investment']:,.0f} / 잉여 {cf['surplus_after_savings']:,.1f}")
    for r in diag["ratios"]:
        v = r["value"]
        shown = "-" if v is None else (f"{v:.1f}개월" if r["key"] == "emergency_fund" else f"{v:.1%}")
        print(f"  {r['name']:<12} {shown:>8}  기준 {r['guideline']:<8} {'충족' if r['ok'] else '미충족' if r['ok'] is False else '-'}  (교재 {r['page']}쪽)")
    ef = diag["emergency_fund"]["project"]
    print(f"[최소유동성(프로젝트 가정)] 필요 {ef['required']:,.0f} / 보유 {ef['cash_equivalents']:,.0f} -> {'충족' if ef['ok'] else '미달'}")
    liq = diag["min_liquidity"]
    print(f"  계산식: {liq['formula']}")
    print(f"  필수 생활비 항목: " + ", ".join(f"{i['name']} {i['monthly']:,.2f}" for i in liq["essential_items"]))
    for p in diag["execution_plan"]:
        print(f"[실행안 {p['no']}] {p['text']} — {p['why']}")
    print(f"[S0 요약] 유동성 위반 첫 달: {sim.summary['first_violation_month']}, 교육 충족: {sim.summary['education_ok']}, "
          f"2041-12 금융자산 {sim.summary['retirement_financial_assets']:,.0f} (목표 {sim.summary['retirement_target']:,.0f})")
    print(f"출력: {out / 'm1_baseline_cashflow.csv'}, {out / 'm1_baseline_diagnosis.json'}")


if __name__ == "__main__":
    main()
