"""S8 배우자 간병퇴직, 퇴직 시점 임계점, A6, R7 경보, K15 검증 (팀 확정표 3차)."""
import pytest

from kcascade import months as M
from kcascade import verify as V
from kcascade.alerts import alerts_for, r7_from_extraction
from kcascade.alternatives import alternative_cases
from kcascade.care import breakdown, home_uncovered, net_path, scenario_from_household
from kcascade.caregiver import comparison
from kcascade.cashflow import simulate
from kcascade.explain import facts_from, check_amounts, template_explanation
from kcascade.scenarios import build_scenarios, outcome
from kcascade.stress import earliest_feasible_quit_month, evaluate, with_caregiver_quit, without_caregiver_quit

NOV, DEC = M.parse("2026-11"), M.parse("2026-12")


@pytest.fixture(scope="module")
def cases(example):
    return build_scenarios(example)


@pytest.fixture(scope="module")
def s8(cases):
    return outcome(cases["S8"])


# ---------- 손계산 검산 (팀 확정표 3차) ----------

def test_s8_net_burden_hand_calc(example, cases):
    """S8 재가 2등급: 본인부담 227.628 × 15% = 34.1442 + 비급여 식비 11 + 소모품 5 (주말 간병인 0일)
    = 50.1442 (≈ 50.1). S1은 주말 간병인 4.5일 × 13.5 = 60.75가 더해져 110.8942."""
    b = breakdown(cases["S8"].hh, cases["S8"].care, NOV)
    assert b["copay"] == pytest.approx(34.1442)
    assert b["uncovered"] == pytest.approx(11 + 5)
    assert b["net"] == pytest.approx(34.1442 + 11 + 5) and b["net"] == pytest.approx(50.1, abs=0.05)
    assert breakdown(example, cases["S1"].care, NOV)["net"] - b["net"] == pytest.approx(4.5 * 13.5)


def test_extended_weekend_caregiver_hand_calc(example, cases):
    """주말 간병인 4.5일 → 8.5일(주말 전부): 110.8942 + 4 × 13.5 = 164.8942 (≈ 164.9) → 배우자 근무 유지 시 충족."""
    assert home_uncovered(example, 8.5) == pytest.approx(11 + 5 + 8.5 * 13.5)
    sc = cases["S1"].care.with_(home_uncovered=home_uncovered(example, 8.5))
    net = breakdown(example, sc, NOV)["net"]
    assert net == pytest.approx(110.8942 + 4 * 13.5) and net == pytest.approx(164.9, abs=0.05)
    assert evaluate(example, net_path(example, sc))["goals_met"]


def test_spouse_income_db_nps_after_quit(cases):
    """손계산: 배우자 근로 마지막 달 2026-12 → 2027-01부터 근로소득 0.
    DB: 2026-10~12 평균 세전 450 × 근속(2016-01~2026-12) 132개월 / 12 = 4,950 → 2027-01 지급.
    국민연금: 2000-01~2026-12 가입 324개월, α 합 = 172.8 + 18 + 278.46 + 1.29 × 12 = 484.74,
    n = 84 → 484.74/324 × 702.57242 × (1 + 0.05 × 84/12) / 12 = 118.25 (정년 근무 155.07보다 작음)."""
    hq = cases["S8"].hh
    rows = simulate(hq, net_path(hq, cases["S8"].care)).rows
    by = {r["month"]: r for r in rows}
    assert by["2026-12"]["salary_spouse"] > 0 and by["2027-01"]["salary_spouse"] == 0
    assert all(r["salary_spouse"] == 0 for r in rows if r["m"] > DEC)
    assert by["2027-01"]["db_lump_sum_gross"] == pytest.approx(450 * 132 / 12) == pytest.approx(4950)
    assert by["2036-10"]["db_lump_sum_gross"] == 0  # 정년 시점에 또 받지 않음
    assert sum(r["db_lump_sum_gross"] > 0 for r in rows) == 2  # 배우자 2027-01 + 가구주 2034-06
    nps = next(p for p in hq.pensions if p.owner == "spouse")
    assert nps.formula["months"] == 324 and nps.formula["over_20y_months"] == 84
    assert nps.formula["monthly_2026"] == pytest.approx(484.74 / 324 * 702.57242 * (1 + 0.05 * 84 / 12) / 12)
    assert nps.formula["monthly_2026"] == pytest.approx(118.25, abs=0.01)


