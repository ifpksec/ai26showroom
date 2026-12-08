"""소득 수준 민감도 (부부 근로소득 기본·×0.7·×0.5)."""
import copy
import json

import pytest

from kcascade.model import CUSTOMER_PATH, household_from_raw, load_policy
from kcascade.sensitivity_income import FACTORS, MODES, run, scale_income


@pytest.fixture(scope="module")
def raw():
    return json.loads(CUSTOMER_PATH.read_text(encoding="utf-8"))


@pytest.fixture(scope="module")
def all_rows(raw):
    return run(copy.deepcopy(raw))


@pytest.fixture(scope="module")
def rows(all_rows):
    """방식 A (소득만 줄임)"""
    return {r["label"]: r for r in all_rows if r["mode"] == "income"}


@pytest.fixture(scope="module")
def rows_b(all_rows):
    """방식 B (소득 + 생활비·저축 같은 비율)"""
    return {r["label"]: r for r in all_rows if r["mode"] == "income_spending"}


def test_scale_changes_only_income(raw):
    before = copy.deepcopy(raw)
    r = scale_income(raw, 0.7)
    assert raw == before  # 원본 불변
    for k in ("assets", "debts", "expenses", "savings_plans", "goals", "care", "assumptions", "retirement_benefits"):
        assert r[k] == raw[k], k  # 자산·부채·지출 등 그대로
    sal = {i["id"]: i for i in r["incomes"]}
    assert sal["salary_head"]["net_monthly"] == pytest.approx(392) and sal["salary_head"]["gross_monthly"] == pytest.approx(504)
    assert sal["nps_head"]["b_ratio"] == pytest.approx(1.19)


def test_hand_calc_income_x07(rows):
    """손계산(×0.7): 부부 세후 (560 + 360) × 0.7 = 644.
    DB 퇴직금은 세전 월급에 정비례 → 가구주 16,379.80 × 0.7 = 11,465.86.
    국민연금은 (A + B)에 비례하고 B = b_ratio × A → 가구주 179.50 × (1 + 1.7 × 0.7) / (1 + 1.7) = 179.50 × 2.19 / 2.7
    = 145.59, 배우자 155.07 × (1 + 1.2 × 0.7) / (1 + 1.2) = 155.07 × 1.84 / 2.2 = 129.70."""
    b, r = rows["기본"], rows["×0.7"]
    assert r["head_net"] + r["spouse_net"] == pytest.approx(644)
    assert r["db_head_gross"] == pytest.approx(16379.80 * 0.7, abs=0.01)
    assert r["db_spouse_gross"] == pytest.approx(b["db_spouse_gross"] * 0.7)
    assert r["nps_head_2026"] == pytest.approx(179.50 * 2.19 / 2.7, abs=0.01)
    assert r["nps_spouse_2026"] == pytest.approx(155.07 * 1.84 / 2.2, abs=0.01)
    assert b["nps_head_2026"] * 2.19 / 2.7 == pytest.approx(r["nps_head_2026"])


def test_base_row_matches_main_results(rows):
    b = rows["기본"]
    m3 = json.loads((CUSTOMER_PATH.parents[1] / "outputs" / "m3_results.json").read_text(encoding="utf-8"))["scenarios"]
    assert b["threshold"] == 306 and b["threshold_duration"] == 36
    assert b["s1_goals_met"] is m3["S1"]["goals_met"] is True
    assert b["s8_first_violation"] == m3["S8"]["first_violation_month"] == "2028-06"


def test_lower_income_breaks_earlier(rows):
    order = [rows[lab] for _, lab in FACTORS]
    assert [r["threshold"] for r in order[1:]] == [None, None]          # 기준선부터 미충족 → 임계점 없음
    assert all(not r["s0_goals_met"] for r in order[1:])
    months = [r["s8_first_violation"] for r in order]
    assert months == sorted(months, reverse=True)                       # 소득이 낮을수록 더 일찍 깨짐
    assert all(r["s1_net_first_month"] == order[0]["s1_net_first_month"] for r in order)  # 순돌봄비는 소득과 무관
    assert all(r["s1_first_goal"] == "liquidity" for r in order[1:])


