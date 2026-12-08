"""돌봄비 구조 → 고객 가구 순부담 (설계서 Ⅱ-2·3).

고객 순부담 = 급여 적용 후 돌봄 부담금 − 어머니 부담 − 누나 부담   (0 미만이면 0)

재가: 급여대상 이용액 중 월 한도액까지는 본인부담률, 한도 초과분은 전액 본인부담, 비급여 별도
시설: 1일 급여비용 × 월 일수 × 본인부담률 + 비급여(식재료비 등)
본인부담률은 감경 비율만큼 낮춘다 (본인부담률 × (1 − 감경)).
수가·한도·비급여는 매년 1월 돌봄비 상승률만큼 오른다 (기준연도 대비). 분담액은 명목 고정.

분담액 반영 규칙 (4차 3-1): status가 confirmed(상담에서 명확히 진술됨) 또는 assumed(시나리오 가정)이고, 사람이 계산 입력을
승인(input_approved, 코드 필드명 approved)했을 때만. confirmed라도 입력 승인이 없으면 0으로 계산한다.
needs_confirmation·conflicting 분담액은 0으로 계산하고 excluded에 남긴다 (AI·코드가 임의 확정 금지).
"""
from __future__ import annotations

import calendar
from dataclasses import dataclass, field, replace
from typing import Callable

from . import months as M
from .model import DataError, Household

HOME, FACILITY = "home", "facility"


@dataclass(frozen=True)
class Contribution:
    id: str
    who: str
    monthly: float | None
    status: str
    approved: bool = False
    start: int | None = None
    end: int | None = None
    source: str | None = None  # 분담 재원 (예: "어머니 임대수입") — 고객 소득이 아님

    @property
    def usable(self) -> bool:
        if self.monthly is None:
            return False
        return self.status in ("confirmed", "assumed") and self.approved  # approved = input_approved (사람만)

    def active(self, m: int) -> bool:
        return (self.start is None or m >= self.start) and (self.end is None or m <= self.end)


@dataclass(frozen=True)
class CareScenario:
    mode: str
    grade: int
    start: int
    duration: int | None  # None = 기간 제한 없음
    copay_reduction: float
    home_planned_usage: float  # 기준연도 가격
    home_uncovered: float
    facility_uncovered: float
    growth: float
    days_per_month: float  # 월평균 일수 (days_basis="average"일 때만 사용)
    price_base_year: int
    contributions: tuple[Contribution, ...] = field(default_factory=tuple)
    weekend_caregiver_days: float | None = None  # 재가 비급여 중 주말 간병인 월 일수 (산식 표시용)
    days_basis: str = "average"  # 시설 일수: calendar = 그 달 실제 일수(28~31), average = days_per_month (5차 4)

    def facility_days(self, m: int) -> float:
        if self.days_basis == "calendar":
            y, mo = divmod(m, 12)
            return float(calendar.monthrange(y, mo + 1)[1])
        return self.days_per_month
    # 기간별 주말 간병인 일수 (대안 A7: 휴직 기간 0일): (시작월, 끝월, 일수)
    weekend_days_windows: tuple[tuple[int, int, float], ...] = field(default_factory=tuple)
    price_table: str = "growth3"  # growth3 | official2027 (Assumptions.ltc_price_table)
    home_planned_usage_2027: float | None = None  # 2027 공식 수가 기준 재가 급여 이용액 (official2027에서만)

    def weekend_days_at(self, m: int) -> float | None:
        for a, b, d in self.weekend_days_windows:
            if a <= m <= b:
                return d
        return self.weekend_caregiver_days

    def in_care(self, m: int) -> bool:
        return m >= self.start and (self.duration is None or m < self.start + self.duration)

    def with_(self, **kw) -> "CareScenario":
        return replace(self, **kw)


def home_planned_usage(hh: Household, grade: int) -> float:
    """재가 급여 이용계획(기준연도 가격) = Σ 수가 × 월 이용 횟수 (home_service_plan), 없으면 고정 입력값."""
    c = hh.care
    if "home_service_plan" not in c:
        return float(c["home_planned_covered_usage_monthly"]["value"])
    total = 0.0
    for it in c["home_service_plan"]["items"]:
        v = hh.policy[it["policy_key"]].value
        total += (v[str(grade)] if it.get("per_grade") else v) * it["count_per_month"]
    return total


