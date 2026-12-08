"""M3: 시나리오 S0~S7, 재설계 대안 5종, 공통 출력 형식."""
import pytest

from kcascade import months as M
from kcascade.alternatives import (a1_spending, a4_retirement, a5_family, run_alternatives, s7_redesign,
                                   with_discretionary_cut)
from kcascade.care import CareScenario, breakdown, net_path, scenario_from_household
from kcascade.scenarios import CARE_SUITABILITY_NOTE, Case, build_scenarios, outcome, scenario_contributions
from kcascade.stress import evaluate
from tests.conftest import toy_customer

NOV = M.parse("2026-11")


@pytest.fixture(scope="module")
def cases(example):
    return build_scenarios(example)


@pytest.fixture(scope="module")
def scen(cases):
    return {sid: outcome(c) for sid, c in cases.items()}


# ---------- 손계산 검산 ----------

@pytest.fixture
def toy_alt(write_customer):
    """세후 300, 고정필수 100, 변동 비필수 50, 현금 1,000, 부채·적립·투자 0, 수익률·물가 0, 4개월.
    최소유동성 600, 월 잉여 150. 시설 2등급 순부담 280 = 8.634×30×20% (51.804) + 비급여 228.196."""
    d = toy_customer()
    d["debts"], d["savings_plans"] = [], []
    d["assets"][2]["balance"] = 0
    d["goals"][0]["first_academic_year"] = 2030
    d["scenario_settings"] = {"status": "assumed", "a1_max_cut_monthly": 50, "a5_max_contribution_monthly": 300}
    hh = write_customer(d)
    sc = CareScenario("facility", 2, NOV, None, 0.0, 0.0, 0.0, 228.196, 0.0, 30.0, 2026)
    return hh, Case("T", "toy", "hand calc", hh, sc)


def test_toy_care_cost_is_280(toy_alt):
    hh, base = toy_alt
    assert breakdown(hh, base.care, NOV)["net"] == pytest.approx(280.0)
    assert not evaluate(hh, net_path(hh, base.care))["goals_met"]  # 1000 + 2×(150−280) = 740, 4개월째 480 < 600


def test_a1_min_cut_hand_calc(toy_alt):
    """감축 X: 1000 + 4(150 + X − 280) ≥ 600 → X ≥ 30. X=29면 4개월째 596 < 600."""
    hh, base = toy_alt
    a1 = a1_spending(hh, base)
    assert a1.parameters["monthly_cut"] == 30
    assert evaluate(with_discretionary_cut(hh, 30, NOV), net_path(hh, base.care))["goals_met"]
    assert not evaluate(with_discretionary_cut(hh, 29, NOV), net_path(hh, base.care))["goals_met"]


def test_a5_additional_contribution_hand_calc(toy_alt):
    """추가 분담 x: 1000 + 4(150 − 280 + x) ≥ 600 → x ≥ 30. 승인 가정 분담은 장난감 가구에 없음."""
    hh, base = toy_alt
    a5 = a5_family(hh, base)
    assert a5.parameters["additional_needed"]["value"] == 30
    assert "월 30만원 추가 분담" in a5.additional_conditions[-1]


# ---------- 시나리오 ----------

def test_s0_to_s8_same_customer(cases, example):
    """S0~S6은 같은 가구. S8(간병퇴직)만 배우자 근로 마지막 달을 바꾼 복제 가구 (원본은 그대로)."""
    assert list(cases) == ["S0", "S1", "S2", "S2-R", "S3", "S4", "S4-R", "S5", "S6", "S8"]
    assert all(c.hh is example for sid, c in cases.items() if sid != "S8")
    assert cases["S8"].hh is not example and cases["S8"].hh.caregiver_quit[0] == "spouse"
    assert example.caregiver_quit is None
    assert cases["S0"].care is None


