"""엔진 B·C: 임계점, 개입 시점, 충격 전이."""
import pytest

from kcascade import months as M
from kcascade.care import Contribution, scenario_from_household
from kcascade.stress import (_max_feasible_int, constant_path, evaluate, judge, max_affordable_care_months,
                             max_affordable_net_care_cost, transmission)
from tests.conftest import toy_customer

NOV = M.parse("2026-11")


@pytest.fixture
def flat(write_customer):
    """손계산용: 세후 300, 고정필수 100, 현금 1,000, 부채·적립·등록금 없음, 수익률 0, 4개월(2026-11~2027-02).
    최소유동성 = 6 × 100 = 600, 월 잉여 200."""
    d = toy_customer()
    d["expenses"] = d["expenses"][:1]
    d["debts"], d["savings_plans"] = [], []
    d["assets"][2]["balance"] = 0
    d["goals"][0]["first_academic_year"] = 2030
    return write_customer(d)


def test_threshold_hand_calc(flat):
    """k개월 후 현금 = 1000 + k(200 − C) ≥ 600 (k=1..4) → C ≤ 200 + 400/4 = 300.
    C=301이면 4개월째 1000 − 404 = 596 < 600 → 2027-02 위반."""
    t = max_affordable_net_care_cost(flat, NOV, None, 0.0)
    assert t["value"] == 300 and isinstance(t["value"], int)
    assert t["check_value_feasible"] and not t["check_value_plus_1_feasible"]
    assert t["first_violation_month_at_value_plus_1"] == "2027-02"
    assert t["method"] == "binary"


def test_duration_hand_calc(flat):
    """월 400 돌봄비 D개월: 최저점 k=D에서 1000 − 200D ≥ 600 → D ≤ 2. D=3이면 2027-01 현금 400 < 600."""
    d = max_affordable_care_months(flat, 400.0, start=NOV, growth=0.0)
    assert d["value"] == 2
    assert d["last_affordable_care_month"] == "2026-12"
    assert d["first_violation_month_at_value_plus_1"] == "2027-01"
    assert d["censored"] is False


def test_duration_censored_at_horizon(flat):
    d = max_affordable_care_months(flat, 100.0, start=NOV, growth=0.0)
    assert d["value"] == 4 and d["censored"] is True


def test_monotone_fallback_detects_non_monotone():
    f = lambda x: x <= 10 or 20 <= x <= 25  # noqa: E731
    r = _max_feasible_int(f, 0, 1000, 64)
    assert r["method"].startswith("linear_scan")
    assert r["value"] == 25


def test_monotone_binary_matches_linear():
    f = lambda x: x <= 137  # noqa: E731
    assert _max_feasible_int(f, 0, 100000, 64)["value"] == 137
    r = _max_feasible_int(lambda x: True, 0, 500, 64)
    assert r["value"] == 500 and r["capped"] is True


def test_example_threshold_integer_boundary(example):
    t = max_affordable_net_care_cost(example, NOV, 60, 0.03)
    v = t["value"]
    assert isinstance(v, int) and v > 0
    assert evaluate(example, constant_path(v, NOV, 60, 0.03))["goals_met"]
    assert not evaluate(example, constant_path(v + 1, NOV, 60, 0.03))["goals_met"]


def test_threshold_non_increasing_with_duration(example):
    """기간이 길수록 임계점은 같거나 작다. 예시 고객: 36개월 306 (2029-04 유동성) > 60개월 287 = 120개월 287
    (둘 다 2031-06 차량 교체 다음 달 2031-07 유동성이 결정 — 그 뒤에는 퇴직금 유입으로 여유가 생김) > 무기한 202."""
    vals = [max_affordable_net_care_cost(example, NOV, d, 0.03)["value"] for d in (36, 60, 120, None)]
    assert vals == [306, 287, 287, 202]
    assert all(a >= b for a, b in zip(vals, vals[1:]))


