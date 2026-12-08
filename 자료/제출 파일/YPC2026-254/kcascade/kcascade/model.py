"""고객·제도 데이터 스키마와 로더.

설계서 Ⅸ의 데이터 그룹(고객/소득/지출/자산/부채/목표/돌봄/분석가정/검증)을 dataclass로 표현한다.
모든 레코드는 status를 가진다. 사람 승인 없이 confirmed로 바꾸는 코드는 두지 않는다.
"""
from __future__ import annotations

import json
from dataclasses import dataclass, field
from pathlib import Path

from . import months as M

ROOT = Path(__file__).resolve().parent.parent
CUSTOMER_PATH = ROOT / "data" / "customer_example.json"
POLICY_PATH = ROOT / "data" / "policy_2026.json"

CUSTOMER_STATUSES = {"example", "official_stat", "confirmed", "needs_confirmation", "conflicting", "assumed"}
EXPENSE_CATEGORIES = {"consumption", "insurance", "transfer", "tax", "education", "one_time", "other"}
POLICY_STATUSES = {"confirmed", "needs_confirmation", "conflicting", "assumed"}
UNCONFIRMED = {"needs_confirmation", "conflicting"}


class DataError(ValueError):
    pass


def _status(rec: dict, where: str, allowed: set[str]) -> str:
    s = rec.get("status")
    if s not in allowed:
        raise DataError(f"{where}: invalid status {s!r} (allowed: {sorted(allowed)})")
    return s


def _opt_month(s: str | None) -> int | None:
    return None if s is None else M.parse(s)


@dataclass(frozen=True)
class PolicyValue:
    key: str
    value: object
    unit: str
    source_url: str
    as_of: str
    status: str


@dataclass
class Person:
    key: str
    label: str
    birth_month: int
    retire_age: int | None
    status: str
    sex: str | None = None
    risk_profile: str | None = None
    quit_month: int | None = None  # 정년 전 퇴직(간병퇴직 S8 등) 근로 마지막 달. 있으면 retire_age보다 우선

    def age_month(self, age: int) -> int:
        """만 age세가 되는 달."""
        return M.add_years(self.birth_month, age)

    @property
    def normal_last_work_month(self) -> int | None:
        """정년(retire_age) 기준 근로 마지막 달 = 만 retire_age세가 되는 달 (그 달까지 지급)."""
        return None if self.retire_age is None else self.age_month(self.retire_age)

    @property
    def last_work_month(self) -> int | None:
        """근로소득을 받는 마지막 달. 정년 전 퇴직(quit_month)이 있으면 그 달."""
        return self.quit_month if self.quit_month is not None else self.normal_last_work_month


@dataclass
class Salary:
    id: str
    owner: str
    net_monthly: float
    gross_monthly: float
    annual_growth: float
    status: str


@dataclass
class PublicPension:
    id: str
    owner: str
    monthly_at_start: float  # 개시 시점 명목 월액 (산식이면 로더가 계산)
    status: str
    start_month: int = 0  # 로더가 제도값으로 계산해 채움
    formula: dict | None = None  # 공단 산식 중간값 (nps.basic_monthly_2026)
    join_month: int | None = None  # 산식 입력: 가입 시작월
    b_ratio: float | None = None  # 산식 입력: B = b_ratio × A


@dataclass
class Expense:
    id: str
    name: str
    monthly: float
    kind: str  # fixed | variable
    essential: bool
    start: int | None
    end: int | None
    status: str
    follows: str | None = None  # "enrollment": 자녀 재학 중인 달에만 (education.plan)
    category: str = "other"  # consumption(소비지출) | insurance | transfer | tax | education | one_time | other
    months: tuple[int, ...] | None = None  # 연 1회성 지출의 발생 월 (예: 재산세 7·9월). monthly = 1회 금액
    nominal: bool = False  # True면 물가 상승 없이 명목 금액 그대로
    replaced_by_care: bool = False  # 돌봄 기간에는 돌봄 순부담으로 흡수 (어머니 용돈)
    post_2041: bool = True  # 2041 이후 장기 노후자금 계산에 포함 여부
    in_consumption: bool = False  # 가계동향조사 소비지출(490.9)에 들어가는 항목 — 보험료 포함 (V08)

    def active(self, m: int) -> bool:
        in_window = (self.start is None or m >= self.start) and (self.end is None or m <= self.end)
        return in_window and (self.months is None or (m % 12 + 1) in self.months)

    @property
    def monthly_equivalent(self) -> float:
        """연 n회 지출을 월 평균으로 환산 (장기계산용)."""
        return self.monthly if self.months is None else self.monthly * len(self.months) / 12