def test_quit_does_not_touch_original(example, cases):
    assert example.caregiver_quit is None
    assert next(p for p in example.pensions if p.owner == "spouse").formula["months"] == 441
    back = without_caregiver_quit(cases["S8"].hh)
    assert back.caregiver_quit is None and back.persons["spouse"].last_work_month == M.parse("2036-09")
    with pytest.raises(ValueError):
        with_caregiver_quit(example, "spouse", M.parse("2036-10"))  # 정년 뒤로는 못 감


# ---------- S8 결과 ----------

def test_s8_fails_with_income_loss(s8):
    assert s8["goals_met"] is False and s8["first_violation_month"] == "2028-06"
    assert not (s8["education_ok"] or s8["retirement_ok"] or s8["liquidity_ok"])
    assert s8["caregiver_quit"] == {"who": "spouse", "label": "배우자", "last_work_month": "2026-12"}
    assert s8["purchase_care_threshold"] == 306  # 돈으로 사는 돌봄의 상한 = S1 조건 금액 임계점
    assert s8["excluded_contributions"] and not s8["contributions_used"]  # 분담 미확정 → 0 (S1과 같음)


def test_s8_explanation_mentions_purchase_threshold(cases, s8):
    alts = [outcome(c) for c in alternative_cases(cases["S8"])]
    text = template_explanation(s8, alts)
    assert "간병퇴직 대신 간병인을 더 써도 월 순돌봄비가 306만원 이하면" in text
    assert "간병퇴직으로 근로소득이 끊기고" in text and "2026-12" in text
    assert check_amounts(text, facts_from(s8, alts))["ok"]


def test_comparison_table(example):
    c = comparison(example)
    rows = {r["id"]: r for r in c["rows"]}
    assert list(rows) == ["S1", "S1+", "A7", "A8", "A8-N", "S8"]
    assert all(rows[i]["goals_met"] for i in ("S1", "S1+", "A7", "A8", "A8-N")) and not rows["S8"]["goals_met"]
    assert rows["S8"]["spouse_db_lump_sum_gross"] == pytest.approx(4950)
    assert rows["S1"]["spouse_db_lump_sum_gross"] == pytest.approx(11382.36, abs=0.01)
    assert rows["S8"]["spouse_nps_monthly_2026"] < rows["S1"]["spouse_nps_monthly_2026"]
    assert rows["S8"]["retirement_assets_2041_12"] < rows["S1"]["retirement_assets_2041_12"]
    for k in ("long_term_surplus_spouse_90", "long_term_surplus_spouse_95", "first_violation_month"):
        assert k in rows["S8"]


# ---------- 퇴직 시점 임계점 ----------

def test_earliest_quit_month_boundary_and_monotone(example, cases):
    """돌봄비 S8 구조 고정. 근로 마지막 달 2029-04면 충족, 2029-03이면 미충족 (4차 1-1 보험료 중복 제거 후).
    탐색 범위 전체(2026-12~2036-09)를 전수로 다시 돌려 '늦게 퇴직할수록 유리' 단조성을 확인."""
    sc = cases["S8"].care
    r = earliest_feasible_quit_month(example, sc, "spouse", DEC)
    assert r["value"] == "2029-04" and r["search"]["method"] == "binary"
    assert r["check_value_feasible"] and r["check_value_minus_1_feasible"] is False
    f = net_path(example, sc)
    pattern = [evaluate(with_caregiver_quit(example, "spouse", q), f)["goals_met"]
               for q in range(DEC, M.parse("2036-09") + 1)]
    first = pattern.index(True)
    assert all(pattern[first:]) and not any(pattern[:first])
    assert M.fmt(DEC + first) == "2029-04"


def test_quit_threshold_vs_care_end(example):
    """퇴직 시점 임계점 2029-04는 돌봄 종료월 2029-10보다 앞 → 돌봄 기간 마지막 7개월(2029-04~10)에는 퇴직해도 충족.
    (보험료 중복 제거 전에는 2030-04로 돌봄 종료 뒤였음 — 결론 문구는 엔진 값에 따라 바뀌어야 함)"""
    q = comparison(example)["earliest_quit"]
    assert q["care_end_month"] == "2029-10" and q["after_care_ends"] is False and q["age_at_value"] == 52