PRICE_TABLES = ("growth3", "official2027")


def home_planned_usage_2027(hh: Household, grade: int) -> float | None:
    """2027 공식 수가로 같은 이용계획(횟수)을 계산. 수가 키 *_2026 → *_2027. 값이 없으면 None(사용 불가)."""
    c = hh.care
    if "home_service_plan" not in c:
        return None
    total = 0.0
    for it in c["home_service_plan"]["items"]:
        key = it["policy_key"].replace("_2026", "_2027")
        pv = hh.policy.get(key)
        if pv is None or pv.value is None:
            return None
        v = pv.value
        if it.get("per_grade"):
            if str(grade) not in v:
                return None
            v = v[str(grade)]
        total += v * it["count_per_month"]
    return total


def home_uncovered(hh: Household, weekend_caregiver_days: float | None = None) -> float:
    """재가 비급여(기준연도 가격) = 고정 항목(식비·소모품) + 주말 간병인 월 일수 × 일당.
    weekend_caregiver_days를 주면 그 일수로 계산 (간병퇴직 S8 = 0일, 주말 전부 구매 = 8.5일). 항목이 없으면 고정 입력값."""
    u = hh.care["home_uncovered_monthly"]
    if "fixed_items" not in u:
        return float(u["value"])
    wk = u["weekend_caregiver"]
    days = wk["days_per_month"] if weekend_caregiver_days is None else weekend_caregiver_days
    return sum(u["fixed_items"].values()) + days * wk["daily_cost"]


def house_rent_contribution(hh: Household, care_start: int) -> Contribution | None:
    """시설 대안의 어머니 집 순임대수입 → 어머니 분담(출처 = 어머니 임대수입). 고객 소득이 아니다 (4차 1-5).
    승인 게이트(어머니 동의·임대 가능·돌봄비 사용 동의)가 모두 승인이어야 반영, 입소 후 start_delay_months 뒤부터."""
    opt = hh.care.get("facility_house_option")
    if not opt or opt.get("value") != "rent":
        return None
    gates = opt.get("gates", {})
    approved = bool(gates) and all(g.get("approved") for g in gates.values())
    return Contribution("mother_house_rent", "어머니(집 임대수입)", float(opt["rent_monthly"]), opt["status"], approved,
                        start=care_start + int(opt.get("start_delay_months", 0)), source=opt.get("source"))


def scenario_from_household(hh: Household, mode: str, duration: int | None = None,
                            contributions: list[Contribution] | None = None, include_house_rent: bool = False,
                            weekend_caregiver_days: float | None = None, **overrides) -> CareScenario:
    """고객 데이터의 돌봄 항목으로 시나리오 구성. include_house_rent=True(조건부 S2-R·S4-R)면 시설 모드에
    어머니 집 임대수입을 어머니 분담으로 더한다 (기본은 넣지 않음).
    weekend_caregiver_days: 재가 주말 간병인 월 일수 (None이면 고객 데이터 값)."""
    if mode not in (HOME, FACILITY):
        raise DataError(f"unknown care mode {mode}")
    c = hh.care
    if contributions is None:
        contributions = [
            Contribution(r["id"], r["who"], r["monthly"], r["status"], bool(r.get("input_approved", r.get("approved", False))),
                         None if r.get("start") is None else M.parse(r["start"]),
                         None if r.get("end") is None else M.parse(r["end"]))
            for r in c.get("contributions", [])
        ]
    sc = CareScenario(
        mode=mode,
        grade=int(c["ltc_grade"]["value"]),
        start=M.parse(c["care_start_month"]["value"]),
        duration=duration,
        copay_reduction=float(c["copay_reduction"]["value"]),
        home_planned_usage=home_planned_usage(hh, int(c["ltc_grade"]["value"])),
        home_uncovered=home_uncovered(hh, weekend_caregiver_days),
        facility_uncovered=float(c["facility_uncovered_monthly"]["value"]),
        growth=hh.assumptions.care_cost_growth,
        days_per_month=hh.assumptions.facility_days_per_month,
        days_basis=hh.assumptions.facility_days_basis,
        price_base_year=hh.price_base_year,
        contributions=tuple(contributions),
        price_table=getattr(hh.assumptions, "ltc_price_table", "growth3"),
        home_planned_usage_2027=(home_planned_usage_2027(hh, int(c["ltc_grade"]["value"]))
                                 if getattr(hh.assumptions, "ltc_price_table", "growth3") == "official2027" else None),
        weekend_caregiver_days=(c["home_uncovered_monthly"]["weekend_caregiver"]["days_per_month"]
                                if weekend_caregiver_days is None and "weekend_caregiver" in c["home_uncovered_monthly"]
                                else weekend_caregiver_days),
    )
    rent = house_rent_contribution(hh, sc.start) if mode == FACILITY and include_house_rent else None
    if rent and all(x.id != rent.id for x in sc.contributions):
        sc = sc.with_(contributions=sc.contributions + (rent,))
    return sc.with_(**overrides) if overrides else sc


