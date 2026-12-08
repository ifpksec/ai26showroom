"""돌봄비 구조 → 고객 순부담 (엔진 B 입력)."""
import pytest

from kcascade import months as M
from kcascade.care import Contribution, breakdown, excluded_contributions, net_path, scenario_from_household
from kcascade.model import DataError

NOV = M.parse("2026-11")


def test_home_breakdown_hand_calc(example):
    """재가 2등급 2026-11 (팀 확정표 2차 4): 주야간보호 6.459 × 22일 = 142.098 + 방문요양 180분 5.702 × 15회 = 85.53
    → 급여 이용 227.628 (월한도 233.12 이내, 초과 0), 본인부담 15% = 34.1442,
    비급여 11 + 5 + 4.5 × 13.5 = 76.75 → 재가 총 본인 부담 110.8942 (≈110.9)"""
    sc = scenario_from_household(example, "home")
    b = breakdown(example, sc, NOV)
    assert b["service_cost"] == pytest.approx(227.628)
    assert b["covered"] == pytest.approx(227.628) and b["over_limit"] == 0
    assert b["copay"] == pytest.approx(34.1442)
    assert b["uncovered"] == pytest.approx(76.75)
    assert b["gross_burden"] == pytest.approx(110.8942)
    assert b["gross_burden"] == pytest.approx(110.9, abs=0.1)
    assert b["net"] == pytest.approx(110.8942)  # 분담 미확정 → 반영 0


def F(days: float) -> float:
    """시설 2등급 월 본인부담(2026 가격): 8.634 × 일수 × 20% + 비급여 50."""
    return 8.634 * days * 0.20 + 50


def test_facility_breakdown_hand_calc(example):
    """5차 4: 시설은 일 단위 수가 → 달력 실제 일수. 2026-11(30일): 8.634 × 30 = 259.02, × 20% = 51.804, + 50 = 101.804"""
    sc = scenario_from_household(example, "facility", include_house_rent=False)
    b = breakdown(example, sc, NOV)
    assert b["service_cost"] == pytest.approx(259.02)
    assert b["copay"] == pytest.approx(51.804)
    assert b["gross_burden"] == pytest.approx(F(30)) == pytest.approx(101.804)


def test_facility_calendar_days_28_30_31_and_year(example):
    """30·31·28일 달 검산, 그리고 2027년 12개월 합계 = 365일 기준 (8.634 × 365 × 20% + 50 × 12) × 1.03."""
    sc = scenario_from_household(example, "facility", include_house_rent=False)
    assert breakdown(example, sc, M.parse("2026-12"))["gross_burden"] == pytest.approx(F(31))
    assert breakdown(example, sc, M.parse("2027-02"))["gross_burden"] == pytest.approx(F(28) * 1.03)
    assert breakdown(example, sc, M.parse("2027-04"))["gross_burden"] == pytest.approx(F(30) * 1.03)
    year = sum(breakdown(example, sc, M.parse(f"2027-{mm:02d}"))["gross_burden"] for mm in range(1, 13))
    assert year == pytest.approx((8.634 * 365 * 0.20 + 50 * 12) * 1.03)
    leap = sum(breakdown(example, sc.with_(duration=None), M.parse(f"2028-{mm:02d}"))["gross_burden"] for mm in range(1, 13))
    assert leap == pytest.approx((8.634 * 366 * 0.20 + 50 * 12) * 1.03 ** 2)
    avg = sc.with_(days_basis="average")  # 비교용 월평균 30.4일
    assert breakdown(example, avg, NOV)["gross_burden"] == pytest.approx(F(30.4)) == pytest.approx(102.49472)


def test_growth_steps_each_january(example):
    sc = scenario_from_household(example, "facility", include_house_rent=False)
    assert breakdown(example, sc, M.parse("2027-01"))["gross_burden"] == pytest.approx(F(31) * 1.03)
    assert breakdown(example, sc, M.parse("2026-12"))["gross_burden"] == pytest.approx(F(31))


def test_copay_reduction(example):
    sc = scenario_from_household(example, "home", copay_reduction=0.4)
    assert breakdown(example, sc, NOV)["copay"] == pytest.approx(227.628 * 0.09)


def test_facility_eligibility_blocks_grade3(example):
    sc = scenario_from_household(example, "facility", grade=3)
    with pytest.raises(DataError):
        breakdown(example, sc, NOV)
    # 재가는 3등급도 가능
    assert breakdown(example, scenario_from_household(example, "home", grade=3), NOV)["covered"] == pytest.approx(152.82)


def test_unconfirmed_contribution_not_used(example):
    """금액이 적혀 있어도 needs_confirmation·conflicting·미승인 assumed는 0으로 계산."""
    for st, approved in (("needs_confirmation", False), ("conflicting", False), ("assumed", False)):
        sc = scenario_from_household(example, "facility", include_house_rent=False,
                                     contributions=[Contribution("sibling", "누나", 40, st, approved)])
        b = breakdown(example, sc, NOV)
        assert b["contributions_used"] == 0 and b["net"] == pytest.approx(b["gross_burden"]), st
        assert excluded_contributions(sc)[0]["status"] == st