# ---------- A6 ----------

def test_a6_buy_care_instead_of_quit(cases):
    alts = {c.id: c for c in alternative_cases(cases["S8"])}
    assert list(alts) == ["S8-A1", "S8-A2", "S8-A3", "S8-A4", "S8-A5", "S8-A6", "S8-A7", "S8-A8", "S8-A8N"]
    a6 = outcome(alts["S8-A6"])
    assert a6["goals_met"] and a6["caregiver_quit"] is None
    assert a6["net_burden_first_month"] == pytest.approx(110.8942)
    assert a6["goals_adjusted_or_given_up"] == ["없음 (포기 목표 없음)"]
    assert any("가족돌봄휴직" in x for x in a6["additional_conditions"])
    p = a6["parameters"]
    assert p["extended_net_first_month"] == pytest.approx(164.8942) and p["extended_goals_met"] is True
    assert "A6" not in {c.id.split("-")[-1] for c in alternative_cases(cases["S1"])}  # 간병퇴직 기준에만


def test_a4_on_s8_does_not_move_quitter(cases):
    a4 = next(c for c in alternative_cases(cases["S8"]) if c.id.endswith("A4"))
    assert all(t["spouse_retire_age"] == 60 for t in a4.parameters["tried"])
    assert "배우자는 2026-12 간병퇴직 유지" in a4.goals_adjusted[0]


# ---------- R7 경보 ----------

def test_r7_on_caregiver_quit(cases, s8):
    hq = cases["S8"].hh
    rows = simulate(hq, net_path(hq, cases["S8"].care)).rows
    r7 = [a for a in alerts_for(hq, cases["S8"].care, s8, rows) if a["rule"] == "R7"]
    assert len(r7) == 1 and r7[0]["month"] == "2027-01" and r7[0]["urgency"] == "high"
    assert "155.1 → 118.3" in r7[0]["cause"]


def test_r7_from_household_intent_and_extraction(example, cases):
    import copy
    from kcascade.scenarios import Case
    s0 = outcome(cases["S0"])
    assert not any(a["rule"] == "R7" for a in alerts_for(example, None, s0, simulate(example).rows))
    h = copy.deepcopy(example)
    h.care["caregiver_quit_intent"]["value"] = "배우자 퇴직 검토"
    o = outcome(Case("S0", "intent", "", h, None))
    r7 = [a for a in alerts_for(h, None, o, simulate(h).rows) if a["rule"] == "R7"]
    assert len(r7) == 1 and r7[0]["urgency"] == "high" and "배우자 퇴직 검토" in r7[0]["cause"]
    ext = {"items": [{"field": "caregiver_quit_intent", "value": "그만둘까 생각 중", "evidence": ["제가 회사를 그만둘까 해요"],
                      "status": "needs_confirmation"}, {"field": "care_start", "value": "다음 달", "evidence": [],
                                                       "status": "confirmed"}]}
    al = r7_from_extraction(ext, NOV)
    assert len(al) == 1 and "회사를 그만둘까" in al[0]["cause"]
    assert r7_from_extraction({"items": [{"field": "caregiver_quit_intent", "value": "", "evidence": [],
                                          "status": "needs_confirmation"}]}, NOV) == []
    assert r7_from_extraction(None, NOV) == []


def test_customer_quit_intent_default_null(example):
    rec = example.care["caregiver_quit_intent"]
    assert rec["value"] is None and rec["status"] == "needs_confirmation"


# ---------- K15 ----------

def test_k15_passes_on_s8_and_skips_otherwise(example, cases):
    hq = cases["S8"].hh
    rows = simulate(hq, net_path(hq, cases["S8"].care)).rows
    k = V.k15_caregiver_quit(hq, rows)
    assert k["passed"], k["failures"]
    assert V.k15_caregiver_quit(example, simulate(example).rows) is None


# ---------- A7 가족돌봄휴직 · A8 근로시간 단축 (4차 1-7) ----------