@dataclass
class SavingsPlan:
    id: str
    to: str
    monthly: float
    end: int | None  # 고정 종료월
    status: str
    end_at_retirement_of: str | None = None  # "head"/"spouse": 그 사람의 근로 마지막 달까지
    end_at_last_tuition: bool = False  # 교육 경로의 마지막 등록금 납부월까지

    def end_month(self, persons: dict[str, "Person"], last_tuition: int | None = None) -> int:
        if self.end_at_retirement_of is not None:
            return persons[self.end_at_retirement_of].last_work_month
        if self.end_at_last_tuition:
            return last_tuition
        return self.end


@dataclass
class Asset:
    id: str
    name: str
    category: str  # cash_equivalent | savings_investment | retirement | use
    balance: float
    status: str
    return_class: str | None = None
    owner: str | None = None
    type: str | None = None
    monthly_accrual: float = 0.0
    earmark: str | None = None


@dataclass
class RetirementBenefit:
    """퇴직급여. DB형: 퇴직 다음 달 일시금 = 퇴직 직전 3개월 평균 세전 월급 × 근속연수(월/12)."""
    owner: str
    type: str  # DB
    service_start: int
    status: str


@dataclass
class Debt:
    id: str
    name: str
    type: str  # housing | consumer | other
    balance: float
    annual_rate: float
    remaining_months: int
    method: str
    status: str


@dataclass
class EducationGoal:
    first_academic_year: int
    semesters: int
    payment_months: list[int]
    annual_tuition_base: float  # 기준연도(price_base_year) 연 등록금
    priority: int
    adjustable: bool
    status: str
    path: str = "base"  # 교육 경로 (kcascade/education.py)
    retake: dict = field(default_factory=dict)  # delay_years, cost_monthly, cost_months, status
    military: dict = field(default_factory=dict)  # leave_after_semesters, status
    scholarship_annual: float = 0.0  # 국가장학금 등 연 수령액 (기본 0, 민감도용)


@dataclass
class RetirementGoal:
    target_financial_assets: float | None  # None이면 장기 필요액 PV로 계산
    target_spouse_age: int
    due: int
    priority: int
    adjustable: bool
    status: str


@dataclass
class LiquidityGoal:
    essential_months: int
    override_amount: float | None
    status: str
    include_care: bool = False  # True면 필수지출에 돌봄비 순부담도 포함 (강화 기준 민감도용, 기본 False)


@dataclass
class Assumptions:
    inflation: float
    tuition_growth: float
    returns: dict[str, float]
    retirement_benefit_tax_rate: float
    pension_withdrawal_tax_rate: float
    pension_access_age: int
    care_cost_growth: float
    facility_days_per_month: float
    post_2041_return: float
    status: str
    retirement_living: dict | None = None  # monthly, price_year, covers — 부부 은퇴 후 생활비 대체 기준
    facility_days_basis: str = "average"  # calendar(달력 실제 일수) | average(facility_days_per_month)
    ltc_price_table: str = "growth3"  # growth3 = 2026 수가 × 연 3% (기본, 확정 모델) | official2027 = 2027년부터 2027 공식 수가·한도 기준 (2026-11-11 검증 버전)