def test_confirmed_and_approved_contributions_used(example):
    contribs = [Contribution("sibling", "누나", 40, "confirmed", approved=True),
                Contribution("mother", "어머니", 30, "assumed", approved=True)]
    sc = scenario_from_household(example, "facility", contributions=contribs, include_house_rent=False)
    b = breakdown(example, sc, NOV)
    assert b["contributions_used"] == 70
    assert b["net"] == pytest.approx(F(30) - 70)
    assert excluded_contributions(sc) == []


def test_confirmed_needs_input_approval(example):
    """4차 3-1: confirmed = '상담에서 명확히 진술됨'일 뿐 — 사람이 계산 입력을 승인(input_approved)해야 엔진이 반영한다."""
    sc = scenario_from_household(example, "facility", contributions=[Contribution("sibling", "누나", 40, "confirmed")])
    b = breakdown(example, sc, NOV)
    assert b["contributions_used"] == 0 and excluded_contributions(sc)[0]["status"] == "confirmed"
    assert not any(c["input_approved"] for c in example.care["contributions"])


def test_net_floored_at_zero(example):
    sc = scenario_from_household(example, "facility", contributions=[Contribution("s", "누나", 500, "confirmed", approved=True)])
    assert breakdown(example, sc, NOV)["net"] == 0


def test_contribution_stops(example):
    """S5 분담 중단: 2028-12까지 분담, 2029-01부터 고객 부담 증가."""
    sc = scenario_from_household(example, "facility", include_house_rent=False,
                                 contributions=[Contribution("s", "누나", 40, "confirmed", approved=True, end=M.parse("2028-12"))])
    f = net_path(example, sc)
    dec, jan = M.parse("2028-12"), M.parse("2029-01")
    assert f(dec) == pytest.approx(breakdown(example, sc, dec)["gross_burden"] - 40)
    assert f(jan) == pytest.approx(breakdown(example, sc, jan)["gross_burden"])


def test_duration_window(example):
    sc = scenario_from_household(example, "home", duration=24)
    f = net_path(example, sc)
    assert f(NOV + 23) > 0
    assert f(NOV + 24) == 0
    assert f(NOV - 1) == 0


def test_facility_house_rent_conditional(example):
    """4차 1-5: 시설 기본(S2)에는 임대수입 없음. 조건부(include_house_rent)일 때만 어머니 분담(출처 = 어머니 임대수입) 70을
    입소 3개월 뒤(2027-02)부터 반영. 2026 가격 검산(2026-11, 30일) 101.804 − 70 = 31.804."""
    from kcascade import months as M
    base = scenario_from_household(example, "facility")
    assert not any(c.id == "mother_house_rent" for c in base.contributions)
    sc = scenario_from_household(example, "facility", include_house_rent=True)
    rent = next(c for c in sc.contributions if c.id == "mother_house_rent")
    assert rent.source == "어머니 임대수입" and rent.monthly == 70 and rent.status == "assumed" and rent.approved
    assert M.fmt(rent.start) == "2027-02"
    assert breakdown(example, sc, NOV)["net"] == pytest.approx(F(30))  # 첫 3개월은 임대수입 없음
    jan, feb = M.parse("2027-01"), M.parse("2027-02")
    assert breakdown(example, sc, jan)["net"] == pytest.approx(F(31) * 1.03)
    assert breakdown(example, sc, feb)["net"] == pytest.approx(F(28) * 1.03 - 70)
    assert breakdown(example, sc.with_(growth=0.0), feb)["net"] == pytest.approx(F(28) - 70)
    assert not any(c.id == "mother_house_rent" for c in scenario_from_household(example, "home",
                                                                                include_house_rent=True).contributions)


def test_house_rent_gate_requires_all_three(example):
    """승인 게이트: 어머니 동의·임대 가능·돌봄비 사용 동의 중 하나라도 미승인이면 임대수입 반영 안 함."""
    import copy
    for gate in ("mother_consent", "rentable", "care_use_consent"):
        h = copy.deepcopy(example)
        h.care["facility_house_option"]["gates"][gate]["approved"] = False
        sc = scenario_from_household(h, "facility", include_house_rent=True)
        rent = next(c for c in sc.contributions if c.id == "mother_house_rent")
        assert not rent.usable, gate
        assert breakdown(h, sc, rent.start)["contributions_used"] == 0, gate


def test_allowance_absorbed_during_care(example):
    """어머니 용돈 30은 돌봄 전(S0)엔 지출, 돌봄 기간엔 돌봄 순부담으로 흡수 (팀 확정표 1차 A-9)."""
    from kcascade.cashflow import simulate
    sc = scenario_from_household(example, "home", duration=36)
    base, care = simulate(example).rows, simulate(example, net_path(example, sc)).rows
    assert care[0]["allowance_absorbed_by_care"] == pytest.approx(30)
    assert base[0]["exp_variable"] - care[0]["exp_variable"] == pytest.approx(30)
    after = care[36]  # 돌봄 종료 다음 달 (2029-11)
    assert after["allowance_absorbed_by_care"] == 0 and after["exp_variable"] == pytest.approx(base[36]["exp_variable"])