def test_a7_family_care_leave_hand_calc(cases):
    """A7 손계산: 부인 2026-11~2027-01(3개월, 연 90일) 무급 → 그 3개월 배우자 근로소득 0, 2027-02부터 정상(360 × 1.02).
    휴직 중 주말 간병인 0일 → 순부담 34.1442 + 11 + 5 = 50.1442, 복귀 후 4.5일 → 2027-02 (110.8942 × 1.03)."""
    a7 = next(c for c in alternative_cases(cases["S8"]) if c.id.endswith("A7"))
    rows = {r["month"]: r for r in simulate(a7.hh, net_path(a7.hh, a7.care)).rows}
    assert [rows[m]["salary_spouse"] for m in ("2026-11", "2026-12", "2027-01")] == [0, 0, 0]
    assert rows["2027-02"]["salary_spouse"] == pytest.approx(360 * 1.02)
    assert breakdown(a7.hh, a7.care, NOV)["net"] == pytest.approx(34.1442 + 11 + 5)
    assert breakdown(a7.hh, a7.care, M.parse("2027-02"))["net"] == pytest.approx(110.8942 * 1.03)
    o = outcome(a7)
    assert o["goals_met"] and o["caregiver_quit"] is None and o["goals_adjusted_or_given_up"] == ["없음 (포기 목표 없음)"]
    assert a7.hh.policy["family_care_leave"].status == "needs_confirmation"


def test_a8_reduced_hours_hand_calc(cases):
    """A8 손계산: 돌봄 36개월(2026-11~2029-10) 주 40 → 30시간 → 배우자 근로소득 360 × 0.75 = 270 (2026-11),
    2029-11부터 정상. 주말 간병인 2일 → 순부담 34.1442 + 11 + 5 + (2 × 13.5 = 27) = 77.1442.
    단축 기간을 퇴직금 평균임금에 넣든 빼든 같음 (단축 종료 2029-10 ≪ 퇴직 직전 3개월 2036-07~09)."""
    from kcascade.alternatives import a8_reduced_hours
    a8 = next(c for c in alternative_cases(cases["S8"]) if c.id.endswith("A8"))
    rows = {r["month"]: r for r in simulate(a8.hh, net_path(a8.hh, a8.care)).rows}
    assert rows["2026-11"]["salary_spouse"] == pytest.approx(270)
    assert rows["2029-10"]["salary_spouse"] == pytest.approx(360 * 1.02 ** 3 * 0.75)
    assert rows["2029-11"]["salary_spouse"] == pytest.approx(360 * 1.02 ** 3)
    assert breakdown(a8.hh, a8.care, NOV)["net"] == pytest.approx(34.1442 + 11 + 5 + 2 * 13.5)
    inc = a8_reduced_hours(cases["S8"].hh, cases["S8"], include_in_avg_wage=True)
    assert outcome(inc)["retirement_assets_2041_12"] == pytest.approx(outcome(a8)["retirement_assets_2041_12"])
    assert outcome(a8)["goals_met"]
    assert a8.hh.policy["family_care_reduced_hours"].status == "needs_confirmation"
    assert a8.hh.policy["reduced_hours_avg_wage_exclusion"].status == "needs_confirmation"


def test_s8_framing_evidence_vs_assumption(example, s8):
    """4차 2: S8은 '간병퇴직을 선택할 경우의 고위험 스트레스 시나리오'. 상담 근거(C10 야간 낙상 원문)와 가정(퇴직 시점)을 구분하고,
    상담에 없는 간병퇴직 의사를 '발견했다'고 쓰지 않는다. 근거 인용문은 C10 원문에 실제로 있어야 한다."""
    from kcascade.extraction.corpus import load_consultation
    ev = example.scenario_settings["s8_evidence"]
    assert ev["quote"] in load_consultation(ev["consultation"])
    assert "고위험 스트레스 시나리오" in s8["name"]
    text = template_explanation(s8)
    assert "상담에서 확인된 돌봄 공백(C10 야간 낙상)을 근거로 관련 위험을 추가 분석" in text
    assert "가정(상담 근거 없음)" in text and "발견" not in text
    assert "상담 기록에 근거가 없다" in example.scenario_settings["s8_condition_note"]