def facility_eligible(hh: Household, grade: int) -> bool:
    return grade in hh.policy["ltc_facility_eligible_grades"].value


def breakdown(hh: Household, sc: CareScenario, m: int) -> dict:
    """m월 돌봄비 구성. 돌봄 기간 밖이면 전부 0."""
    pol = hh.policy
    out = {"month": M.fmt(m), "mode": sc.mode, "in_care": sc.in_care(m), "service_cost": 0.0, "covered": 0.0,
           "over_limit": 0.0, "copay": 0.0, "uncovered": 0.0, "gross_burden": 0.0, "mother": 0.0,
           "sibling": 0.0, "contributions_used": 0.0, "net": 0.0}
    if not out["in_care"]:
        return out
    g = str(sc.grade)
    price = (1 + sc.growth) ** (M.year_of(m) - sc.price_base_year)
    rate = pol["ltc_copay_rate"].value[sc.mode] * (1 - sc.copay_reduction)
    if sc.price_table not in PRICE_TABLES:
        raise DataError(f"unknown ltc price table {sc.price_table}")
    # official2027: 2027년부터 급여 수가·한도는 2027 공식값 × (1+growth)^(연도−2027). 비급여는 기존 가정(2026 × growth) 그대로.
    off27 = sc.price_table == "official2027" and M.year_of(m) >= 2027
    k27 = (1 + sc.growth) ** (M.year_of(m) - 2027) if off27 else None
    if sc.mode == HOME:
        if off27:
            if sc.home_planned_usage_2027 is None:
                raise DataError("official2027: 2027 재가 수가 입력 없음")
            limit = pol["ltc_home_monthly_limit_2027"].value[g] * k27
            usage = sc.home_planned_usage_2027 * k27
        else:
            limit = pol["ltc_home_monthly_limit_2026"].value[g] * price
            usage = sc.home_planned_usage * price
        covered = min(usage, limit)
        unc = sc.home_uncovered
        for a, b, d in sc.weekend_days_windows:
            if a <= m <= b:
                unc = home_uncovered(hh, d)
        out.update(service_cost=usage, covered=covered, over_limit=usage - covered, copay=covered * rate,
                   uncovered=unc * price)
    else:
        if not facility_eligible(hh, sc.grade):
            raise DataError(f"grade {sc.grade}: 시설급여 적격성 미충족 — 별도 인정 확인 전 최종 판정 불가")
        daily = (pol["ltc_facility_daily_cost_2027"].value[g] * k27 if off27
                 else pol["ltc_facility_daily_cost_2026"].value[g] * price)
        cost = daily * sc.facility_days(m)
        out.update(service_cost=cost, covered=cost, copay=cost * rate, uncovered=sc.facility_uncovered * price)
    gross = out["copay"] + out["over_limit"] + out["uncovered"]
    out["gross_burden"] = gross
    used = 0.0
    for c in sc.contributions:
        if c.usable and c.active(m):
            out[c.id] = out.get(c.id, 0.0) + c.monthly
            used += c.monthly
    out["contributions_used"] = used
    out["net"] = max(0.0, gross - used)
    return out


