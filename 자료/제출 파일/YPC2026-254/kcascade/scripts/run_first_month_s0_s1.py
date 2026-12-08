"""2026-11 첫 달 현금흐름·재무비율 S0 vs S1, 최소 유동성 보충 이체, 돌봄비 포함 강화 기준 민감도
(팀원 B 2026-11-08 검산 요청 1~4) → outputs/report/first_month_s0_s1.md, .json

    python scripts/run_first_month_s0_s1.py
"""
import copy
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.diagnosis import cashflow_statement, diagnose  # noqa: E402
from kcascade.model import CUSTOMER_PATH, household_from_raw, load_policy  # noqa: E402
from kcascade.scenarios import build_scenarios, net_path, outcome, ordered  # noqa: E402
from kcascade.stress import evaluate, max_affordable_net_care_cost  # noqa: E402

GOAL_KO = {"liquidity": "최소 유동성", "education": "교육자금", "retirement_gap": "은퇴 후 소득공백 유동성",
           "retirement_target": "은퇴목표(금융자산)"}


def load_hh(include_care: bool = False):
    hh = household_from_raw(json.loads(CUSTOMER_PATH.read_text(encoding="utf-8")), load_policy())
    if include_care:
        hh = copy.deepcopy(hh)
        hh.liquidity.include_care = True
    return hh


def first_month(hh, sid):
    case = build_scenarios(hh)[sid]
    f = net_path(case.hh, case.care) if case.care else None
    sim = evaluate(case.hh, f)["sim"]
    d = diagnose(case.hh, sim)
    row = sim.rows[0]
    return {"cf": cashflow_statement(row), "ratios": d["ratios"], "row": row, "ml": d["min_liquidity"]}


