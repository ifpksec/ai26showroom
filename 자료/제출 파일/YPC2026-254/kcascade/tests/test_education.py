"""교육 경로(학기 목록): 기본 / 재수 / 군 복무 / 재수+군 복무."""
import copy

import pytest

from kcascade import months as M
from kcascade import verify as V
from kcascade.audit import audit_case
from kcascade.care import scenario_from_household
from kcascade.cashflow import simulate
from kcascade.education import PATHS, build_semesters, path_sensitivity, plan, with_path
from kcascade.model import DataError
from kcascade.scenarios import Case, outcome

PAYS = {
    "base": ["2028-02", "2028-08", "2029-02", "2029-08", "2030-02", "2030-08", "2031-02", "2031-08"],
    "retake": ["2029-02", "2029-08", "2030-02", "2030-08", "2031-02", "2031-08", "2032-02", "2032-08"],
    # 2학년(4학기) 마친 뒤 2030-03 입대, 18개월 → 2031-09 복학 (2031-08 납부)
    "military": ["2028-02", "2028-08", "2029-02", "2029-08", "2031-08", "2032-02", "2032-08", "2033-02"],
    "retake_military": ["2029-02", "2029-08", "2030-02", "2030-08", "2032-08", "2033-02", "2033-08", "2034-02"],
}


@pytest.mark.parametrize("path", list(PATHS))
def test_semester_lists_hand_calc(example, path):
    p = plan(with_path(example, path))
    assert [M.fmt(s.pay_month) for s in p.semesters] == PAYS[path]
    assert [s.index for s in p.semesters] == list(range(1, 9))


def test_military_leave_window(example):
    p = plan(with_path(example, "military"))
    assert (M.fmt(p.leave[0]), M.fmt(p.leave[1] - 1)) == ("2030-03", "2031-08")
    assert p.leave[1] - p.leave[0] == 18


def test_build_semesters_generic():
    sems, leave = build_semesters(2028, 4, [2, 8], leave_after=2, leave_months=6)
    # 2028-02·08 → 휴학 2029-03~2029-08 → 2029-09 학기(2029-08 납부)부터
    assert [M.fmt(s.pay_month) for s in sems] == ["2028-02", "2028-08", "2029-08", "2030-02"]


def test_tuition_amount_follows_academic_year(example):
    h = with_path(example, "military")
    t = plan(h).tuition(h)
    assert t[M.parse("2033-02")] == pytest.approx(823.15 * 1.03 ** (2033 - 2026) / 2)


def test_retake_cost_hand_calc(example):
    """재수비용 월 165 (2026 가격) × 10개월, 2028-03~2028-12 (팀 확정표 2차 4). 물가 2%:
    165 × 1.02² × 10 = 165 × 1.0404 × 10 = 1,716.66"""
    h = with_path(example, "retake")
    rows = simulate(h).rows
    total = sum(r["retake_cost"] for r in rows)
    assert total == pytest.approx(165 * 1.02 ** 2 * 10)
    assert total == pytest.approx(1716.66, abs=1e-4)
    on = [r["month"] for r in rows if r["retake_cost"] > 0]
    assert on[0] == "2028-03" and on[-1] == "2028-12" and len(on) == 10


def test_college_living_only_while_enrolled(example):
    h = with_path(example, "military")
    rows = {r["month"]: r for r in simulate(h).rows}
    base_rows = {r["month"]: r for r in simulate(example).rows}
    # 복무 중(2030-03~2031-08)에는 대학 생활비(월 50, 2026 가격) 없음
    assert base_rows["2030-05"]["exp_variable"] - rows["2030-05"]["exp_variable"] == pytest.approx(50 * 1.02 ** 4)
    assert rows["2032-05"]["exp_variable"] > base_rows["2032-05"]["exp_variable"]  # 복학 후 생활비, 기본은 졸업


def test_edu_savings_and_release_follow_last_tuition(example):
    h = with_path(example, "retake_military")
    rows = {r["month"]: r for r in simulate(h).rows}
    assert rows["2034-02"]["edu_release"] >= 0 and rows["2034-02"]["tuition_due"] > 0
    assert rows["2034-02"]["edu_fund_end"] == 0
    assert rows["2034-01"]["edu_fund_end"] > 0


def test_military_requires_male(example):
    h = copy.deepcopy(example)
    h.persons["child"].sex = "female"
    with pytest.raises(DataError):
        with_path(h, "military")
    assert plan(with_path(h, "retake")).path == "retake"


@pytest.mark.parametrize("path", list(PATHS))
def test_independent_verifier_per_path(example, path):
    """경로마다 검증기 K02~K14가 통과 (등록금 일정은 검증기가 따로 다시 만든다)."""
    h = with_path(example, path)
    assert V.indep_tuition(h) == pytest.approx(plan(h).tuition(h))
    for sc in (None, scenario_from_household(h, "home", duration=60)):
        case = Case("T", path, "", h, sc)
        checks, _ = audit_case(case, outcome(case))
        assert all(k["passed"] for k in checks), [k for k in checks if not k["passed"]]


@pytest.fixture(scope="module")
def sens(example):
    return {r["path"]: r for r in path_sensitivity(example)}


def test_sensitivity_table(sens, example):
    assert list(sens) == list(PATHS)
    assert sens["base"]["threshold_duration_months"] == example.scenario_settings["base_duration_months"] == 36
    assert sens["base"]["threshold_base"] == 306 and sens["base"]["threshold_change_vs_base"] == 0
    assert sens["retake"]["threshold_base"] < sens["base"]["threshold_base"]
    assert sens["retake_military"]["last_tuition"] == "2034-02"
    assert sens["retake_military"]["months_last_tuition_to_head_retirement"] == 3
    assert not any(r["tuition_after_head_retirement"] for r in sens.values())
    assert all(r["s0_goals_met"] for r in sens.values())
    assert sens["retake"]["retake_cost_total"] == pytest.approx(1716.66, abs=1e-4)


def test_default_scenarios_use_base_path(example):
    assert example.education.path == "base"
    assert example.persons["child"].sex == "male"
