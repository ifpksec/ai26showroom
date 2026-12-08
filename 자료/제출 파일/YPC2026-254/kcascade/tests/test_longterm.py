"""2041 이후 장기 은퇴자금 보조계산."""
import pytest

from kcascade import months as M
from kcascade.care import scenario_from_household, net_path
from kcascade.cashflow import simulate
from kcascade.longterm import long_term


def test_long_term_hand_calc(toy):
    """장난감 가구(수익률·물가 0, 국민연금 없음): 2027-02 종료 현금 1,073.526, 투자 0.
    배우자(1976-09생) 90세 = 2066-09. 2027-03~2066-09 = 475개월, 월 부족액 = 생활비 150
    필요자금 = 150 × 475 = 71,250, 고갈: 1,073.526 − 150k < 0 → k = 8 → 2027-10"""
    sim = simulate(toy)
    lt = long_term(toy, sim, spouse_ages=(90,))
    h = lt["horizons"][0]
    assert lt["available_assets"] == pytest.approx(1073.526, abs=1e-3)
    assert h["end_month"] == "2066-09"
    assert h["required_pv_at_as_of"] == pytest.approx(150 * 475)
    assert h["depletion_month"] == "2027-10"
    assert h["ok"] is False


def test_95_adds_the_extra_60_months(example):
    """95세 = 90세 + 2066-10~2071-09 (60개월) 부족액 PV. 예시 고객은 그 기간 국민연금이 생활비보다 커서
    부족액이 음수 → 95세 필요액이 90세보다 작다 (계획기간이 길수록 무조건 커지는 게 아님)."""
    from kcascade.longterm import _gaps
    sim = simulate(example)
    lt = long_term(example, sim)
    h90, h95 = lt["horizons"]
    assert (h90["spouse_age"], h95["spouse_age"]) == (90, 95)
    base_m, living0 = sim.rows[-1]["m"], sim.rows[-1]["exp_living_basis"]
    r = M.monthly_rate(example.assumptions.post_2041_return)
    extra = [(k, g) for k, m, g in _gaps(example, base_m, living0, M.parse("2071-09"), None) if m > M.parse("2066-09")]
    assert len(extra) == 60 and all(g < 0 for _, g in extra)
    assert h95["required_pv_at_as_of"] - h90["required_pv_at_as_of"] == pytest.approx(sum(g / (1 + r) ** k for k, g in extra))


def test_pension_accounts_after_tax(example):
    sim = simulate(example)
    last = sim.rows[-1]
    t = example.assumptions.pension_withdrawal_tax_rate
    expected = (last["cash_end"] + last["investments_end"]
                + (last["pension_head_end"] + last["pension_spouse_end"]) * (1 - t))
    assert long_term(example, sim)["available_assets"] == pytest.approx(expected)


def test_care_continuing_after_2041_raises_need(example):
    sc = scenario_from_household(example, "facility")  # 기간 제한 없음
    f = net_path(example, sc)
    sim = simulate(example, f)
    with_care = long_term(example, sim, f)["horizons"][0]["required_pv_at_as_of"]
    without = long_term(example, sim)["horizons"][0]["required_pv_at_as_of"]
    assert with_care > without


def test_retirement_living_replaces_consumption(example):
    """손계산: 부부 모두 은퇴(배우자 2036-09 근로 종료) 다음 달부터 소비지출+보험료 → 부부 적정 노후생활비 298.1 (2024 가격,
    팀 확정표 2차 6). 2036-10: 298.1 × 1.02^12 = 378.063, 어머니 용돈 30 × 1.02^10 = 36.570 별도
    → 월 생활비 414.633 (주담대·사교육·대학생활비는 이미 종료). 노후생활비는 필수지출."""
    sim = simulate(example)
    octo = sim.row(M.parse("2036-10"))
    assert sim.row(M.parse("2036-09"))["retirement_living"] == 0
    assert octo["retirement_living"] == pytest.approx(298.1 * 1.02 ** 12)
    assert octo["retirement_living"] == pytest.approx(378.063, abs=1e-3)
    assert octo["exp_living"] == pytest.approx(298.1 * 1.02 ** 12 + 30 * 1.02 ** 10)
    assert octo["exp_essential_living"] == pytest.approx(octo["retirement_living"])


def test_retirement_target_is_long_term_pv_90(example):
    """E03: 2041-12 은퇴목표 = 배우자 90세까지 장기 필요액 PV (고정 2.5억 아님), 자산은 세후 가용자금."""
    sim = simulate(example)
    lt = long_term(example, sim)
    s = sim.summary
    assert example.retirement.target_financial_assets is None
    assert s["retirement_need_pv_raw"] == pytest.approx(lt["horizons"][0]["required_pv_at_as_of"])
    assert s["retirement_target"] == pytest.approx(max(0.0, s["retirement_need_pv_raw"]))  # 음수 PV는 목표 0
    assert s["retirement_financial_assets"] == pytest.approx(lt["available_assets"])
    assert "90세" in s["retirement_target_basis"]


def test_baseline_nps_covers_retirement_living(example):
    """팀 확정표 반영 후 S0: 2041-12 국민연금(산식, 부부 합 ≈ 450)이 노후생활비 기준(≈ 429)보다 커서
    장기 부족액 PV가 음수 → 은퇴목표 0, 90·95세 모두 충족·고갈 없음 (보고 대상: 결론 변화)."""
    sim = simulate(example)
    h90, h95 = long_term(example, sim)["horizons"]
    assert h90["ok"] and h95["ok"] and h90["depletion_month"] is None and h95["depletion_month"] is None
    assert sim.summary["retirement_need_pv_raw"] < 0 and sim.summary["retirement_target"] == 0


def test_fixed_target_override(toy):
    """target_financial_assets 를 넣으면 그 값이 목표 (장난감 가구는 0)."""
    s = simulate(toy).summary
    assert s["retirement_target"] == 0 and s["retirement_target_basis"] == "고정 입력값"
