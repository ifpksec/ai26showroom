"""국민연금 B값(생애 평균 재평가소득 / A) ± 민감도 — 검토표 B 항목. 기본값(1.7A·1.2A)은 바꾸지 않는다.
    python scripts/run_nps_b_sensitivity.py → outputs/report/nps_b_sensitivity.md
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.model import CUSTOMER_PATH, household_from_raw, load_policy  # noqa: E402
from kcascade.scenarios import build_scenarios, outcome  # noqa: E402
from kcascade.stress import max_affordable_net_care_cost  # noqa: E402

CASES = [("기본", 1.7, 1.2), ("낮음 (각 −0.3A)", 1.4, 0.9), ("높음 (각 +0.3A)", 2.0, 1.5), ("매우 낮음 (둘 다 A값 = 평균소득)", 1.0, 1.0)]


def run(bh, bs):
    raw = json.loads(CUSTOMER_PATH.read_text(encoding="utf-8"))
    def walk(o):
        if isinstance(o, dict):
            if o.get("id") == "nps_head":
                o["b_ratio"] = bh
            if o.get("id") == "nps_spouse":
                o["b_ratio"] = bs
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(raw)
    hh = household_from_raw(raw, load_policy())
    nps = {p.owner: p for p in hh.pensions if p.join_month is not None}
    cs = build_scenarios(hh)
    s1, s8 = outcome(cs["S1"]), outcome(cs["S8"])
    sc = cs["S1"].care
    thr = [max_affordable_net_care_cost(hh, sc.start, d, sc.growth)["value"] for d in (36, None)]
    return nps, s1, s8, thr


def main():
    ok = lambda v: "충족" if v else "미충족"  # noqa: E731
    md = ["# 국민연금 B값 민감도", "", "단위 만원. B = 생애 평균 재평가 기준소득월액 ÷ A값. 기본(1.7·1.2)은 가정이며 실제 가입이력이 없다. 다른 입력은 모두 동일.", "",
          "| 케이스 | B 가구주/배우자 | 국민연금 2026 가치 가구주/배우자 | S1 판정 | S1 2041-12 은퇴 금융자산 | S1 장기 95세 | 금액 임계점 36개월 / 지속 | S8 판정 (최초 위반) |",
          "|---|---|---|---|---:|---|---|---|"]
    for name, bh, bs in CASES:
        nps, s1, s8, thr = run(bh, bs)
        md.append(f"| {name} | {bh}A / {bs}A | {nps['head'].formula['monthly_2026']:.2f} / {nps['spouse'].formula['monthly_2026']:.2f} | {ok(s1['goals_met'])} | "
                  f"{s1['retirement_assets_2041_12']:,.0f} | {ok(s1['long_term_95_ok'])} | {thr[0]} / {thr[1]} | {ok(s8['goals_met'])} ({s8['first_violation_month']}) |")
    md += ["", "- 국민연금은 2039-06(가구주)부터 들어오므로 2041-12까지의 판정에는 영향이 작고, 영향은 주로 장기 보조계산과 '지속' 임계점에 나타난다.",
           "- 보고서 표기: '국민연금공단 확정 예상수령액'이 아니라 'B값 가정에 따른 모형 추정치'.", ""]
    (ROOT / "outputs" / "report" / "nps_b_sensitivity.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
