"""소득 수준 민감도: 부부 근로소득 기본 · ×0.7 · ×0.5 — 두 방식.

방식 A (income): 소득만 줄인다 — 아래 '바꾸지 않는 것'은 그대로.
방식 B (income_spending): 소득과 함께 생활비(지출 중 category="consumption" 항목)와 월 저축 계획(savings_plans 전부)도
  같은 비율로 줄인다. 주담대·등록금·보장성 보험료·연 1회 세금(재산세·자동차세)·돌봄비는 그대로. 소비지출이 아닌
  자녀 대학 생활비(education)·어머니 용돈(transfer)·자동차 교체(one_time)·은퇴 후 생활비 가정도 그대로.
  최소 유동성 = 6 × (필수 생활비 + 주담대)이므로 방식 B에서는 필수 소비지출이 줄어든 만큼 최소 유동성도 낮아진다.

바꾸는 것 (고객 JSON 사본만 — data/customer_example.json 원본은 그대로):
  - 부부 근로소득: 세전(gross)·세후(net) 월급을 같은 비율로 곱한다 (누진세율 변화는 반영하지 않는 단순화).
  - 국민연금: 공단 산식의 B(본인 생애 평균 재평가소득 = b_ratio × A)를 같은 비율로 낮춰 다시 계산한다
    (생애 소득도 같은 비율이라고 가정). A값·가입기간·개시 연령은 그대로.
  - DB 퇴직금: 퇴직 직전 3개월 평균 세전 월급 × 근속연수 — 바뀐 세전 월급으로 엔진이 다시 계산한다.
바꾸지 않는 것: 자산·부채(주담대 상환 일정 포함)·지출(필수 생활비·저축 계획·교육비)·돌봄비·분담 가정·물가·수익률.
최소 유동성은 필수 생활비 + 주담대 기준이라 소득과 무관하게 같다.
"""
from __future__ import annotations

import copy
import json

from .cashflow import db_lump_sum_gross, simulate
from .model import CUSTOMER_PATH, household_from_raw, load_policy
from .scenarios import build_scenarios, outcome
from .stress import max_affordable_net_care_cost

FACTORS = ((1.0, "기본"), (0.7, "×0.7"), (0.5, "×0.5"))
MODES = (("income", "A 소득만 줄임"), ("income_spending", "B 소득 + 생활비·저축 같은 비율"))
SCALED_EXPENSE_CATEGORY = "consumption"
UNCHANGED_B = ("주담대·등록금·보장성 보험료·연 1회 세금(재산세·자동차세)·돌봄비, 소비지출이 아닌 자녀 대학 생활비·어머니 용돈·"
               "자동차 교체, 자산·은퇴 후 생활비 가정·분담 가정·물가·수익률은 그대로")
UNCHANGED = "자산·부채(주담대 포함)·지출(필수 생활비·저축·교육비)·돌봄비·분담 가정·물가·수익률은 그대로"


def scale_income(raw: dict, k: float, mode: str = "income") -> dict:
    """부부 근로소득(세전·세후)과 국민연금 B 비율을 k배 한 고객 JSON 사본.
    mode="income_spending"이면 소비지출 항목과 월 저축 계획도 k배."""
    if mode not in dict(MODES):
        raise ValueError(mode)
    r = copy.deepcopy(raw)
    if mode == "income_spending":
        for e in r["expenses"]:
            if e.get("category") == SCALED_EXPENSE_CATEGORY:
                e["monthly"] = e["monthly"] * k
        for sp in r["savings_plans"]:
            sp["monthly"] = sp["monthly"] * k
    for inc in r["incomes"]:
        if inc["type"] == "salary":
            inc["net_monthly"] = inc["net_monthly"] * k
            inc["gross_monthly"] = inc["gross_monthly"] * k
        elif inc["type"] == "national_pension" and inc.get("b_ratio") is not None:
            inc["b_ratio"] = inc["b_ratio"] * k
    return r


def run(raw: dict | None = None, policy=None, modes=MODES) -> list[dict]:
    raw = raw if raw is not None else json.loads(CUSTOMER_PATH.read_text(encoding="utf-8"))
    policy = policy or load_policy()
    rows = []
    for (mode, mode_label), (k, label) in ((m, f) for m in modes for f in FACTORS):
        r_ = scale_income(raw, k, mode)
        hh = household_from_raw(r_, policy)
        sim0 = simulate(hh).rows[0]
        cases = build_scenarios(hh)
        s0, s1, s8 = outcome(cases["S0"]), outcome(cases["S1"]), outcome(cases["S8"])
        sc = cases["S1"].care
        th = max_affordable_net_care_cost(hh, sc.start, sc.duration, sc.growth)
        sal = {s.owner: s for s in hh.salaries}
        nps = {p.owner: p.formula["monthly_2026"] for p in hh.pensions if p.formula}
        rows.append({
            "mode": mode, "mode_label": mode_label, "factor": k, "label": label,
            "consumption_monthly": sum(e["monthly"] for e in r_["expenses"] if e.get("category") == SCALED_EXPENSE_CATEGORY),
            "savings_monthly": sum(sp["monthly"] for sp in r_["savings_plans"]),
            "min_liquidity_2026_11": sim0["min_liquidity"],
            "head_net": sal["head"].net_monthly, "spouse_net": sal["spouse"].net_monthly,
            "head_gross": sal["head"].gross_monthly, "spouse_gross": sal["spouse"].gross_monthly,
            "nps_head_2026": nps["head"], "nps_spouse_2026": nps["spouse"],
            "db_head_gross": db_lump_sum_gross(hh, "head")[0], "db_spouse_gross": db_lump_sum_gross(hh, "spouse")[0],
            "threshold_duration": sc.duration, "threshold": th["value"],
            "threshold_binding_month": th.get("first_violation_month_at_value_plus_1"),
            "threshold_note": th.get("reason"),
            "s0_goals_met": s0["goals_met"], "s0_first_violation": s0["first_violation_month"],
            "s0_first_goal": s0["events"][0]["goal"] if s0["events"] else None,
            "s1_net_first_month": s1["net_burden_first_month"],
            "s1_goals_met": s1["goals_met"], "s1_first_violation": s1["first_violation_month"],
            "s1_first_goal": s1["events"][0]["goal"] if s1["events"] else None,
            "s1_failed_goals": sorted({e["goal"] for e in s1["events"]}),
            "s8_goals_met": s8["goals_met"], "s8_first_violation": s8["first_violation_month"],
            "s8_first_goal": s8["events"][0]["goal"] if s8["events"] else None,
            "s8_failed_goals": sorted({e["goal"] for e in s8["events"]}),
            "s1_retirement_assets_2041_12": s1["retirement_assets_2041_12"],
            "s8_retirement_assets_2041_12": s8["retirement_assets_2041_12"],
        })
    return rows
