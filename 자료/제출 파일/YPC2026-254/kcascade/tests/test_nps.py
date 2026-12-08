"""국민연금 공단 산식 손계산 (팀 확정표 2차 3)."""
import pytest

from kcascade import months as M
from kcascade.nps import alpha, basic_monthly_2026

A = 319.3511


def test_alpha_schedule():
    assert alpha(1999) == alpha(2007) == 1.8
    assert alpha(2008) == 1.5
    assert alpha(2009) == pytest.approx(1.485) and alpha(2025) == pytest.approx(1.245)
    assert alpha(2026) == alpha(2040) == 1.29


def test_head_hand_calc():
    """가구주: 2000-01 ~ 2034-05 가입 413개월, B = 1.7A.
    α 가입월 합 = 1.8×96 + 1.5×12 + 12×(17×1.5 − 0.015×153) + 1.29×101
                = 172.8 + 18 + 278.46 + 130.29 = 599.55 → 가중 α = 599.55/413 = 1.451695
    A+B = 319.3511 × 2.7 = 862.24797, n = 413 − 240 = 173 → 1 + 0.05×173/12 = 1.7208333
    월액 = 1.451695 × 862.24797 × 1.7208333 / 12 = 179.50 (팀 사전계산 179.1, 허용범위 170~190)"""
    f = basic_monthly_2026(A, 1.7, M.parse("2000-01"), M.parse("2034-05"))
    assert f["months"] == 413 and f["over_20y_months"] == 173
    assert f["alpha_weighted"] * 413 == pytest.approx(599.55)
    assert f["a_plus_b"] == pytest.approx(862.24797)
    assert f["monthly_2026"] == pytest.approx(599.55 / 413 * 862.24797 * (1 + 0.05 * 173 / 12) / 12)
    assert f["monthly_2026"] == pytest.approx(179.50, abs=0.01)
    assert 170 <= f["monthly_2026"] <= 190


def test_spouse_hand_calc():
    """배우자: 2000-01 ~ 2036-09 가입 441개월, B = 1.2A.
    α 합 = 172.8 + 18 + 278.46 + 1.29×129 = 635.67, A+B = 319.3511 × 2.2 = 702.57242, n = 201
    월액 = 635.67/441 × 702.57242 × (1 + 0.05×201/12) / 12 = 155.07 (팀 사전계산 154.8, 허용범위 145~165)"""
    f = basic_monthly_2026(A, 1.2, M.parse("2000-01"), M.parse("2036-09"))
    assert f["months"] == 441 and f["over_20y_months"] == 201
    assert f["alpha_weighted"] * 441 == pytest.approx(635.67)
    assert f["monthly_2026"] == pytest.approx(155.07, abs=0.01)
    assert 145 <= f["monthly_2026"] <= 165


def test_household_uses_formula_and_indexes_to_start(example):
    """개시월 금액 = 2026 가치 × 1.02^(개시연도 − 2026). 가구주 2039-06: 179.50 × 1.02^13 = 232.20"""
    head = next(p for p in example.pensions if p.owner == "head")
    assert head.formula["monthly_2026"] == pytest.approx(179.50, abs=0.01)
    assert head.monthly_at_start == pytest.approx(head.formula["monthly_2026"] * 1.02 ** 13)
    assert head.monthly_at_start == pytest.approx(232.20, abs=0.01)


def test_pension_refreshed_when_retire_age_changes(example):
    """은퇴연령을 바꾸면 가입기간이 바뀌어 연금액도 다시 계산 (E06 — K06 독립검증기가 잡은 오류)."""
    from kcascade.stress import with_retire_ages
    later = with_retire_ages(example, 62, 60)
    h0 = next(p for p in example.pensions if p.owner == "head")
    h1 = next(p for p in later.pensions if p.owner == "head")
    assert h1.formula["months"] == h0.formula["months"] + 24
    assert h1.monthly_at_start > h0.monthly_at_start