def test_unconfirmed_vs_assumed_contributions(scen):
    for sid in ("S1", "S2", "S2-R"):
        assert {c["id"] for c in scen[sid]["excluded_contributions"]} == {"sibling", "mother"}
    assert scen["S1"]["contributions_used"] == [] and scen["S1"]["assumption_based"] is False
    # 4차 1-5: S2 시설 기본은 분담·임대수입 없음 → 102.5. 임대는 조건부 S2-R·S4-R에서만 (어머니 분담, 출처 = 임대수입)
    assert scen["S2"]["contributions_used"] == [] and scen["S2"]["net_burden_first_month"] == pytest.approx(101.804)
    assert [(c["id"], c["monthly"]) for c in scen["S2-R"]["contributions_used"]] == [("mother_house_rent", 70.0)]
    assert scen["S2-R"]["rent_check"]["net_after_rent_2026_price"] == pytest.approx(101.804 - 70)
    for sid in ("S3", "S4", "S5", "S6"):
        assert {(c["id"], c["monthly"], c["status"]) for c in scen[sid]["contributions_used"]} == {
            ("sibling", 40, "assumed"), ("mother", 30, "assumed")}
    assert {c["id"] for c in scen["S4-R"]["contributions_used"]} == {"sibling", "mother", "mother_house_rent"}
    for sid in ("S2-R", "S3", "S4", "S4-R", "S5", "S6"):
        assert scen[sid]["assumption_based"] is True
    for sid in ("S3", "S4", "S5", "S6"):
        assert any("승인한 시나리오 가정" in n for n in scen[sid]["assumption_notes"])
    assert any("승인 게이트" in n for n in scen["S2-R"]["assumption_notes"])


def test_care_formula_shows_intermediate_values(scen):
    """V11: 산식에 괄호와 중간값 — 재가 비급여 (11 + 5 + (주말 간병인 4.5일 × 13.5 = 60.75) = 76.75), 시설 8.634 × 달력 일수."""
    assert "(11 + 5 + (주말 간병인 4.5일 × 13.5 = 60.75) = 76.75)" in scen["S1"]["care_formula_first_month"]
    assert scen["S1"]["care_formula_first_month"].endswith("= 110.89")
    assert "(8.634 × 30일(달력 실제 일수) = 259.02) × 본인부담 20% = 51.8 + 비급여 50 = 101.8" in scen["S2"]["care_formula_first_month"]


def test_scenario_assumptions_approved_but_base_still_unconfirmed(example):
    assert all(c.status == "assumed" and c.approved for c in scenario_contributions(example))
    assert all(c["status"] == "needs_confirmation" for c in example.care["contributions"])


def test_threshold_same_regardless_of_sharing(scen):
    """설계서 Ⅱ-3: 분담이 바뀌어도 임계점은 같고 순부담·판정만 바뀐다."""
    assert scen["S1"]["threshold_same_condition"] == scen["S3"]["threshold_same_condition"] == \
        scen["S5"]["threshold_same_condition"]
    assert scen["S3"]["net_burden_first_month"] == pytest.approx(scen["S1"]["net_burden_first_month"] - 70)
    # 재가 순부담 110.9 < 임계점 306 (4차 1-1 보험료 중복 제거 후) → S1 충족
    assert scen["S1"]["net_burden_first_month"] == pytest.approx(110.8942)
    assert scen["S1"]["threshold_same_condition"] == 306
    assert scen["S1"]["goals_met"] is True and scen["S3"]["goals_met"] is True


def test_s5_sibling_stop(cases, example):
    """누나 분담이 2028-02(첫 등록금 납부월)부터 끊김 (팀 확정표 1차 A-12): 2028-01까지 70, 2028-02부터 30."""
    sc = cases["S5"].care
    first_without = M.parse(example.scenario_settings["s5_sibling_stop_month"])
    assert M.fmt(first_without) == "2028-02"
    f = net_path(example, sc)
    before = breakdown(example, sc, first_without - 1)
    after = breakdown(example, sc, first_without)
    assert before["contributions_used"] == 70 and after["contributions_used"] == 30
    assert f(first_without) == pytest.approx(after["gross_burden"] - 30)


def test_s6_longer_and_costlier(cases, scen):
    assert cases["S6"].care.duration == 120 and cases["S6"].care.growth == 0.05
    assert scen["S6"]["threshold_same_condition"] < scen["S3"]["threshold_same_condition"]


def test_care_suitability_note_everywhere(scen, example, cases):
    """시설이 더 싸게 나와도 돌봄 적합성은 사람 판단 문구를 함께 출력."""
    assert scen["S2"]["net_burden_first_month"] < scen["S1"]["net_burden_first_month"]
    for sid in ("S1", "S2", "S3", "S4", "S5", "S6", "S8"):
        assert scen[sid]["care_suitability_note"] == CARE_SUITABILITY_NOTE
    assert "사람 판단" in CARE_SUITABILITY_NOTE
    assert scen["S0"]["care_suitability_note"] is None
    for r in run_alternatives(cases["S2"]):
        assert r["care_suitability_note"] == CARE_SUITABILITY_NOTE


# ---------- 대안 ----------

@pytest.fixture(scope="module")
def alts_s1(example, cases):
    return run_alternatives(cases["S1"])