@dataclass
class Household:
    start: int
    end: int
    price_base_year: int
    persons: dict[str, Person]
    salaries: list[Salary]
    pensions: list[PublicPension]
    expenses: list[Expense]
    savings: list[SavingsPlan]
    assets: list[Asset]
    debts: list[Debt]
    education: EducationGoal
    retirement: RetirementGoal
    liquidity: LiquidityGoal
    assumptions: Assumptions
    care: dict
    policy: dict[str, PolicyValue]
    scenario_settings: dict
    statuses: list[tuple[str, str]] = field(default_factory=list)  # (경로, status)
    retirement_benefits: list[RetirementBenefit] = field(default_factory=list)
    # 근로 조정 (대안 A7 가족돌봄휴직 = 0, A8 근로시간 단축 = 0.75): (사람, 시작월, 끝월, 근로소득 비율)
    work_adjustments: list[tuple[str, int, int, float]] = field(default_factory=list)
    db_include_adjusted_wage: bool = False  # True면 DB 평균임금에 조정 기간 급여 포함 (A8 민감도)
    refill_enabled: bool = True  # 최소 유동성 보충 이체(투자→현금) 실행. False는 참고용 '보충 없음' 판정 (5차 2)

    def work_ratio(self, owner: str, m: int) -> float:
        r = 1.0
        for who, a, b, ratio in self.work_adjustments:
            if who == owner and a <= m <= b:
                r *= ratio
        return r

    @property
    def caregiver_quit(self) -> tuple[str, int] | None:
        """정년 전 퇴직한 사람 (key, 근로 마지막 달). 없으면 None."""
        return next(((k, p.quit_month) for k, p in self.persons.items() if p.quit_month is not None), None)

    @property
    def both_retired_month(self) -> int | None:
        """부부 모두 근로소득이 끝난 다음 달."""
        lasts = [p.last_work_month for k, p in self.persons.items() if k in ("head", "spouse")]
        return None if any(x is None for x in lasts) else max(lasts) + 1

    def asset(self, asset_id: str) -> Asset:
        for a in self.assets:
            if a.id == asset_id:
                return a
        raise KeyError(asset_id)

    def unconfirmed(self) -> list[tuple[str, str]]:
        return [(p, s) for p, s in self.statuses if s in UNCONFIRMED]


def load_policy(path: Path = POLICY_PATH) -> dict[str, PolicyValue]:
    raw = json.loads(Path(path).read_text(encoding="utf-8"))
    out = {}
    for key, rec in raw.items():
        if key.startswith("_"):
            continue
        st = _status(rec, f"policy.{key}", POLICY_STATUSES)
        for req in ("value", "unit", "source_url", "as_of"):
            if req not in rec:
                raise DataError(f"policy.{key}: missing {req}")
        out[key] = PolicyValue(key, rec["value"], rec["unit"], rec["source_url"], rec["as_of"], st)
    return out


def nps_start_month(person: Person, policy: dict[str, PolicyValue]) -> int:
    """국민연금 노령연금 첫 지급월 = 출생연도별 지급개시연령 도달월 + 지급개시 오프셋."""
    by = M.year_of(person.birth_month)
    age = None
    for row in policy["nps_normal_pension_age"].value:
        if row["birth_year_from"] <= by <= row["birth_year_to"]:
            age = row["age"]
    if age is None:
        raise DataError(f"no NPS pension age rule for birth year {by}")
    return person.age_month(age) + int(policy["nps_payment_start_offset_months"].value)


def load_household(customer_path: Path = CUSTOMER_PATH, policy_path: Path = POLICY_PATH) -> Household:
    raw = json.loads(Path(customer_path).read_text(encoding="utf-8"))
    return household_from_raw(raw, load_policy(policy_path))


