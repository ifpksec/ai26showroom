"""민감도 분석 (팀 확정표 1차 A-3, 2차 8-3): 물가·임금·수익률 ±1%p, 임금 동결, 국가장학금 360, 최소 노후생활비."""
import copy

import pytest

from kcascade import months as M
from kcascade import sensitivity as S
from kcascade.education import plan
from kcascade.model import household_from_raw, load_policy


@pytest.fixture(scope="module")
def rows():
    return {r["key"]: r for r in S.run()}


def test_all_variants_present(rows):
    assert list(rows) == ["base", "inflation+1", "inflation-1", "wage+1", "wage-1", "wage_freeze",
                          "return+1", "return-1", "scholarship", "min_living"]
    assert rows["base"]["threshold_base_duration"] == 306 and rows["base"]["flips"] == []


def test_directions(rows):
    """임금이 높을수록, 물가가 낮을수록 임계점이 크다 (결론 방향 검산)."""
    th = {k: r["threshold_base_duration"] for k, r in rows.items()}
    assert th["wage+1"] > th["base"] > th["wage-1"] > th["wage_freeze"]
    assert th["inflation-1"] > th["base"] > th["inflation+1"]
    assert th["return+1"] >= th["base"] >= th["return-1"]


def test_no_conclusion_flip_reported_as_list(rows):
    """뒤집힘은 flips 목록으로 보고 (현재 예시 고객은 모든 변형에서 S0·S1·S3 충족)."""
    for r in rows.values():
        assert r["flips"] == [k for k in ("s0_goals_met", "s1_goals_met", "s3_goals_met") if r[k] != rows["base"][k]]


def test_scholarship_variant_hand_calc(example_raw):
    """국가장학금 8구간 연 360 → 학기당 180 차감: 2028-02 = 823.15 × 1.03² / 2 − 180 = 256.640."""
    pol = load_policy()
    r = copy.deepcopy(example_raw)
    next(m for k, _, m in S.variants(pol) if k == "scholarship")(r)
    hh = household_from_raw(r, pol)
    t = plan(hh).tuition(hh)
    assert t[M.parse("2028-02")] == pytest.approx(823.15 * 1.03 ** 2 / 2 - 180)
    assert t[M.parse("2028-02")] == pytest.approx(256.640, abs=1e-3)


def test_min_living_variant(example_raw):
    pol = load_policy()
    r = copy.deepcopy(example_raw)
    next(m for k, _, m in S.variants(pol) if k == "min_living")(r)
    assert household_from_raw(r, pol).assumptions.retirement_living["monthly"] == 216.6
