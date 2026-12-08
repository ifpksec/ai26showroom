"""M5: 조기경보 규칙, 설명 템플릿, 금액 일치 검사, LLM 설명 경로(가짜 클라이언트)."""
import json
from types import SimpleNamespace

import pytest

from kcascade import months as M
from kcascade.alerts import _sev, alerts_for
from kcascade.audit import run_audit
from kcascade.cashflow import simulate
from kcascade.explain import check_amounts, llm_explanation
from kcascade.scenarios import outcome


@pytest.fixture(scope="module")
def audit(example):
    return run_audit(example)


def _rules(case):
    return {(a["rule"], a["month"]) for a in case["alerts"]}


# ---------- 조기경보 ----------

def test_urgency_by_lead_time():
    assert (_sev(0), _sev(12), _sev(13), _sev(36), _sev(37)) == ("high", "high", "medium", "medium", "low")


def test_s5_sibling_stop_alerts(audit, example):
    """S5: 누나 분담이 2028-02(첫 등록금 납부월)부터 끊김 → 2028-02 분담 중단(R5)·돌봄비 급증(R4) 경보.
    기준 2026-11에서 15개월 후 → medium. 순부담 47.6 → 87.6 (+84%)."""
    rules = _rules(audit["cases"]["S5"])
    assert ("R5", "2028-02") in rules and ("R4", "2028-02") in rules
    r5 = next(a for a in audit["cases"]["S5"]["alerts"] if a["rule"] == "R5")
    assert r5["lead_months"] == 15 and r5["urgency"] == "medium"


def _heavy_case(example, contributions=None):
    """임계점 초과 충격: 재가 비급여 +230 → 첫 달 순부담 340.9 > 임계점 306 (36개월)."""
    from kcascade.care import scenario_from_household
    from kcascade.scenarios import Case
    sc = scenario_from_household(example, "home", duration=36, home_uncovered=306.75, contributions=contributions)
    return Case("T", "임계점 초과 시험", "", example, sc)


def test_s1_within_threshold_and_unconfirmed(audit):
    """S1: 순부담 110.9 ≤ 임계점 306 → R4 없음. 미확정 분담 2건은 R6 info."""
    c = audit["cases"]["S1"]
    assert c["goals_met"] is True
    assert not any(a["rule"] == "R4" for a in c["alerts"])
    assert sum(a["rule"] == "R6" and "분담" in a["title"] for a in c["alerts"]) == 2


def test_over_threshold_alert_high(example):
    from kcascade.audit import _audit_one
    case = _heavy_case(example)
    out = outcome(case)
    r = _audit_one(case, out, None, False, None)
    assert out["goals_met"] is False and out["net_burden_first_month"] == pytest.approx(340.8942)
    r4 = [a for a in r["alerts"] if a["rule"] == "R4" and "임계점" in a["cause"]]
    assert len(r4) == 1 and r4[0]["urgency"] == "high" and "임계점 초과" in r4[0]["title"]
    assert "340.9" in r["explanation"]["text"] and "34.9만원 넘습니다" in r["explanation"]["text"]
    assert r["explanation"]["check"]["ok"]


def test_s0_no_care_alerts(audit):
    assert not {r for r, _ in _rules(audit["cases"]["S0"])} & {"R4", "R5", "R6"}


def test_toy_liquidity_and_tuition_alert(toy):
    """장난감 가구 손계산: 2027-02 등록금 600 납부 후 현금 1,073.526 < 1,239.711 → R1·R2, 기준 2026-11에서 3개월 → high."""
    from kcascade.scenarios import Case
    o = outcome(Case("T", "toy", "", toy, None))
    al = alerts_for(toy, None, o, simulate(toy).rows)
    r1 = next(a for a in al if a["rule"] == "R1")
    assert r1["month"] == "2027-02" and r1["lead_months"] == 3 and r1["urgency"] == "high"
    assert any(a["rule"] == "R2" and a["month"] == "2027-02" for a in al)
    assert all(a["afpk_step"].startswith("6단계") for a in al)
    assert all(a["reanalyze_inputs"] for a in al)


# ---------- 설명·금액 일치 ----------

FACTS = {"numbers": {"net": 141.848, "threshold": 108.0, "gap": 3523.4}, "months": ["2041-12"]}


