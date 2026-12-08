import json

import pytest

from kcascade import months as M
from kcascade.model import POLICY_PATH, DataError, Person, load_policy, nps_start_month


def test_months_roundtrip():
    assert M.fmt(M.parse("2026-11")) == "2026-11"
    assert M.parse("2027-01") - M.parse("2026-12") == 1
    assert M.fmt(M.add_years(M.parse("1974-05"), 60)) == "2034-05"
    with pytest.raises(ValueError):
        M.ym(2026, 13)


def test_policy_has_source_and_status():
    for pv in load_policy().values():
        assert pv.source_url and pv.as_of
        assert pv.status in {"confirmed", "needs_confirmation", "conflicting", "assumed"}

    raw = json.loads(POLICY_PATH.read_text(encoding="utf-8"))
    for key, rec in raw.items():
        if not key.startswith("_") and rec["status"] == "confirmed":
            assert "사람" in rec["source_note"] and "승인" in rec["source_note"], key  # 사람 승인 기록 필수
    assert raw["nps_payment_start_offset_months"]["status"] == "confirmed"  # V05
    # 팀 확정표 3차 4: 원문은 확인됐지만 사람 승인 전이므로 needs_confirmation (승인되면 그때 confirmed)
    for key in ("tuition_annual_avg_4yr_private_2026", "nps_A_value_2026"):
        assert raw[key]["status"] == "needs_confirmation", key
        assert "원문 확인됨, 사람 승인 대기" in raw[key]["source_note"], key
    for key in ("family_care_leave", "unemployment_benefit_caregiving_quit"):  # 간병퇴직 대안 관련, 모형 미반영
        assert raw[key]["status"] == "needs_confirmation" and "TODO" in raw[key]["source_note"], key
    for key in ("ltc_day_night_care_daily_2026", "ltc_home_visit_180min_2026", "retirement_living_cost_couple_2024"):
        assert raw[key]["status"] == "needs_confirmation", key


def test_nps_start_month_by_birth_year():
    pol = load_policy()
    p1974 = Person("h", "가구주", M.parse("1974-05"), 60, "example")
    assert M.fmt(nps_start_month(p1974, pol)) == "2039-06"  # 65세 도달월 + 1
    p1968 = Person("x", "x", M.parse("1968-03"), 60, "example")
    assert M.fmt(nps_start_month(p1968, pol)) == "2032-04"  # 64세


def test_example_key_dates(example):
    assert M.fmt(example.persons["head"].last_work_month) == "2034-05"
    assert M.fmt(example.persons["spouse"].last_work_month) == "2036-09"
    assert {p.owner: M.fmt(p.start_month) for p in example.pensions} == {"head": "2039-06", "spouse": "2041-10"}
    assert M.fmt(example.start) == "2026-11" and M.fmt(example.end) == "2041-12"


def test_customer_numbers_are_example(example):
    """고객 숫자는 example / assumed(팀 확정표 가정) / official_stat(공식 통계 대입)만. 고객 숫자를 confirmed로 두지 않는다."""
    seen = set()
    for path, st in example.statuses:
        if path.startswith(("persons", "incomes", "expenses", "assets", "debts", "savings_plans")):
            assert st in {"example", "assumed", "official_stat"}, path
            seen.add(st)
    assert "confirmed" not in seen and "example" in seen


def test_unconfirmed_care_inputs_tracked(example):
    unconf = dict(example.unconfirmed())
    assert unconf["care.contributions.sibling"] == "needs_confirmation"
    assert unconf["care.contributions.mother"] == "needs_confirmation"
    assert all(c["monthly"] is None for c in example.care["contributions"])


def test_invalid_status_rejected(write_customer, example_raw):
    example_raw["expenses"][0]["status"] = "probably"
    with pytest.raises(DataError):
        write_customer(example_raw)


def test_unknown_savings_target_rejected(write_customer, example_raw):
    example_raw["savings_plans"][0]["to"] = "nowhere"
    with pytest.raises(DataError):
        write_customer(example_raw)