def household_from_raw(raw: dict, policy: dict[str, PolicyValue]) -> Household:
    """고객 JSON(dict)에서 Household 생성. 민감도 분석은 raw를 바꿔 다시 만든다 (파생값 일관성)."""
    statuses: list[tuple[str, str]] = []

    def st(rec: dict, where: str) -> str:
        s = _status(rec, where, CUSTOMER_STATUSES)
        statuses.append((where, s))
        return s

    sim = raw["simulation"]
    st(sim, "simulation")
    start, end = M.parse(sim["start"]), M.parse(sim["end"])
    if end < start:
        raise DataError("simulation end before start")

    persons = {}
    for key, p in raw["persons"].items():
        persons[key] = Person(key, p["label"], M.parse(p["birth_month"]), p.get("retire_age"), st(p, f"persons.{key}"),
                              p.get("sex"), p.get("risk_profile"),
                              None if p.get("quit_month") is None else M.parse(p["quit_month"]))

    salaries, pensions = [], []
    for inc in raw["incomes"]:
        where = f"incomes.{inc['id']}"
        if inc["owner"] not in persons:
            raise DataError(f"{where}: unknown owner {inc['owner']}")
        if inc["type"] == "salary":
            salaries.append(Salary(inc["id"], inc["owner"], inc["net_monthly"], inc["gross_monthly"],
                                   inc["annual_growth"], st(inc, where)))
        elif inc["type"] == "national_pension":
            pp = PublicPension(inc["id"], inc["owner"], inc.get("monthly_at_start", 0.0), st(inc, where))
            pp.start_month = nps_start_month(persons[inc["owner"]], policy)
            if inc.get("method") == "nps_formula":
                pp.join_month, pp.b_ratio = M.parse(inc["join_month"]), float(inc["b_ratio"])
            pensions.append(pp)
        else:
            raise DataError(f"{where}: unknown income type {inc['type']}")

    expenses = []
    for e in raw["expenses"]:
        where = f"expenses.{e['id']}"
        if e["kind"] not in ("fixed", "variable"):
            raise DataError(f"{where}: kind must be fixed|variable")
        if e.get("follows") not in (None, "enrollment"):
            raise DataError(f"{where}: unknown follows {e['follows']}")
        cat = e.get("category", "other")
        if cat not in EXPENSE_CATEGORIES:
            raise DataError(f"{where}: unknown category {cat}")
        expenses.append(Expense(e["id"], e["name"], e["monthly"], e["kind"], bool(e["essential"]),
                                _opt_month(e.get("start")), _opt_month(e.get("end")), st(e, where), e.get("follows"),
                                cat, tuple(e["months"]) if e.get("months") else None, bool(e.get("nominal", False)),
                                bool(e.get("replaced_by_care", False)), bool(e.get("post_2041", True)),
                                bool(e.get("in_consumption", False))))

    assets = []
    for a in raw["assets"]:
        where = f"assets.{a['id']}"
        if a["category"] not in ("cash_equivalent", "savings_investment", "retirement", "use"):
            raise DataError(f"{where}: unknown category {a['category']}")
        assets.append(Asset(a["id"], a["name"], a["category"], a["balance"], st(a, where),
                            a.get("return_class"), a.get("owner"), a.get("type"),
                            a.get("monthly_accrual", 0.0), a.get("earmark")))
    asset_ids = {a.id for a in assets}
    for required in ("cash", "edu_fund", "investments"):
        if required not in asset_ids:
            raise DataError(f"assets: missing required account {required}")

    savings = []
    for s in raw["savings_plans"]:
        where = f"savings_plans.{s['id']}"
        if s["to"] not in asset_ids:
            raise DataError(f"{where}: unknown target account {s['to']}")
        if s["end"].startswith("retire:"):
            who = s["end"].split(":", 1)[1]
            if who not in persons:
                raise DataError(f"{where}: unknown person {who}")
            savings.append(SavingsPlan(s["id"], s["to"], s["monthly"], None, st(s, where), who))
        elif s["end"] == "last_tuition":
            savings.append(SavingsPlan(s["id"], s["to"], s["monthly"], None, st(s, where), end_at_last_tuition=True))
        else:
            savings.append(SavingsPlan(s["id"], s["to"], s["monthly"], M.parse(s["end"]), st(s, where)))

    debts = []
    for d in raw["debts"]:
        where = f"debts.{d['id']}"
        if d["type"] not in ("housing", "consumer", "other"):
            raise DataError(f"{where}: unknown debt type {d['type']}")
        debts.append(Debt(d["id"], d["name"], d["type"], d["balance"], d["annual_rate"],
                          d["remaining_months"], d["method"], st(d, where)))

    goals = {g["id"]: g for g in raw["goals"]}
    eg = goals["education"]
    tuition = eg["annual_tuition_override"]
    if tuition is None:
        tuition = policy[eg["tuition_policy_key"]].value
    education = EducationGoal(eg["first_academic_year"], eg["semesters"], list(eg["payment_months"]),
                              float(tuition), eg["priority"], eg["adjustable"], st(eg, "goals.education"),
                              eg.get("path", "base"), dict(eg.get("retake", {})), dict(eg.get("military", {})),
                              float(eg.get("scholarship_annual", 0.0)))
    for k in ("retake", "military"):
        if k in eg:
            st(eg[k], f"goals.education.{k}")
    rg = goals["retirement"]
    retirement = RetirementGoal(rg.get("target_financial_assets"), rg.get("target_spouse_age", 90),
                                M.parse(rg["due"]), rg["priority"],
                                rg["adjustable"], st(rg, "goals.retirement"))
    lg = goals["liquidity"]
    liquidity = LiquidityGoal(lg["essential_months"], lg["override_amount"], st(lg, "goals.liquidity"))

    care = raw["care"]
    st(care, "care")
    for k, v in care.items():
        if isinstance(v, dict):
            st(v, f"care.{k}")
    for c in care.get("contributions", []):
        st(c, f"care.contributions.{c['id']}")
    for c in care.get("scenario_assumptions", {}).get("contributions", []):
        st(c, f"care.scenario_assumptions.contributions.{c['id']}")
    scenario_settings = raw.get("scenario_settings", {"status": "assumed"})
    st(scenario_settings, "scenario_settings")

    asm = raw["assumptions"]
    assumptions = Assumptions(asm["inflation"], asm["tuition_growth"], dict(asm["returns"]),
                              asm["retirement_benefit_tax_rate"], asm["pension_withdrawal_tax_rate"],
                              asm["pension_access_age"], asm["care_cost_growth"], asm["facility_days_per_month"],
                              asm["post_2041_return"], st(asm, "assumptions"), asm.get("retirement_living"),
                              asm.get("facility_days_basis", "average"))
    for a in assets:
        if a.return_class is not None and a.return_class not in assumptions.returns:
            raise DataError(f"assets.{a.id}: no return assumption for {a.return_class}")

    rbs = []
    for rb in raw.get("retirement_benefits", []):
        where = f"retirement_benefits.{rb['owner']}"
        if rb["type"] != "DB":
            raise DataError(f"{where}: unsupported type {rb['type']}")
        rbs.append(RetirementBenefit(rb["owner"], rb["type"], M.parse(rb["service_start"]), st(rb, where)))
    if "family_context" in raw:
        st(raw["family_context"], "family_context")

    for key, pv in policy.items():
        statuses.append((f"policy.{key}", pv.status))

    hh = Household(start, end, raw["_meta"]["price_base_year"], persons, salaries, pensions, expenses,
                   savings, assets, debts, education, retirement, liquidity, assumptions, care, policy,
                   scenario_settings, statuses, rbs)
    refresh_pensions(hh)
    return hh


def refresh_pensions(hh: Household) -> None:
    """공단 산식 연금의 개시 월액을 현재 가입기간(가입 시작월 ~ 근로 마지막 달)으로 다시 계산.
    은퇴 시점을 바꾸는 대안(A4 등)은 바꾼 뒤 반드시 호출한다 — 가입기간이 늘면 연금도 는다."""
    from .nps import basic_monthly_2026
    for p in hh.pensions:
        if p.join_month is None:
            continue
        last = hh.persons[p.owner].last_work_month
        # 5차 3: 무급 휴직(근로소득 비율 0)은 납부예외로 가입기간에서 빼고(추후납부 미반영), 단축(0<비율<1)은 B를 낮춘다 (assumed)
        months = range(p.join_month, last + 1)
        excluded = frozenset(m for m in months if hh.work_ratio(p.owner, m) == 0)
        f = basic_monthly_2026(hh.policy["nps_A_value_2026"].value, p.b_ratio, p.join_month, last, excluded,
                               (lambda m, o=p.owner: hh.work_ratio(o, m)) if hh.work_adjustments else None)
        p.formula = f
        p.monthly_at_start = f["monthly_2026"] * (1 + hh.assumptions.inflation) ** (
            M.year_of(p.start_month) - hh.price_base_year)
