"""소득 수준 민감도 (부부 근로소득 기본·×0.7·×0.5, 방식 A 소득만 / B 소득+생활비·저축) → outputs/sensitivity_income.md, .csv

    python scripts/run_sensitivity_income.py
"""
import csv
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.sensitivity_income import FACTORS, MODES, UNCHANGED, UNCHANGED_B, run  # noqa: E402

GOAL_KO = {"liquidity": "최소 유동성", "education": "교육자금", "retirement_gap": "은퇴 후 소득공백 유동성",
           "retirement_target": "은퇴목표(금융자산)"}


def verdict(ok, month, goal):
    return "충족" if ok else f"미충족 — {month} {GOAL_KO.get(goal, goal)}"


def n(v, d=2):
    return f"{v:,.{d}f}"


def main() -> None:
    rows = run()
    out = ROOT / "outputs"
    with open(out / "sensitivity_income.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: (round(v, 4) if isinstance(v, float) else "|".join(v) if isinstance(v, list) else v)
                        for k, v in r.items()})
    by = {(r["mode"], r["label"]): r for r in rows}
    labels = [lab for _, lab in FACTORS]
    md = ["# 소득 수준 민감도 — 부부 근로소득 기본 · ×0.7 · ×0.5 (방식 A·B)", "",
          "단위 만원. 숫자는 엔진 출력(`kcascade/sensitivity_income.py`). 고객 JSON 사본만 바꾸고 원본은 그대로.", "",
          "## 두 방식", "",
          "- 공통으로 바꾼 것: 부부 근로소득 — 세전·세후 월급을 같은 비율로 곱함(누진세율 변화는 반영하지 않는 단순화). "
          "국민연금은 공단 산식의 B(본인 생애 평균 재평가소득 = b_ratio × A)를 같은 비율로 낮춰 다시 계산(생애 소득도 같은 비율 가정, "
          "A값·가입기간·개시 연령 그대로). DB 퇴직금은 바뀐 세전 월급(퇴직 직전 3개월 평균 × 근속연수)으로 다시 계산.",
          f"- **방식 A — 소득만 줄임**: {UNCHANGED}. 최소 유동성도 그대로.",
          "- **방식 B — 소득 + 생활비·저축 같은 비율**: 생활비(지출 중 소비지출 항목: 관리비·공과금, 통신, 식비·생활용품, 교통, "
          "의료, 자녀 사교육, 여가, 경조사)와 월 저축 계획(교육자금·투자·연금계좌 4개)도 같은 비율로 줄임. "
          f"{UNCHANGED_B}. 필수 소비지출이 줄어 최소 유동성(6 × (필수 생활비 + 주담대))도 낮아진다.", "",
          "## 소득·지출·연금·퇴직금", "",
          "| 경우 | 부부 세후 합계 | 국민연금 월액(2026 가치) 가구주 / 배우자 | DB 퇴직금(세전) 가구주 / 배우자 | "
          "소비지출 월 A / B | 월 저축 A / B | 최소 유동성 2026-11 A / B |",
          "|---|---:|---:|---:|---:|---:|---:|"]
    for lab in labels:
        a_, b_ = by[("income", lab)], by[("income_spending", lab)]
        md.append(f"| {lab} | {n(a_['head_net'] + a_['spouse_net'])} | {n(a_['nps_head_2026'])} / {n(a_['nps_spouse_2026'])} | "
                  f"{n(a_['db_head_gross'])} / {n(a_['db_spouse_gross'])} | {n(a_['consumption_monthly'])} / "
                  f"{n(b_['consumption_monthly'])} | {n(a_['savings_monthly'])} / {n(b_['savings_monthly'])} | "
                  f"{n(a_['min_liquidity_2026_11'])} / {n(b_['min_liquidity_2026_11'])} |")

    def th(r):
        return (f"{r['threshold']} (한 단계 위 {r['threshold_binding_month']}에 깨짐)" if r["threshold"] is not None
                else "없음 — 돌봄 없는 기준선부터 미충족")
    md += ["", f"## 금액 임계점({rows[0]['threshold_duration']}개월)과 판정 — 방식 A vs B", "",
           "| 경우 | 방식 | 돌봄 없음 S0 | 금액 임계점 (월 순돌봄비) | S1 재가·부인 계속 근무 | S8 간병퇴직 | 2041-12 은퇴자산 S1 / S8 |",
           "|---|---|---|---|---|---|---:|"]
    for lab in labels:
        for mode, mlab in MODES:
            r = by[(mode, lab)]
            md.append(f"| {lab} | {mlab} | {verdict(r['s0_goals_met'], r['s0_first_violation'], r['s0_first_goal'])} | {th(r)} | "
                      f"{verdict(r['s1_goals_met'], r['s1_first_violation'], r['s1_first_goal'])} | "
                      f"{verdict(r['s8_goals_met'], r['s8_first_violation'], r['s8_first_goal'])} | "
                      f"{n(r['s1_retirement_assets_2041_12'], 0)} / {n(r['s8_retirement_assets_2041_12'], 0)} |")
    md += ["", "## 읽는 법", "",
           "- 금액 임계점은 돌봄 없는 기준선(S0)이 모든 목표를 지킬 때만 정의된다. 기준선부터 깨지면 '없음'으로 표시한다 "
           "(어떤 순돌봄비도 감당할 수 없다는 뜻 — 0으로 바꾸지 않음).",
           "- '처음 깨지는 달'은 월별 판정에서 처음 목표가 깨지는 달과 그 목표다.",
           f"- S1의 첫 달 순부담({n(rows[0]['s1_net_first_month'])})은 돌봄비 구조(제도값)만으로 정해져 소득·방식과 무관하게 같다.",
           "- 방식 A는 '같은 지출 구조에서 소득만 줄면 어디서 먼저 깨지는가'를 보는 스트레스 점검이고, 방식 B는 소득에 맞춰 "
           "생활비·저축도 줄어드는 가구에 가깝다. B에서도 그대로 두는 고정 지출(주담대·등록금·보험료·세금·돌봄비)의 비중이 "
           "커지므로 소득이 줄면 여전히 판정이 나빠진다.", ""]
    (out / "sensitivity_income.md").write_text("\n".join(md), encoding="utf-8")
    print("\n".join(md))


if __name__ == "__main__":
    main()