def main() -> None:
    hh = load_hh()
    res = {sid: first_month(hh, sid) for sid in ("S0", "S1")}

    # 강화 기준(돌봄비 포함) 민감도: 모든 시나리오 판정 + S1 금액 임계점
    hh_c = load_hh(include_care=True)
    base_cases = ordered(build_scenarios(hh))
    strong_cases = ordered(build_scenarios(hh_c))
    judge = []
    for sid in base_cases:
        a, b = outcome(base_cases[sid]), outcome(strong_cases[sid])
        judge.append({"id": sid, "name": a["name"], "base_ok": a["goals_met"], "base_first": a["first_violation_month"],
                      "strong_ok": b["goals_met"], "strong_first": b["first_violation_month"]})
    s1 = build_scenarios(hh)["S1"].care
    thr_base = max_affordable_net_care_cost(hh, s1.start, s1.duration, s1.growth)["value"]
    thr_strong = max_affordable_net_care_cost(hh_c, s1.start, s1.duration, s1.growth)["value"]
    s1_strong = first_month(hh_c, "S1")

    out = ROOT / "outputs" / "report"
    json.dump({"first_month": {k: {"cashflow": v["cf"], "ratios": [{kk: r[kk] for kk in ("name", "value")} for r in v["ratios"]],
                                   "min_liquidity": v["ml"]} for k, v in res.items()},
               "strong_target": {"s1_first_month_min_liquidity": s1_strong["ml"], "threshold_base": thr_base,
                                 "threshold_strong": thr_strong, "judgements": judge}},
              open(out / "first_month_s0_s1.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)

    n = lambda v: f"{v:,.2f}"  # noqa: E731
    c0, c1 = res["S0"]["cf"], res["S1"]["cf"]
    r0, r1 = res["S0"]["row"], res["S1"]["row"]
    md = ["# 2026-11 첫 달 현금흐름·재무비율 — S0(돌봄 미발생 가정) vs S1(재가돌봄 개시, 실제 고객 상황)", "",
          "단위 만원/월. 숫자는 엔진 출력. 팀원 B 2026-11-08 검산 요청 1~4에 대한 답.", "",
          "> **수정 기록 (E13)**: 돌봄 시나리오의 현금흐름표·재무비율 출력에서 돌봄비 순부담이 총지출에 빠져 있었다"
          " (현금 원장·판정·임계점에는 처음부터 반영돼 있었음 — 표 출력만의 오류). 팀원 B 검산으로 발견해,"
          " 돌봄비 순부담을 **고정지출(정기 지출)**로 총지출에 넣도록 고쳤다. S0 수치와 모든 판정·임계점은 변하지 않는다.", "",
          "## 1. 첫 달 현금흐름표", "",
          "| 구분 | 항목 | S0 돌봄 미발생 | S1 재가돌봄 개시 |", "|---|---|---:|---:|",
          f"| 수입 | 세후 근로소득 | {n(c0['income_net'])} | {n(c1['income_net'])} |",
          f"| 고정지출 | 고정 생활비(보험·관리비·통신) | {n(c0['fixed_expenses_living'])} | {n(c1['fixed_expenses_living'])} |",
          f"| | 주담대 이자 | {n(c0['debt_interest'])} | {n(c1['debt_interest'])} |",
          f"| | **돌봄비 순부담** | {n(c0['care_net'])} | {n(c1['care_net'])} |",
          f"| | 고정지출 합계 | {n(c0['fixed_expenses'])} | {n(c1['fixed_expenses'])} |",
          f"| 변동지출 | 변동 생활비 + 어머니 용돈 | {n(c0['variable_expenses'])} | {n(c1['variable_expenses'])} |",
          f"| 월 총지출 | 고정 + 변동 | **{n(c0['total_spending'])}** | **{n(c1['total_spending'])}** |",
          f"| 저축·투자 | 적립(교육·투자·연금) | {n(c0['savings_contributions'])} | {n(c1['savings_contributions'])} |",
          f"| | 주담대 원금상환 | {n(c0['debt_principal'])} | {n(c1['debt_principal'])} |",
          f"| 잉여 | 수입 − 총지출 − 저축·투자 | **{n(c0['surplus_after_savings'])}** | **{n(c1['surplus_after_savings'])}** |",
          "",
          f"- S1에서는 어머니 용돈 30이 돌봄비에 흡수돼 변동지출에서 빠지고, 돌봄비 순부담 {n(c1['care_net'])}가 고정지출에 들어간다."
          f" 기존 가계 대비 추가 유출 = {n(c1['care_net'])} − 30 = {n(c1['care_net'] - 30)}.",
          f"- 연 1회 세금(재산세 7·9월, 자동차세 6·12월)은 납부월에만 나간다(11월 0). 연 100을 월평균화하면 잉여가 월 약 8.33 줄어든다(현금 원장은 실제 납부월 기준).",
          "", "## 2. 첫 달 재무비율 (교재 64~69쪽 산식)", "",
          "| 지표 | S0 | S1 |", "|---|---:|---:|"]
    for a, b in zip(res["S0"]["ratios"], res["S1"]["ratios"]):
        unit = "개월" if "비상" in a["name"] else "%"
        f = (lambda v: f"{v:.2f}개월") if unit == "개월" else (lambda v: f"{v*100:.2f}%")
        md.append(f"| {a['name']} | {f(a['value'])} | {f(b['value'])} |")
    md += ["", "비상예비자금지표는 교재 기준(현금성자산 2,000 ÷ 월총지출, 보충 이체 전 기초 잔액). 부채 관련 비율은 돌봄과 무관해 같다.", "",
           "## 3. 2026-11 최소 유동성 보충 이체 (실행안 1번)", "",
           "| 항목 | S0 | S1 |", "|---|---:|---:|",
           f"| 최소 유동성 목표 = 6 × (필수 생활비 285.77 + 주담대 원리금 157.34) | {n(res['S0']['ml']['required'])} | {n(res['S1']['ml']['required'])} |",
           f"| 기초 현금(CMA) | {n(r0['cash_open'])} | {n(r1['cash_open'])} |",
           f"| 11월 순유입(현금 이자 포함, 저축 이체 후) | {n(res['S0']['ml']['net_inflow'])} | {n(res['S1']['ml']['net_inflow'])} |",
           f"| 보충 이체 전 월말 현금 | {n(r0['cash_before_refill'])} | {n(r1['cash_before_refill'])} |",
           f"| **투자자산 → CMA 보충 이체** | {n(r0['refill_investments'])} | **{n(r1['refill_investments'])}** |",
           f"| 이체 후 월말 현금 | {n(r0['cash_end'])} | {n(r1['cash_end'])} |", "",
           f"- **실제 고객 상황(S1) 기준 실행안 1번: 2026-11 월말 투자자산 {n(r1['refill_investments'])}만 원을 CMA로 이체.**"
           f" 기존 재료집의 528.63은 S0 기준이었다 (팀원 B 추정 609.5와 일치).",
           f"- 검산: 2,000 + {n(res['S1']['ml']['net_inflow'])} + {n(r1['refill_investments'])} = {n(r1['cash_end'])}.",
           "", "## 4. 최소 유동성 목표의 범위 — 기본 vs 강화(돌봄비 포함) 민감도", "",
           "- **기본 목표(모델 판정 기준)**: 가구의 **기본 필수지출 6개월분** = 6 × (필수 생활비 + 주담대 원리금). 돌봄비는 포함하지 않는다.",
           f"- **강화 목표(민감도)**: 6 × (필수 생활비 + 주담대 원리금 + 돌봄비 순부담). 2026-11 = {n(s1_strong['ml']['required'])}"
           f" → 보충 이체 {n(s1_strong['row']['refill_investments'])}.", "",
           f"| 시나리오 | 기본 목표 판정 | 강화 목표 판정 |", "|---|---|---|"]
    for j in judge:
        fmt = lambda ok, m: "충족" if ok else f"미충족 ({m})"  # noqa: E731
        md.append(f"| {j['id']} {j['name']} | {fmt(j['base_ok'], j['base_first'])} | {fmt(j['strong_ok'], j['strong_first'])} |")
    md += ["", f"- S1 금액 임계점(36개월): 기본 목표 **{thr_base}** → 강화 목표 **{thr_strong}**.",
           "", "## 5. 소비지출 수치의 출처 구분", "",
           "| 구분 | 내용 | 근거 |", "|---|---|---|",
           "| 통계 기반 | 월 소비지출 총액 490.9 | 2025 가계동향조사, 50~54세 맞벌이·3인·자가 61가구 가중평균 490.93 (팀 분석; 필터를 달리한 59가구 재집계 492.92와 비교) |",
           "| 통계 기반 | 사교육비 79.3 | 2025 초중고 사교육비조사, 참여 고등학생 평균 |",
           "| 가상고객 설정 | 보험료 60, 관리비 33.31, 통신 14.80, 식비 133.25, 교통 29.61, 의료 14.80, 여가 88.82, 경조사 37.01 | 총액 490.9 안에서 팀이 정한 배분 (통계에서 직접 관측한 값 아님) |",
           "| 모델 계산 | 고정·변동지출, 저축·투자, 원금상환 재분류 | 교재 59·61쪽 분류를 코드로 적용 |", "",
           "490.9가 MDIS·가계동향 원자료에서 동일하게 재집계되는지는 팀 통계 원장에서 확인할 사항(모델은 이 값을 입력으로 받음)."]
    (out / "first_month_s0_s1.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
