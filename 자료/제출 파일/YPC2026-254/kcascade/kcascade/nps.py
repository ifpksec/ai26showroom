"""국민연금 노령연금 — 공단 산식 (팀 확정표 2차 3).

월 기본연금액 = Σ_구간 α_i × (A + B) × (P_i / P) × (1 + 0.05 × n / 12) / 12
  A: 2026 A값 (policy nps_A_value_2026), B: 본인 생애 평균 재평가소득 = b_ratio × A (가정)
  P: 총 가입월수, P_i: α_i 구간의 가입월수, n: 20년(240개월) 초과 가입월수
  α: 1999~2007 1.8, 2008 1.5, 2009~2025 1.5 − 0.015 × (연도 − 2008), 2026~ 1.29
결과는 2026년 가치. 개시월까지 물가로 증액하고 개시 후 매년 1월 물가 증액 (cashflow).
"""
from __future__ import annotations

from . import months as M


def alpha(year: int) -> float:
    if year <= 2007:
        return 1.8
    if year == 2008:
        return 1.5
    if year <= 2025:
        return 1.5 - 0.015 * (year - 2008)
    return 1.29


def basic_monthly_2026(a_value: float, b_ratio: float, join_month: int, last_month: int,
                       excluded: frozenset[int] = frozenset(), income_ratio=None) -> dict:
    """join_month~last_month(양끝 포함) 가입, excluded 달은 납부예외(가입기간 제외). 반환: 월액(2026 가치)과 중간값.
    income_ratio(m): 그 달 기준소득월액 비율 (근로시간 단축 0.75 등). 생애 평균소득 B를 그 기간 비중만큼 낮춘다(단순 가정):
      B' = B × (1 − Σ(1 − 비율) / 가입월수)"""
    months = [m for m in range(join_month, last_month + 1) if m not in excluded]
    total = len(months)
    if total <= 0:
        raise ValueError("가입기간이 없음")
    alpha_months = sum(alpha(M.year_of(m)) for m in months)
    n = max(0, total - 240)
    cut = sum(1 - income_ratio(m) for m in months) if income_ratio else 0.0
    b_scale = 1 - cut / total
    a_plus_b = a_value * (1 + b_ratio * b_scale)
    monthly = alpha_months / total * a_plus_b * (1 + 0.05 * n / 12) / 12
    return {"monthly_2026": monthly, "months": total, "excluded_months": len(excluded & set(range(join_month, last_month + 1))),
            "over_20y_months": n, "alpha_weighted": alpha_months / total, "a_plus_b": a_plus_b, "b_scale": b_scale,
            "b_formula": (f"B' = {b_ratio:g}A × (1 − {cut:g} / {total}) = {b_ratio * b_scale:.4f}A" if cut else None)}