def net_path(hh: Household, sc: CareScenario) -> Callable[[int], float]:
    """월 -> 고객 순부담. cashflow.simulate(extra_outflow=...)에 그대로 넣는다."""
    cache: dict[int, float] = {}

    def f(m: int) -> float:
        if m not in cache:
            cache[m] = breakdown(hh, sc, m)["net"] if sc.in_care(m) else 0.0
        return cache[m]
    f.care_active = sc.in_care  # 돌봄 기간에는 어머니 용돈을 순부담으로 흡수 (cashflow)
    return f


def excluded_contributions(sc: CareScenario) -> list[dict]:
    """계산에서 뺀 미확정 분담액 (화면·보고서 표시용)."""
    return [{"id": c.id, "who": c.who, "monthly": c.monthly, "status": c.status, "approved": c.approved}
            for c in sc.contributions if not c.usable]


def policy_basis(hh: Household, sc: CareScenario) -> list[dict]:
    keys = ["ltc_copay_rate", "ltc_home_monthly_limit_2026" if sc.mode == HOME else "ltc_facility_daily_cost_2026"]
    if sc.mode == FACILITY:
        keys.append("ltc_facility_eligible_grades")
    return [{"key": k, "status": hh.policy[k].status, "source_url": hh.policy[k].source_url} for k in keys]


def _n(v: float, d: int = 2) -> str:
    return f"{v:,.{d}f}".rstrip("0").rstrip(".")


def care_formula(hh: Household, sc: CareScenario, m: int) -> str:
    """m월 순부담 산식 — 괄호와 중간값을 모두 표기 (V11: '11 + 5 + (4.5 × 13.5 = 60.75) = 76.75')."""
    b = breakdown(hh, sc, m)
    if not b["in_care"]:
        return "돌봄 기간 밖: 0"
    price = (1 + sc.growth) ** (M.year_of(m) - sc.price_base_year)
    rate = hh.policy["ltc_copay_rate"].value[sc.mode] * (1 - sc.copay_reduction)
    g = str(sc.grade)
    pf = "" if price == 1 else f" × 가격지수 {price:.4f}"
    if sc.mode == HOME:
        parts = []
        for it in hh.care.get("home_service_plan", {}).get("items", []):
            v = hh.policy[it["policy_key"]].value
            unit = v[g] if it.get("per_grade") else v
            parts.append(f"({it['service']} {_n(unit, 4)} × {it['count_per_month']} = {_n(unit * it['count_per_month'])})")
        limit = hh.policy["ltc_home_monthly_limit_2026"].value[g] * price
        covered = " + ".join(parts) + f" = {_n(b['service_cost'])}" if parts else _n(b["service_cost"])
        u = hh.care["home_uncovered_monthly"]
        days = sc.weekend_days_at(m)
        unc_used = b["uncovered"] / price
        if "fixed_items" in u and days is not None and abs(home_uncovered(hh, days) - unc_used) < 1e-9:
            wk = u["weekend_caregiver"]
            unc = (" + ".join(_n(x) for x in u["fixed_items"].values())
                   + f" + ({wk['label']} {_n(days)}일 × {_n(wk['daily_cost'])} = {_n(days * wk['daily_cost'])})")
            unc = f"({unc} = {_n(home_uncovered(hh, days))}){pf}"
        else:
            unc = f"{_n(unc_used)}{pf}"
        text = (f"급여 이용 {covered}{pf} (월 한도 {_n(limit)}"
                + (f" 초과분 {_n(b['over_limit'])} 전액 본인부담" if b["over_limit"] else " 이내") + f") × 본인부담 {rate:.0%}"
                f" = {_n(b['copay'])} + 비급여 {unc} = {_n(b['gross_burden'])}")
    else:
        daily = hh.policy["ltc_facility_daily_cost_2026"].value[g]
        days = sc.facility_days(m)
        text = (f"요양원 {g}등급 ({_n(daily, 4)} × {_n(days)}일"
                f"{'(달력 실제 일수)' if sc.days_basis == 'calendar' else '(월평균)'} = {_n(daily * days)}){pf} × 본인부담 "
                f"{rate:.0%} = {_n(b['copay'])} + 비급여 {_n(b['uncovered'])} = {_n(b['gross_burden'])}")
    used = [(c.who, c.monthly) for c in sc.contributions if c.usable and c.active(m)]
    if used:
        text += "".join(f" − {w} {_n(v)}" for w, v in used) + f" = {_n(b['net'])}"
    return text