def test_threshold_unchanged_by_contribution_but_verdict_changes(example):
    """설계서 Ⅱ-3 / CLAUDE.md: 누나 분담이 확정되면 임계점은 그대로, 순부담과 판정만 바뀐다.
    물가 0, 60개월. 시설 총부담 = 임계점 + 40 이 되도록 비급여를 맞춘다."""
    dur = 60
    t = max_affordable_net_care_cost(example, NOV, dur, 0.0)
    T = t["value"]
    copay = 8.634 * 30.4 * 0.20
    base = scenario_from_household(example, "facility", duration=dur, growth=0.0, facility_uncovered=T + 40 - copay,
                                   days_basis="average")  # 월평균 30.4일로 고정해 매달 같은 금액
    unconfirmed = base.with_(contributions=(Contribution("sibling", "누나", 40, "needs_confirmation"),))
    confirmed = base.with_(contributions=(Contribution("sibling", "누나", 40, "confirmed", approved=True),))

    j1, j2 = judge(example, unconfirmed), judge(example, confirmed)
    assert j1["threshold"] == j2["threshold"] == T
    assert j1["net_burden_first_month"] == pytest.approx(T + 40)
    assert j1["verdict"] == "초과" and j1["within_threshold_first_month"] is False
    assert j1["excluded_contributions"][0]["id"] == "sibling"
    assert j2["net_burden_first_month"] == pytest.approx(T)
    assert j2["verdict"] == "충족" and j2["within_threshold_first_month"] is True
    assert j2["consistency_note"] is None


def test_first_violation_events_sorted(example):
    ev = evaluate(example, constant_path(400, NOV, None, 0.03))
    months = [M.parse(e["month"]) for e in ev["events"]]
    assert months == sorted(months)
    assert ev["first_violation_month"] == ev["events"][0]["month"]
    assert {e["goal"] for e in ev["events"]} >= {"liquidity", "retirement_target"}


def test_baseline_has_no_violation(example):
    ev = evaluate(example)
    assert ev["goals_met"] and ev["first_violation_month"] is None and ev["events"] == []


def test_transmission(example):
    sc = scenario_from_household(example, "home", duration=60)
    tr = transmission(example, sc)
    for row in tr["monthly"]:
        # 돌봄 기간에는 어머니 용돈 30(물가 반영)이 순부담으로 흡수되므로 차이 = −순부담 + 흡수된 용돈
        assert row["net_cashflow_diff"] == pytest.approx(-row["net_care"] + row["allowance_absorbed"])
    assert tr["monthly"][0]["allowance_absorbed"] == pytest.approx(30)
    assert tr["monthly"][0]["net_cashflow_diff"] == pytest.approx(-110.8942 + 30)
    assert tr["care_total_net_in_sim"] == pytest.approx(sum(r["net_care"] for r in tr["monthly"]))
    assert tr["retirement"]["assets_shock"] < tr["retirement"]["assets_base"]
    assert len(tr["excluded_contributions"]) == 2
    v = {(x["head_retire_age"], x["spouse_retire_age"]): x for x in tr["retire_timing"]}
    assert v[(62, 60)]["shock_retirement_assets"] > v[(60, 60)]["shock_retirement_assets"]
    assert {p["status"] for p in tr["policy_basis"]} <= {"confirmed", "needs_confirmation", "assumed"}


def test_60_120_threshold_equal_reason(example):
    """5차 4: 60·120개월 임계점이 같은 이유 — 임계점+1에서 처음 깨지는 달(2031-07, 2031-06 차량 교체 직후)이
    60개월 돌봄 종료월(2031-10)보다 앞이라 그 뒤 돌봄 기간 차이가 결속하지 않음."""
    from kcascade.stress import threshold_table
    t = {r["label"]: r for r in threshold_table(example, NOV, 0.03)}
    assert t["60개월"]["threshold"] == t["120개월"]["threshold"]
    assert t["60개월"]["binding_month_at_plus_1"] == t["120개월"]["binding_month_at_plus_1"] == "2031-07"
    assert M.parse("2031-07") < M.parse(t["60개월"]["care_end_month"]) == M.parse("2031-10")
    assert "same_as_previous_reason" in t["120개월"] and "결속하지 않음" in t["120개월"]["same_as_previous_reason"]
    assert t["36개월"]["threshold"] > t["60개월"]["threshold"]


def test_duration_threshold_is_censored(example):
    """기간 임계점 182개월은 분석기간 끝까지 실패 없음(우측 절단) — 최대 지속기간이라는 뜻이 아니다. 장기 참고값 함께."""
    from kcascade.care import scenario_from_household
    from kcascade.stress import UNLIMITED_DEFINITION
    r = max_affordable_care_months(example, scenario_from_household(example, "home"))
    assert r["censored"] and r["label"] == "분석기간 내 실패 없음(≥182개월, censored)"
    assert r["long_term_reference_months"] is None or r["long_term_reference_months"] > 182
    assert "2041-12" in UNLIMITED_DEFINITION and "장기 보조계산" in UNLIMITED_DEFINITION