def test_min_liquidity_unchanged(raw):
    pol = load_policy()
    from kcascade.cashflow import simulate
    a = simulate(household_from_raw(raw, pol)).rows[0]["min_liquidity"]
    b = simulate(household_from_raw(scale_income(raw, 0.5), pol)).rows[0]["min_liquidity"]
    assert a == b


def test_mode_b_scales_consumption_and_savings_only(raw):
    r = scale_income(raw, 0.5, "income_spending")
    e0, e1 = {e["id"]: e for e in raw["expenses"]}, {e["id"]: e for e in r["expenses"]}
    for i, e in e0.items():
        if e.get("category") == "consumption":
            assert e1[i]["monthly"] == pytest.approx(e["monthly"] * 0.5), i
        else:  # 보험료·세금·대학 생활비·어머니 용돈·자동차 교체 그대로
            assert e1[i] == e, i
    assert [s["monthly"] for s in r["savings_plans"]] == pytest.approx([s["monthly"] * 0.5 for s in raw["savings_plans"]])
    for k in ("assets", "debts", "goals", "care", "assumptions", "retirement_benefits"):
        assert r[k] == raw[k], k  # 주담대·등록금·돌봄비·은퇴 후 생활비 가정 그대로
    with pytest.raises(ValueError):
        scale_income(raw, 0.5, "nope")


def test_hand_calc_mode_b_x07(rows, rows_b):
    """손계산(방식 B ×0.7): 소비지출 430.90 × 0.7 = 301.63, 월 저축 (50 + 30 + 20 + 15) × 0.7 = 80.50.
    최소 유동성(2026-11) = 6 × (필수 생활비 + 주담대). 필수 소비지출(관리비 33.31 + 통신 14.8 + 식비 133.25 + 교통 29.61
    + 의료 14.8 = 225.77)만 30% 줄고 보험료 60·주담대는 그대로 → 2,658.68 − 6 × 0.3 × 225.77 = 2,658.68 − 406.39 = 2,252.29."""
    b0, b = rows_b["기본"], rows_b["×0.7"]
    assert b["consumption_monthly"] == pytest.approx(301.63, abs=0.005)
    assert b["savings_monthly"] == pytest.approx(80.5)
    assert b0["min_liquidity_2026_11"] == pytest.approx(2658.68, abs=0.005)
    assert b["min_liquidity_2026_11"] == pytest.approx(2658.68 - 6 * 0.3 * 225.77, abs=0.01)
    # 소득·연금·퇴직금은 방식 A와 같다
    for k in ("head_net", "nps_head_2026", "nps_spouse_2026", "db_head_gross", "db_spouse_gross"):
        assert b[k] == pytest.approx(rows["×0.7"][k])


def test_mode_b_results(rows, rows_b):
    assert rows_b["기본"]["threshold"] == rows["기본"]["threshold"] == 306  # 기본은 두 방식이 같다
    b7, b5 = rows_b["×0.7"], rows_b["×0.5"]
    assert b7["s0_goals_met"] and b7["threshold"] is not None and b7["threshold"] < 306
    # 임계점이 S1 첫 달 순부담보다 낮으면 S1은 미충족이어야 한다 (판정 일관성)
    assert (b7["threshold"] < b7["s1_net_first_month"]) == (not b7["s1_goals_met"])
    assert b5["threshold"] is None and not b5["s0_goals_met"]
    for lab in ("×0.7", "×0.5"):  # 생활비·저축도 줄이면 소득만 줄일 때보다 늦게 깨진다
        assert rows_b[lab]["s8_first_violation"] > rows[lab]["s8_first_violation"]
        assert rows_b[lab]["s1_first_violation"] > rows[lab]["s1_first_violation"]
    assert len(MODES) == 2
