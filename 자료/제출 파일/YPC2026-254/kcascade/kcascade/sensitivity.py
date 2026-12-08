"""민감도 분석 (팀 확정표 1차 A-3, 2차 0·6·8-3).

물가·임금·수익률 각 ±1%p, 임금 동결(0%), 국가장학금 8구간 연 360, 최소 노후생활비 216.6.
변형마다 고객 JSON을 바꿔 Household를 다시 만들고(국민연금 개시액 등 파생값도 함께 갱신),
핵심 결론(S0 충족 / S1 판정 / S3 판정)과 임계점이 기준과 같은지 비교한다.
"""
from __future__ import annotations

import copy
import json

from .care import net_path
from .model import CUSTOMER_PATH, household_from_raw, load_policy
from .scenarios import build_scenarios
from .stress import evaluate, max_affordable_care_months, max_affordable_net_care_cost


def _shift_returns(raw, d):
    raw["assumptions"]["returns"] = {k: v + d for k, v in raw["assumptions"]["returns"].items()}
    raw["assumptions"]["post_2041_return"] += d


def _shift_wages(raw, value=None, d=0.0):
    for inc in raw["incomes"]:
        if inc["type"] == "salary":
            inc["annual_growth"] = value if value is not None else inc["annual_growth"] + d


def variants(policy) -> list[tuple[str, str, callable]]:
    sch = policy["national_scholarship_bracket8_annual"].value
    mn = policy["retirement_living_cost_couple_2024"].value["minimum"]
    return [
        ("base", "기준", lambda r: None),
        ("inflation+1", "물가 +1%p", lambda r: r["assumptions"].__setitem__("inflation", r["assumptions"]["inflation"] + 0.01)),
        ("inflation-1", "물가 −1%p", lambda r: r["assumptions"].__setitem__("inflation", r["assumptions"]["inflation"] - 0.01)),
        ("wage+1", "임금 +1%p", lambda r: _shift_wages(r, d=0.01)),
        ("wage-1", "임금 −1%p", lambda r: _shift_wages(r, d=-0.01)),
        ("wage_freeze", "임금 동결 (0%)", lambda r: _shift_wages(r, value=0.0)),
        ("return+1", "수익률 +1%p", lambda r: _shift_returns(r, 0.01)),
        ("return-1", "수익률 −1%p", lambda r: _shift_returns(r, -0.01)),
        ("scholarship", f"국가장학금 8구간 연 {sch:.0f}", lambda r: next(
            g for g in r["goals"] if g["id"] == "education").__setitem__("scholarship_annual", sch)),
        ("min_living", f"최소 노후생활비 {mn}", lambda r: r["assumptions"]["retirement_living"].__setitem__("monthly", mn)),
    ]


def run(raw: dict | None = None, policy=None) -> list[dict]:
    raw = raw if raw is not None else json.loads(CUSTOMER_PATH.read_text(encoding="utf-8"))
    policy = policy or load_policy()
    rows, base = [], None
    for key, label, mutate in variants(policy):
        r = copy.deepcopy(raw)
        mutate(r)
        hh = household_from_raw(r, policy)
        cases = build_scenarios(hh)
        s0 = evaluate(hh)
        s1 = evaluate(hh, net_path(hh, cases["S1"].care))
        s3 = evaluate(hh, net_path(hh, cases["S3"].care))
        sc = cases["S1"].care
        th = max_affordable_net_care_cost(hh, sc.start, sc.duration, sc.growth)["value"]
        months = max_affordable_care_months(hh, sc.with_(duration=None))
        row = {"key": key, "label": label,
               "s0_goals_met": s0["goals_met"], "s0_first_violation": s0["first_violation_month"],
               "s1_goals_met": s1["goals_met"], "s1_first_violation": s1["first_violation_month"],
               "s3_goals_met": s3["goals_met"],
               "threshold_base_duration": th, "max_care_months_s1": months["value"],
               "max_care_months_censored": bool(months.get("censored")),
               "retirement_assets_2041_12_s0": s0["summary"]["retirement_financial_assets"],
               "retirement_need_pv_raw_s0": s0["summary"]["retirement_need_pv_raw"]}
        if base is None:
            base = row
        row["flips"] = [k for k in ("s0_goals_met", "s1_goals_met", "s3_goals_met") if row[k] != base[k]]
        row["threshold_change"] = None if th is None or base["threshold_base_duration"] is None else \
            th - base["threshold_base_duration"]
        rows.append(row)
    return rows
