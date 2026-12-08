"""의도적 오류유발 (T5, 2026-10-30) — 엔진 규칙을 어기는 입력·엔진을 넣었을 때 검증기가 잡는지.

기존 test_verifier_adversarial.py 와 겹치지 않게, 결과 행을 직접 고치는 대신 입력·중간 경로·요약 방식을 망가뜨린다.

처음 돌렸을 때 검증기가 못 잡은 것 3건 → 검증기 보강 후 통과:
- 주택을 저축·투자자산으로 분류: K13이 입력의 분류를 그대로 믿음 → 주택·자동차를 id·이름으로 따로 식별
- 미확정 분담이 현금흐름 순부담 경로로 새어 들어감: K08이 돌봄비 구성 함수만 봄 → 현금흐름 행의 순부담도 대조
- 퇴직 후 소득을 월 순수입 합계에만 숨김: 급여 칸만 보는 K03·K15로는 못 잡음 → K02에 '순수입 = 근로소득 + 국민연금' 추가
"""
import copy

import pytest

from kcascade import months as M
from kcascade import verify as V
from kcascade.care import Contribution, breakdown, net_path, scenario_from_household
from kcascade.cashflow import simulate
from kcascade.explain import check_amounts, facts_from, template_explanation
from kcascade.scenarios import build_scenarios, outcome


@pytest.fixture(scope="module")
def cases(example):
    return build_scenarios(example)


def test_nps_start_moved_before_legal_age_in_input(example):
    """입력에서 가구주 국민연금 개시월을 은퇴 직후(2034-06)로 당겨, 엔진이 법정 개시(2039-06) 전 현금유입을 만든 경우.
    (기존 K06 테스트는 결과 행 조작 — 이번엔 엔진이 입력대로 '정상' 계산한 결과)"""
    h = copy.deepcopy(example)
    head = next(p for p in h.pensions if p.owner == "head")
    head.start_month = M.parse("2034-06")
    rows = simulate(h).rows
    assert any(r["nps_head"] > 0 for r in rows if r["m"] < M.parse("2039-06"))  # 엔진은 입력대로 일찍 지급
    k = V.k06_nps(h, rows)
    assert not k["passed"] and any("개시월" in f for f in k["failures"])


def test_house_classified_as_liquid(example):
    """주택 6억을 사용자산이 아니라 저축·투자자산으로 분류 → 엔진이 주택을 유동성 보충·은퇴자산 재원으로 쓴 경우."""
    h = copy.deepcopy(example)
    house = h.asset("house")
    house.category = "savings_investment"
    house.return_class = "investments"  # 엔진이 오류 없이 돌도록 수익률까지 붙인 '그럴듯한' 잘못된 입력
    sim = simulate(h)
    assert "house_end" in sim.rows[0]  # 엔진이 주택을 금융계좌처럼 굴림
    k = V.k13_house(h, sim.rows, sim.summary)
    assert not k["passed"], k


def test_end_only_liquidity_check_hides_mid_violation(example):
    """2028-06 일회성 1.2억 유출로 중간 24개월 최소 유동성이 깨지고 종료 시점(2041-12)엔 회복.
    종료 시점만 보는 잘못된 판정기가 '모든 월 충족'으로 보고한 경우."""
    sim = simulate(example, {M.parse("2028-06"): 12000})
    assert not all(r["liquidity_ok"] for r in sim.rows) and sim.rows[-1]["liquidity_ok"]
    rows = copy.deepcopy(sim.rows)
    for r in rows:
        r["liquidity_ok"] = rows[-1]["liquidity_ok"]  # 끝만 보고 전 월을 같은 판정으로 채움
    summary = {**sim.summary, "liquidity_ok_all_months": True, "first_violation_month": None}
    assert not V.k10_liquidity(example, rows, summary)["passed"]
    assert not V.k11_goals(example, rows, {"liquidity_ok": True, "goals_met": True}, "end-only")["passed"]


def test_unconfirmed_contribution_leaks_into_cashflow(example):
    """고객 데이터에 누나 분담 40이 needs_confirmation 으로 적혀 있음. 돌봄비 구성(breakdown)은 규칙대로 0 반영하지만,
    현금흐름에 넣는 순부담 경로가 몰래 40을 빼는 잘못된 엔진 (기존 K08 테스트는 breakdown 자체를 망가뜨림)."""
    h = copy.deepcopy(example)
    sib = next(c for c in h.care["contributions"] if c["id"] == "sibling")
    sib["monthly"] = 40
    sc = scenario_from_household(h, "home", duration=36)
    assert breakdown(h, sc, sc.start)["contributions_used"] == 0  # 규칙은 지켜짐
    honest = net_path(h, sc)

    def leaky(m):
        return max(0.0, honest(m) - 40) if sc.in_care(m) else 0.0
    leaky.care_active = sc.in_care
    rows = simulate(h, leaky).rows
    k = V.k08_contributions(h, sc, breakdown, rows)
    assert not k["passed"] and any("순부담" in f for f in k["failures"])


def test_explanation_amount_off_by_one_manwon(cases):
    """AI 설명의 금액이 엔진 금액과 1만원 다른 경우: 임계점 306 → 307, 순부담 110.9 → 111.9."""
    o = outcome(cases["S1"])
    facts = facts_from(o)
    text = template_explanation(o)
    assert check_amounts(text, facts)["ok"]
    for good, bad in (("306만원", "307만원"), ("110.9만원", "111.9만원")):
        assert good in text
        r = check_amounts(text.replace(good, bad), facts)
        assert not r["ok"] and bad.replace("만원", "") in r["unmatched_numbers"], (bad, r)


def test_s8_income_hidden_in_total_after_quit(cases):
    """S8: 부인 급여 칸은 0으로 두고 퇴직 후(2041-12) 월 순수입 합계에 360을 몰래 더한 경우 (현금 잔액도 맞춰 놓음).
    (기존 K15 테스트는 급여 칸 자체에 급여를 넣음)"""
    c = cases["S8"]
    rows = copy.deepcopy(simulate(c.hh, net_path(c.hh, c.care)).rows)
    last = rows[-1]
    last["income_net"] += 360
    last["cash_end"] += 360
    assert last["salary_spouse"] == 0
    assert V.k15_caregiver_quit(c.hh, rows)["passed"]  # 급여 칸만 보면 못 잡음
    k = V.k02_cash_identity(rows)
    assert not k["passed"] and any("순수입" in f for f in k["failures"])