def test_duration_wording_and_key_question(example):
    """36개월은 기본 계획기간(명시적 가정) — '평균 생존기간의 2배' 표현 금지. 핵심 질문은 README·S0 설명에."""
    import json
    from pathlib import Path
    from kcascade.scenarios import KEY_QUESTION
    root = Path(__file__).resolve().parent.parent
    for f in ("data/customer_example.json", "data/policy_2026.json", "README.md", "outputs/report/captions.md"):
        t = (root / f).read_text(encoding="utf-8")
        assert "2배" not in t, f
    assert "기본 계획기간(명시적 시나리오 가정)" in example.care["care_duration_months"]["note"]
    assert "참고 자료" in json.loads((root / "data/policy_2026.json").read_text(encoding="utf-8"))["ltc_survival_mean_days"]["source_note"]
    readme = (root / "README.md").read_text(encoding="utf-8")
    assert "어떤 돌봄 방식과 가족 분담·근로유지 전략을 골라야 하는가?" in readme
    s0 = outcome(build_scenarios(example)["S0"])
    assert KEY_QUESTION in template_explanation(s0)


# ---------- 5차 3: 제도 조건과 국민연금·퇴직급여 ----------

def _alt(cases, suffix):
    return next(c for c in alternative_cases(cases["S8"]) if c.id.endswith(suffix))


def test_a7_nps_excludes_unpaid_months(cases):
    """A7 무급 휴직 3개월 = 납부예외 → 가입 441 − 3 = 438개월 (추후납부 미반영). 월액은 S1보다 작다."""
    p = next(x for x in _alt(cases, "A7").hh.pensions if x.owner == "spouse").formula
    assert p["months"] == 438 and p["excluded_months"] == 3
    assert p["monthly_2026"] < 155.07


def test_a8_and_a8n_nps_b_scaled(cases):
    """A8 36개월 75% → B' = 1.2A × (1 − 36×0.25/441) = 1.2A × (1 − 9/441). A8-N 12개월 → (1 − 3/441).
    A8-N은 2027-10까지 단축, 2027-11부터 전일 근무·주말 간병인 4.5일."""
    a8, a8n = _alt(cases, "-A8"), _alt(cases, "A8N")
    f8 = next(x for x in a8.hh.pensions if x.owner == "spouse").formula
    f8n = next(x for x in a8n.hh.pensions if x.owner == "spouse").formula
    assert f8["b_scale"] == pytest.approx(1 - 9 / 441) and f8n["b_scale"] == pytest.approx(1 - 3 / 441)
    assert "(1 − 9 / 441)" in f8["b_formula"]
    assert a8.parameters["extension_months"] == 24 and a8.parameters["extension_conditional"] is True
    assert a8n.parameters["reduce_end"] == "2027-10" and a8n.parameters["extension_months"] == 0
    rows = {r["month"]: r for r in simulate(a8n.hh, net_path(a8n.hh, a8n.care)).rows}
    assert rows["2027-10"]["salary_spouse"] == pytest.approx(360 * 1.02 * 0.75)
    assert rows["2027-11"]["salary_spouse"] == pytest.approx(360 * 1.02)
    assert breakdown(a8n.hh, a8n.care, M.parse("2027-11"))["uncovered"] == pytest.approx((11 + 5 + 4.5 * 13.5) * 1.03)
    assert outcome(a8n)["goals_met"]


def test_db_avg_wage_excludes_reduction_overlapping_last_3_months(example):
    """가상 사례: 단축이 퇴직 직전 3개월(2036-07~09)과 겹쳐도 평균임금은 단축 전 임금(450 × 1.02^10)으로 계산.
    포함하는 경우(민감도)는 75%로 낮아진다. 근속월은 그대로 249."""
    import copy
    from kcascade.cashflow import db_lump_sum_gross
    h = copy.deepcopy(example)
    h.work_adjustments = [("spouse", M.parse("2035-01"), M.parse("2036-09"), 0.75)]
    full = 450 * 1.02 ** 10
    amt, months = db_lump_sum_gross(h, "spouse")
    assert months == 249 and amt == pytest.approx(full * 249 / 12)
    h.db_include_adjusted_wage = True
    assert db_lump_sum_gross(h, "spouse")[0] == pytest.approx(full * 0.75 * 249 / 12)
