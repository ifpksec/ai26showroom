"""2027 장기요양 공식 수가 버전(official2027) — 손계산, 기본 버전 불변, 반올림 정책."""
import copy

import pytest

from kcascade import months as M
from kcascade.care import breakdown
from kcascade.model import load_household
from kcascade.scenarios import build_scenarios, outcome


def _v(table):
    hh = load_household()
    if table != "growth3":
        hh = copy.deepcopy(hh)
        hh.assumptions.ltc_price_table = table
    return hh


def _s1(table):
    c = build_scenarios(_v(table))["S1"]
    return c


def test_default_is_growth3_unchanged():
    c = _s1("growth3")
    assert c.care.price_table == "growth3"
    assert breakdown(c.hh, c.care, M.parse("2027-01"))["net"] == pytest.approx(114.22103, abs=1e-5)
    assert outcome(c)["retirement_assets_2041_12"] == pytest.approx(47232.11, abs=0.01)


def test_official2027_jan_hand_calc():
    """손계산: (66,870×22 + 59,190×15)원 = 235.899만 → ×15% = 35.38485, 비급여 76.75×1.03 = 79.0525,
    합 114.43735 (중간 반올림 없음) → 표시 114.44. 비급여를 79.05로 먼저 반올림하면 114.43485 → 114.43."""
    c = _s1("official2027")
    b = breakdown(c.hh, c.care, M.parse("2027-01"))
    assert b["service_cost"] == pytest.approx(235.899)
    assert b["copay"] == pytest.approx(35.38485)
    assert b["uncovered"] == pytest.approx(79.0525)
    assert b["net"] == pytest.approx(114.43735)
    assert round(b["net"], 2) == 114.44
    assert b["over_limit"] == 0  # 한도 268.23 이내


def test_official2027_2026_months_identical_and_2028_growth():
    a, c = _s1("growth3"), _s1("official2027")
    for ym in ("2026-11", "2026-12"):
        m = M.parse(ym)
        assert breakdown(c.hh, c.care, m)["net"] == pytest.approx(breakdown(a.hh, a.care, m)["net"])
    b28 = breakdown(c.hh, c.care, M.parse("2028-01"))
    assert b28["service_cost"] == pytest.approx(235.899 * 1.03)
    assert b28["uncovered"] == pytest.approx(76.75 * 1.03 ** 2)


def test_official2027_facility_daily():
    hh = _v("official2027")
    c = build_scenarios(hh)["S2"]
    b = breakdown(c.hh, c.care, M.parse("2027-01"))
    assert b["service_cost"] == pytest.approx(8.941 * c.care.facility_days(M.parse("2027-01")))


def test_official2027_s1_goals_same():
    a, c = outcome(_s1("growth3")), outcome(_s1("official2027"))
    assert a["goals_met"] and c["goals_met"]
    assert c["retirement_assets_2041_12"] == pytest.approx(47222.01, abs=0.01)


def test_unknown_table_rejected():
    from kcascade.model import DataError
    c = _s1("growth3")
    with pytest.raises(DataError):
        breakdown(c.hh, c.care.with_(price_table="x"), M.parse("2027-01"))
