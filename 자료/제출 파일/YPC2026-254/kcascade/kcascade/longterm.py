"""2041년 이후 장기 은퇴자금 계산 (설계서 Ⅲ-3). 배우자 90세·95세 계획기간 비교.

은퇴목표(2041-12 금융자산 목표)도 여기서 계산한다: 기준 시점 다음 달부터 배우자 만 90세 달까지의 부족액 현재가치.

기준 시점(due) 다음 달부터 배우자가 만 H세가 되는 달까지 월별로:
  부족액(m) = 생활비(기준 시점 exp_living_basis — 노후생활비·세금 월 환산, 용돈·일회성 제외 — 매년 1월 물가상승) + 순돌봄비(m) − 국민연금(m, 물가연동)
  필요자금 = Σ 부족액(m) / (1+r_m)^k   (k = 기준 시점 이후 경과 개월, r = post_2041_return)
  가용자금 = 기준 시점 현금 + 투자 + 연금계좌 × (1 − 연금 인출세율)   (주택·교육자금 제외, 부부 모두 생존 가정)
잔액 경로 B_k = B_{k−1}(1+r_m) − 부족액 으로 고갈월을 찾는다.
생활비 기준에는 부부 은퇴 후 노후생활비(retirement_living)가 이미 반영돼 있다.
"""
from __future__ import annotations

from typing import TYPE_CHECKING, Callable, Iterator

from . import months as M
from .model import Household

if TYPE_CHECKING:
    from .cashflow import SimResult


def available_assets(hh: Household, row: dict) -> float:
    """기준 시점 가용자금 (세후). row는 cashflow 월 행."""
    t = hh.assumptions.pension_withdrawal_tax_rate
    total = 0.0
    for a in hh.assets:
        if a.category == "use" or a.id == "edu_fund":
            continue
        bal = row["cash_end"] if a.id == "cash" else row.get(f"{a.id}_end", 0.0)
        if a.category == "retirement":
            bal *= 1 - t
        total += bal
    return total


def _gaps(hh: Household, base_m: int, living0: float, end_m: int,
          net_care: Callable[[int], float] | None) -> Iterator[tuple[int, int, float]]:
    """(k, m, 부족액) — k는 base_m 이후 경과 개월."""
    infl = hh.assumptions.inflation
    y0 = M.year_of(base_m)
    for k, m in enumerate(range(base_m + 1, end_m + 1), start=1):
        living = living0 * (1 + infl) ** (M.year_of(m) - y0)
        nps = sum(p.monthly_at_start * (1 + infl) ** (M.year_of(m) - M.year_of(p.start_month))
                  for p in hh.pensions if m >= p.start_month)
        care = net_care(m) if net_care else 0.0
        yield k, m, living + care - nps


def required_pv(hh: Household, base_m: int, living0: float, spouse_age: int,
                net_care: Callable[[int], float] | None = None) -> float:
    """base_m 시점에 필요한 장기 노후자금 (배우자 만 spouse_age세 달까지 부족액의 현재가치)."""
    r = M.monthly_rate(hh.assumptions.post_2041_return)
    end = hh.persons["spouse"].age_month(spouse_age)
    return sum(gap / (1 + r) ** k for k, _, gap in _gaps(hh, base_m, living0, end, net_care))


def long_term(hh: Household, sim: "SimResult", net_care: Callable[[int], float] | None = None,
              spouse_ages=(90, 95)) -> dict:
    asm = hh.assumptions
    last = sim.rows[-1]
    living0 = last["exp_living_basis"]
    r = M.monthly_rate(asm.post_2041_return)
    avail = available_assets(hh, last)
    spouse = hh.persons["spouse"]
    out = {"as_of": last["month"], "available_assets": avail,
           "assumptions": {"return": asm.post_2041_return, "inflation": asm.inflation,
                           "monthly_living_at_as_of": living0,
                           "retirement_living": asm.retirement_living, "both_alive": True},
           "horizons": []}
    for age in spouse_ages:
        end = spouse.age_month(age)
        pv = total_gap = 0.0
        bal = avail
        depleted = None
        for k, m, gap in _gaps(hh, last["m"], living0, end, net_care):
            total_gap += gap
            pv += gap / (1 + r) ** k
            bal = bal * (1 + r) - gap
            if depleted is None and bal < 0:
                depleted = m
        out["horizons"].append({
            "spouse_age": age, "end_month": M.fmt(end),
            "required_pv_at_as_of": pv, "surplus": avail - pv, "ok": avail >= pv,
            "nominal_gap_total": total_gap,
            "depletion_month": None if depleted is None else M.fmt(depleted),
            "spouse_age_at_depletion": None if depleted is None else (depleted - spouse.birth_month) // 12,
        })
    return out