def test_alternatives_same_format(alts_s1, scen):
    keys = set(scen["S1"])
    assert [r["id"] for r in alts_s1] == ["S1-A1", "S1-A2", "S1-A3", "S1-A4", "S1-A5"]
    for r in alts_s1:
        assert set(r) == keys
        for k in ("education_ok", "retirement_ok", "liquidity_ok", "constraint_violations",
                  "additional_conditions", "goals_adjusted_or_given_up", "final_choice"):
            assert k in r
        assert r["constraint_violations"] == []


def test_a1_zero_when_base_already_meets(alts_s1):
    """S1이 이미 충족이면 지출 감축은 0 (탐색 없이 직접 판정)."""
    assert alts_s1[0]["parameters"]["monthly_cut"] == 0
    assert alts_s1[0]["parameters"]["search"]["method"] == "direct"


def test_a1_boundary_example(example):
    """임계점을 넘는 충격(재가 비급여 +230 → 순부담 340.9 > 306)에서 최소 감축액 경계: cut 충족, cut−1 미충족."""
    sc = scenario_from_household(example, "home", duration=36, home_uncovered=306.75)
    case = Case("T", "heavy", "", example, sc)
    assert outcome(case)["goals_met"] is False
    cut = a1_spending(example, case).parameters["monthly_cut"]
    f = net_path(example, sc)
    assert cut > 0
    assert evaluate(with_discretionary_cut(example, cut, NOV), f)["goals_met"]
    assert not evaluate(with_discretionary_cut(example, cut - 1, NOV), f)["goals_met"]


def test_a3_conditional(alts_s1):
    a3 = alts_s1[2]
    assert a3["conditional_not_default_recommendation"] is True and a3["assumption_based"] is True
    assert any("확정 자금이 아님" in n for n in a3["assumption_notes"])


def test_a4_first_option_that_works(example, cases):
    c = a4_retirement(example, cases["S1"])
    tried = c.parameters["tried"]
    assert tried[-1]["goals_met"] is True
    assert all(t["goals_met"] is False for t in tried[:-1])
    assert (c.parameters["head_retire_age"], c.parameters["spouse_retire_age"]) == \
        (tried[-1]["head_retire_age"], tried[-1]["spouse_retire_age"])


def test_a5_threshold_unchanged(alts_s1, scen):
    a5 = alts_s1[4]
    assert a5["threshold_same_condition"] == scen["S1"]["threshold_same_condition"]
    assert a5["assumption_based"] is True
    assert any("강제 아님" in c for c in a5["additional_conditions"])


def test_s7_redesign(example, cases):
    s7 = outcome(s7_redesign(example, cases["S1"]))
    assert s7["id"] == "S7" and s7["base"] == "S1"
    assert s7["goals_met"] is True
    assert "자동 결정하지 않음" in s7["final_choice"]


def test_net_care_vs_additional_outflow(scen):
    """4차 1-4: 모든 시나리오에 순돌봄비와 기존 가계 대비 추가 현금유출(순돌봄비 − 흡수된 어머니 용돈 30)을 같이 출력.
    S1: 110.8942 − 30 = 80.8942. S0는 돌봄 없음 → 0. 임계점은 순돌봄비 기준 그대로."""
    for sid, o in scen.items():
        assert "net_burden_first_month" in o and "additional_outflow_first_month" in o, sid
        assert o["additional_outflow_first_month"] == pytest.approx(
            o["net_burden_first_month"] - o["allowance_absorbed_first_month"]), sid
    assert scen["S1"]["allowance_absorbed_first_month"] == pytest.approx(30)
    assert scen["S1"]["additional_outflow_first_month"] == pytest.approx(80.8942)
    assert scen["S0"]["additional_outflow_first_month"] == 0


def test_s5_before_after_amounts(scen):
    """4차 1-6: 누나 분담 중단 직전(2028-01)·직후(2028-02) 순부담. 2026 가격: 110.8942 − 70 = 40.8942 → 110.8942 − 30 = 80.8942.
    명목: 2028 가격(× 1.03²) 117.6477 − 70 = 47.6477 → 87.6477."""
    st = scen["S5"]["contribution_stops"]
    assert len(st) == 1 and st[0]["id"] == "sibling"
    x = st[0]
    assert (x["last_month"], x["first_month_without"]) == ("2028-01", "2028-02")
    assert x["net_before_2026_price"] == pytest.approx(40.8942) and x["net_after_2026_price"] == pytest.approx(80.8942)
    assert x["net_before"] == pytest.approx(110.8942 * 1.03 ** 2 - 70) and x["net_after"] == pytest.approx(110.8942 * 1.03 ** 2 - 30)
    assert scen["S3"]["contribution_stops"] == []
