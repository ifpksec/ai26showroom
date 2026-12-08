"""손계산 검산 케이스 (완료 조건). 장난감 가구, 수익률·물가 0.

입력: 세후 300 / 고정필수 100 / 변동비필수 50 / 투자 적립 20 / 현금 1,000 / 투자 500
      주담대 1,200만원 연 12% 12개월 원리금균등 / 2027-02 등록금 600 (교육자금 0)

[주담대] 월이율 1%. P = 1200 × 0.01 / (1 − 1.01^−12) = 12 / 0.1125508 = 106.6185
          1회차 이자 12.0000, 원금 94.6185, 잔액 1,105.3815
[최소유동성] 6 × (필수 100 + 부채상환 106.6185) = 1,239.711
[2026-11] 현금 1000 + 300 − 100 − 50 − 106.6185 − 20 = 1,023.3815 → 1,239.711 미만
          투자 500 + 20 = 520 에서 216.3295 보충 → 투자 303.6705, 현금 1,239.711
[2026-12] 월잉여 300 − 256.6185 − 20 = 23.3815 → 현금 1,263.0925 (보충 없음), 투자 323.6705
[2027-01] 현금 1,286.4740, 투자 343.6705
[2027-02] 1,286.4740 + 23.3815 − 등록금 600 = 709.8555 → 필요 529.8555
          투자 343.6705 + 20 = 363.6705 전액 보충 → 현금 1,073.5260 < 1,239.711 → 유동성 위반
          (처음 손계산에서 12·1월 적립 20씩을 빠뜨려 323.6705로 적었음 — logs/dev_errors.md E01)
          교육자금 부족액 600 (전액 현금에서 납부)
"""
import pytest

from kcascade import months as M
from kcascade.cashflow import simulate
from kcascade.loan import annuity_payment

P = 106.6185  # 손계산 상환액 (소수 넷째 자리)


def test_loan_payment_hand_calc():
    assert annuity_payment(1200, 0.12, 12) == pytest.approx(P, abs=1e-4)


def test_toy_month_by_month(toy):
    res = simulate(toy)
    r = {row["month"]: row for row in res.rows}
    assert r["2026-11"]["min_liquidity"] == pytest.approx(1239.711, abs=1e-3)
    assert r["2026-11"]["debt_interest"] == pytest.approx(12.0, abs=1e-9)
    assert r["2026-11"]["debt_balance"] == pytest.approx(1105.3815, abs=1e-3)
    assert r["2026-11"]["refill_investments"] == pytest.approx(216.3295, abs=1e-3)
    assert r["2026-11"]["investments_end"] == pytest.approx(303.6705, abs=1e-3)
    assert r["2026-11"]["cash_end"] == pytest.approx(r["2026-11"]["min_liquidity"], abs=1e-9)
    assert r["2026-12"]["cash_end"] == pytest.approx(1263.0925, abs=1e-3)
    assert r["2026-12"]["refill_investments"] == 0
    assert r["2027-01"]["cash_end"] == pytest.approx(1286.4740, abs=1e-3)
    feb = r["2027-02"]
    assert feb["tuition_due"] == 600
    assert feb["tuition_from_cash"] == 600
    assert feb["refill_investments"] == pytest.approx(363.6705, abs=1e-3)
    assert feb["cash_end"] == pytest.approx(1073.5260, abs=1e-3)
    assert feb["liquidity_ok"] is False
    assert res.summary["first_violation_month"] == "2027-02"
    assert res.summary["edu_fund_shortfall_total"] == 600
    assert res.summary["education_ok"] is False


def test_toy_house_never_used(toy):
    """2027-02에 금융자산이 바닥나도 주택(5억)은 보충 재원이 아니다."""
    res = simulate(toy)
    feb = res.row(M.parse("2027-02"))
    assert feb["investments_end"] == pytest.approx(0, abs=1e-9)
    assert "house_end" not in feb
    assert feb["liquidity_ok"] is False