def test_check_amounts_rules():
    assert check_amounts("월 141.8만원으로 임계점 108만원, 부족 3,523만원 (2041-12)", FACTS)["ok"]
    assert check_amounts("월 142만원", FACTS)["ok"]  # 정수로 반올림한 표기
    r = check_amounts("월 150만원", FACTS)
    assert not r["ok"] and r["unmatched_numbers"] == ["150"]
    r = check_amounts("2040-06 위반", FACTS)
    assert not r["ok"] and r["unmatched_months"] == ["2040-06"]
    assert check_amounts("S1과 A4 대안, S6 시나리오", FACTS)["ok"]  # 식별자 속 숫자는 금액 아님
    assert not check_amounts("월 141.85만원", {"numbers": {"x": 141.8}, "months": []})["ok"]


def test_all_templates_pass_and_mention_human_judgment(audit):
    for cid, c in audit["cases"].items():
        assert c["explanation"]["check"]["ok"], (cid, c["explanation"]["check"])
        if cid != "S0":
            assert "사람 판단" in c["explanation"]["text"] and "재무설계사와 고객" in c["explanation"]["text"]
    s1 = audit["cases"]["S1"]["explanation"]["text"]
    assert "110.9" in s1 and "306" in s1 and "넘지 않습니다" in s1
    assert "참고용" in s1 and "은퇴 시점 조정" not in s1  # 이미 충족 → 연기 불필요 대안은 나열 안 함


class FakeClient:
    def __init__(self, text):
        self.text = text
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        assert kw["model"] == "claude-opus-5-5" and "tool_choice" not in kw
        return SimpleNamespace(content=[SimpleNamespace(type="text", text=self.text)], stop_reason="end_turn",
                               model=kw["model"])


def test_llm_explanation_ok_then_cache(monkeypatch, tmp_path):
    good = "첫 달 순부담 월 141.8만원은 임계점 108만원을 넘습니다. 2041-12에 3,523만원 부족합니다."
    r = llm_explanation("S1", FACTS, "템플릿", client=FakeClient(good), cache_dir=tmp_path)
    assert r["source"] == "live" and r["text"] == good and r["check"]["ok"]
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r2 = llm_explanation("S1", FACTS, "템플릿", cache_dir=tmp_path)
    assert r2["source"] == "cache" and r2["display_label"] == "저장된 결과 재생"
    changed = {"numbers": {**FACTS["numbers"], "net": 150.0}, "months": FACTS["months"]}
    r3 = llm_explanation("S1", changed, "템플릿", cache_dir=tmp_path)
    assert r3["source"] == "template"


def test_llm_explanation_with_new_number_rejected(tmp_path):
    bad = "월 141.8만원이고, 누나가 월 45만원을 내면 해결됩니다."
    r = llm_explanation("S1", FACTS, "템플릿 원문", client=FakeClient(bad), cache_dir=tmp_path)
    assert r["source"] == "template" and r["text"] == "템플릿 원문"
    assert r["rejected_llm_text"] == bad and any("불일치" in n for n in r["notes"])
    assert json.loads((tmp_path / "S1.json").read_text(encoding="utf-8"))["text"] == bad  # 캐시엔 남되 재생 시 다시 검사


def test_r4_borderline_when_full_path_ok(example, audit):
    """E04: 첫 달 순부담이 임계점을 넘어도 전체 경로 판정이 충족이면 high 대신 경계선.
    시험 사례: 첫 달 340.9 > 306 이지만 누나 확정·입력 승인 분담 60이 2027-01부터 시작 → 전체 경로 충족."""
    from kcascade import months as M
    from kcascade.audit import _audit_one
    from kcascade.care import Contribution
    case = _heavy_case(example, [Contribution("sibling", "누나", 60, "confirmed", approved=True, start=M.parse("2027-01"))])
    out = outcome(case)
    r = _audit_one(case, out, None, False, None)
    assert out["goals_met"] is True and out["net_burden_first_month"] > out["threshold_same_condition"]
    r4 = [a for a in r["alerts"] if a["rule"] == "R4"]
    assert len(r4) == 1 and r4[0]["urgency"] == "borderline" and "경계선" in r4[0]["title"]
    assert "경계선" in r["explanation"]["text"] and r["explanation"]["check"]["ok"]
    for c in audit["cases"].values():
        for a in c["alerts"]:
            if a["rule"] == "R4" and "임계점" in a["cause"]:
                assert (a["urgency"] == "borderline") == c["goals_met"]
