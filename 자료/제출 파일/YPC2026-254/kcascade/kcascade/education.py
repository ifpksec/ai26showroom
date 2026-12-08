"""자녀 교육 경로 — 등록금 일정을 '학기 목록'으로 만들어 재수·군 복무 휴학 공백을 표현한다.

경로 (customer goals.education.path):
  base             기본: first_academic_year 입학, 8학기 연속
  retake           재수: 입학 1년 지연 + 재수비용 월 X만원 × N개월 (원래 입학 시점부터, assumed + TODO)
  military         군 복무: leave_after_semesters 학기(기본 4 = 2학년)를 마친 뒤 복무기간(policy, needs_confirmation)만큼 휴학
  retake_military  재수 + 군 복무

학기 시작월 = 납부월 + 1 (2월 납부 → 3월 학기, 8월 납부 → 9월 학기). 휴학 뒤에는 '휴학 시작 + 복무개월' 이후
처음 시작하는 학기부터 복학한다. 학년도 Y 학기 등록금 = 기준 연 등록금 × (1+상승률)^(Y−기준연도) / 연 학기 수.
재학 중인 달(학기 시작월부터 6개월)에만 '대학 생활비(follows=enrollment)'가 나간다.
"""
from __future__ import annotations

import copy
from dataclasses import dataclass, field

from . import months as M
from .model import DataError, Household

PATHS = {"base": "기본", "retake": "재수", "military": "군 복무", "retake_military": "재수+군 복무"}


@dataclass(frozen=True)
class Semester:
    index: int
    academic_year: int
    pay_month: int
    start_month: int


@dataclass(frozen=True)
class EducationPlan:
    path: str
    semesters: tuple[Semester, ...]
    retake_months: frozenset = field(default_factory=frozenset)
    retake_monthly: float = 0.0
    leave: tuple[int, int] | None = None  # (휴학 시작월, 복학 가능월)

    @property
    def last_tuition_month(self) -> int:
        return self.semesters[-1].pay_month

    @property
    def enrolled_months(self) -> frozenset:
        per_year = len({s.pay_month % 12 for s in self.semesters}) or 1
        span = 12 // per_year
        return frozenset(m for s in self.semesters for m in range(s.start_month, s.start_month + span))

    def tuition(self, hh: Household) -> dict[int, float]:
        eg = hh.education
        per_year = len(eg.payment_months)
        # 장학금(연 수령액, 기본 0)은 학기마다 균등 차감, 0 미만 없음
        return {s.pay_month: max(0.0, eg.annual_tuition_base * (1 + hh.assumptions.tuition_growth)
                                 ** (s.academic_year - hh.price_base_year) / per_year - eg.scholarship_annual / per_year)
                for s in self.semesters}


def build_semesters(entry_year: int, n: int, payment_months: list[int], leave_after: int | None = None,
                    leave_months: int = 0) -> tuple[tuple[Semester, ...], tuple[int, int] | None]:
    pms = sorted(payment_months)
    placed: list[Semester] = []
    leave = None
    year = entry_year
    while len(placed) < n:
        for pm in pms:
            if len(placed) == n:
                break
            pay = M.ym(year, pm)
            start = pay + 1
            if leave is not None and start < leave[1]:
                continue
            placed.append(Semester(len(placed) + 1, year, pay, start))
            if leave_after and len(placed) == leave_after and leave is None:
                leave_start = start + 12 // len(pms)
                leave = (leave_start, leave_start + leave_months)
        year += 1
    return tuple(placed), leave


def plan(hh: Household, path: str | None = None) -> EducationPlan:
    eg = hh.education
    path = path or eg.path
    if path not in PATHS:
        raise DataError(f"unknown education path {path}")
    retake = path in ("retake", "retake_military")
    military = path in ("military", "retake_military")
    if military and hh.persons["child"].sex != "male":
        raise DataError("군 복무 경로는 자녀 성별이 남(male)일 때만")
    entry = eg.first_academic_year + (eg.retake["delay_years"] if retake else 0)
    leave_after = eg.military["leave_after_semesters"] if military else None
    leave_months = int(hh.policy["military_service_months"].value) if military else 0
    sems, leave = build_semesters(entry, eg.semesters, eg.payment_months, leave_after, leave_months)
    retake_months, retake_monthly = frozenset(), 0.0
    if retake:
        first_start = M.ym(eg.first_academic_year, min(eg.payment_months)) + 1
        retake_months = frozenset(range(first_start, first_start + eg.retake["cost_months"]))
        retake_monthly = float(eg.retake["cost_monthly"])
    return EducationPlan(path, sems, retake_months, retake_monthly, leave)


def with_path(hh: Household, path: str) -> Household:
    h = copy.deepcopy(hh)
    h.education.path = path
    plan(h)  # 검증
    return h


def path_sensitivity(hh: Household) -> list[dict]:
    """교육 경로 민감도 표 (S0~S8과 별도). 경로마다: 학기 일정, 은퇴 후 납부 여부, S0·S1 목표 충족, 임계점 변화."""
    from .care import net_path, scenario_from_household
    from .stress import evaluate, max_affordable_net_care_cost

    dur = hh.scenario_settings["base_duration_months"]
    g = hh.assumptions.care_cost_growth
    head_last = hh.persons["head"].last_work_month
    rows, base_threshold = [], None
    for path, label in PATHS.items():
        h = with_path(hh, path)
        p = plan(h)
        tuition = p.tuition(h)
        s0 = evaluate(h)
        s1 = evaluate(h, net_path(h, scenario_from_household(h, "home", duration=dur)))
        th = max_affordable_net_care_cost(h, h.start, dur, g)["value"]
        if path == "base":
            base_threshold = th
        after = [m for m in tuition if m > head_last]
        rows.append({
            "path": path, "label": label,
            "entry_year": p.semesters[0].academic_year,
            "first_tuition": M.fmt(p.semesters[0].pay_month),
            "last_tuition": M.fmt(p.last_tuition_month),
            "leave": None if p.leave is None else f"{M.fmt(p.leave[0])}~{M.fmt(p.leave[1] - 1)}",
            "n_semesters": len(p.semesters),
            "tuition_total": sum(tuition.values()),
            "retake_cost_total": sum(r["retake_cost"] for r in s0["sim"].rows),
            "head_last_work_month": M.fmt(head_last),
            "tuition_after_head_retirement": bool(after),
            "tuition_after_head_retirement_count": len(after),
            "months_last_tuition_to_head_retirement": head_last - p.last_tuition_month,
            "s0_education_ok": s0["education_ok"], "s0_retirement_ok": s0["retirement_ok"],
            "s0_liquidity_ok": s0["liquidity_ok"], "s0_goals_met": s0["goals_met"],
            "s0_retirement_assets": s0["summary"]["retirement_financial_assets"],
            "s1_goals_met": s1["goals_met"], "s1_first_violation_month": s1["first_violation_month"],
            "threshold_duration_months": dur, "threshold_base": th,
            "threshold_change_vs_base": None if th is None or base_threshold is None else th - base_threshold,
        })
    return rows
