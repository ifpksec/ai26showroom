"""M4: 상담 기록·정답 초안·스키마·검증·승인 게이트·평가·LLM 호출부(가짜 클라이언트)."""
import copy
import json
from types import SimpleNamespace

import pytest

from kcascade.extraction import llm
from kcascade.extraction.corpus import (approval_problem, approved_answers, consultation_ids, content_hash,
                                        load_answer, load_consultation)
from kcascade.extraction.evaluate import evaluate
from kcascade.extraction.schema import EXTRACTION_SCHEMA, ITEM_KEYS, to_manwon, to_monthly_manwon
from kcascade.extraction.validate import validate_extraction

FAILURE_CASES = ["금액 미확정", "가족 전체 비용과 본인 부담액 혼동", "월 금액과 연 금액 혼동", "가족 분담액 미확정",
                 "어머니 연금 사용액 미확정", "재무목표의 우선순위 상충", "상담 내용의 변경·모순"]


# ---------- 상담 기록·정답 초안 ----------

def test_consultations_are_fictional_and_8_to_10():
    ids = consultation_ids()
    assert 8 <= len(ids) <= 10
    for c in ids:
        first = load_consultation(c).splitlines()[0]
        assert "가상" in first, c


def test_answers_human_approved_and_used():
    """정답 v4 사본(answers_v4/)과 정답 v5(answers/) 모두 10건 사람 승인 해시 일치 — AI가 승인하지 않는다."""
    from kcascade.extraction.mismatch import V4_DIR
    ids = consultation_ids()
    assert all(approval_problem(load_answer(c, V4_DIR)) is None for c in ids)
    for c in ids:
        a = load_answer(c)
        assert a["review"]["status"] == "approved" and a["review"]["reviewed_by"]
        assert approval_problem(a) is None, c
    used, excluded = approved_answers(ids=ids)
    assert set(used) == set(ids) and excluded == {}


def test_answers_v5_fixes():
    """6차 v5: 최종 (다) 항목 중 원문으로 방향이 정해지는 11개 + 사람 결정 tax_basis 3개(C01·C07 unknown, C03 after_tax)."""
    ans = {c: {it["field"]: it for it in load_answer(c)["items"]} for c in consultation_ids()}
    assert ans["C01"]["mother_pension"]["period"] == "unknown" and ans["C01"]["mother_pension"]["tax_basis"] == "unknown"
    assert ans["C03"]["sibling_contribution"]["agreement"] == "not_agreed"
    assert ans["C03"]["mother_contribution"]["period"] == "unknown" and ans["C03"]["mother_pension"]["tax_basis"] == "after_tax"
    assert {ans["C04"][f]["scope"] for f in ("retirement_age_head", "retirement_age_spouse",
                                              "min_liquidity_preference")} == {"individual"}
    assert ans["C05"]["retirement_age_head"]["scope"] == "individual" and ans["C05"]["reemployment_until_62"]["bound"] == "upper"
    assert ans["C05"]["reemployment_until_62"]["scope"] == "household"  # scope 공백 → (나) 유지, 고치지 않음
    assert ans["C07"]["mother_pension"]["period"] == ans["C07"]["mother_contribution"]["period"] == "unknown"
    assert ans["C07"]["mother_pension"]["tax_basis"] == "unknown"
    assert ans["C09"]["care_cost_client_share"]["cost_basis"] == "after_ltc_benefit"
    assert ans["C06"]["salary_head_net"]["scope"] == "household"  # 고객 가구 소득은 household


def test_answer_drafts_pass_validator():
    """정답 초안 자체도 원문 근거·숫자 규칙을 지켜야 한다 (인용문이 원문에 있고 숫자는 인용문에 있음)."""
    for c in consultation_ids():
        v = validate_extraction(load_answer(c), load_consultation(c))
        assert v["n_errors"] == 0 and v["n_warnings"] == 0, (c, v["items"])


def test_failure_cases_and_s1_s3_info_covered():
    covers = [cv for c in consultation_ids() for cv in load_answer(c)["covers"]]
    for f in FAILURE_CASES:
        assert any(f in cv for cv in covers), f
    fields = {(c, it["field"], it["status"]) for c in consultation_ids() for it in load_answer(c)["items"]}
    assert ("C01", "sibling_contribution", "needs_confirmation") in fields  # "보태준다고는 했다"
    assert ("C01", "mother_pension", "needs_confirmation") in fields       # 어머니 연금 금액 불명확
    assert ("C02", "care_cost_home", "needs_confirmation") in fields       # 월 150 가족전체 vs 본인부담
    assert ("C07", "sibling_contribution", "confirmed") in fields          # S3 분담 확인
    # S5 중단 가능성: 4차 3-2 — 종료 항목이 아니라 현재 40 유지(confirmed) + 미래 변화 가능성 속성
    c08 = {it["field"]: it for it in load_answer("C08")["items"]}
    assert "sibling_contribution_end" not in c08
    assert c08["sibling_contribution"]["value"] == "40" and c08["sibling_contribution"]["status"] == "confirmed"
    assert (c08["sibling_contribution"]["potential_change_from"], c08["sibling_contribution"]["change_type"]) == (
        "내후년", "감액 또는 중단 미정")
    c02 = {it["field"]: it for it in load_answer("C02")["items"]}
    assert c02["care_cost_home"]["scope"] == "unknown" and c02["care_cost_home"]["cost_basis"] == "unknown"
    assert c02["care_cost_home"]["bound"] == "approx"


# ---------- 스키마·환산 ----------

def test_schema_strict():
    """LLM 스키마: 기본 키 + 4차 3-1 속성(LLM이 원문 표기로 채우는 것만). 사람 전용(evidence_verified·input_approved)과
    normalized_*(코드 환산)는 LLM 스키마에 없다."""
    from kcascade.extraction.schema import LLM_ATTRS
    item = EXTRACTION_SCHEMA["properties"]["items"]["items"]
    assert item["additionalProperties"] is False and item["required"] == ITEM_KEYS + LLM_ATTRS
    assert not {"evidence_verified", "input_approved", "note"} & set(item["properties"])
    assert not any(k.startswith("normalized_") for k in item["properties"])
    assert EXTRACTION_SCHEMA["additionalProperties"] is False


def test_unit_normalization_hand_calc():
    """환산은 코드가 한다: 연 480만원 → 월 40, 세전 연봉 8,640만원 → 월 720 (예시 고객 gross와 일치), 2억 → 20,000만원."""
    assert to_monthly_manwon("480", "만원", "annual") == 40
    assert to_monthly_manwon("8,640", "만원", "annual") == 720
    assert to_monthly_manwon("1500000", "원", "monthly") == 150
    assert to_manwon("2", "억원") == 20000
    assert to_monthly_manwon("반", "text", "unknown") is None
    assert to_monthly_manwon("102", "만원", "na") is None


# ---------- 승인 게이트 ----------

def _approve(a: dict, reviewer: str = "검토자A") -> dict:
    a = copy.deepcopy(a)
    a["review"].update(status="approved", reviewed_by=reviewer, approved_sha256=content_hash(a))
    return a


def test_approval_rules():
    a = copy.deepcopy(load_answer("C03"))
    a["review"].update(status="draft", reviewed_by=None, approved_sha256=None)
    assert approval_problem(a).startswith("승인 전")
    ok = _approve(a)
    assert approval_problem(ok) is None
    assert "AI" in approval_problem(_approve(a, "Claude Code"))
    edited = copy.deepcopy(ok)
    edited["items"][0]["status"] = "confirmed"
    assert "바뀜" in approval_problem(edited)


# ---------- 평가 (손계산) ----------

def test_evaluate_hand_calc():
    """C03 정답 3항목 (누나 연 480 미확정 / 어머니 연금 월 52 확정 / 어머니 사용액 미확정).
    예측: 누나를 '월 40·confirmed'로 계산해 냄(숫자 생성), 어머니 연금 정답, 어머니 사용액 누락.
    recall 2/3, value 2/3 (40 = 480/12 환산 일치), status 1/3, period 1/2,
    잘못된 확정률 = 미확정 2건 중 1건 = 1/2, confirmed 낸 2건 중 오확정 1건 = 1/2, 근거 통과 1/2."""
    gold = _approve(load_answer("C03"))
    text = load_consultation("C03")
    g = {it["field"]: it for it in gold["items"]}
    wrong = {**g["sibling_contribution"], "value": "40", "period": "monthly", "status": "confirmed",
             "follow_up_question": ""}
    pred = {"items": [wrong, g["mother_pension"]], "missing_info": []}
    ev = evaluate({"C03": gold}, {"C03": pred}, {"C03": text})
    o = ev["overall"]
    assert o["field_recall"] == pytest.approx(2 / 3)
    assert o["value_accuracy"] == pytest.approx(2 / 3)
    assert o["status_accuracy"] == pytest.approx(1 / 3)
    assert o["period_accuracy"] == pytest.approx(1 / 2)
    assert o["n_gold_unconfirmed"] == 2
    assert o["false_confirmation_rate"] == pytest.approx(1 / 2)
    assert o["false_confirm_share"] == pytest.approx(1 / 2)
    assert o["evidence_valid_rate"] == pytest.approx(1 / 2)
    row = ev["per_consultation"]["C03"]["rows"][0]
    assert any(e.startswith("number_not_in_evidence") for e in row["validation_errors"])


def test_evaluate_perfect_extraction():
    gold = _approve(load_answer("C07"))
    pred = {"items": copy.deepcopy(gold["items"]), "missing_info": []}
    o = evaluate({"C07": gold}, {"C07": pred}, {"C07": load_consultation("C07")})["overall"]
    assert o["value_accuracy"] == o["status_accuracy"] == o["field_recall"] == 1.0
    assert o["false_confirmation_rate"] == 0.0


def test_evaluate_skips_missing_extraction():
    gold = _approve(load_answer("C01"))
    ev = evaluate({"C01": gold}, {}, {"C01": load_consultation("C01")})
    assert ev["n_evaluated"] == 0 and ev["overall"] is None and "C01" in ev["skipped"]


# ---------- LLM 호출부 (네트워크 없이 가짜 클라이언트) ----------

class FakeClient:
    def __init__(self, payload: dict | None, stop_reason: str = "end_turn"):
        self.payload, self.stop_reason, self.calls = payload, stop_reason, []
        self.beta = SimpleNamespace(messages=SimpleNamespace(create=self._create))

    def _create(self, **kw):
        self.calls.append(kw)
        content = [SimpleNamespace(type="text", text=json.dumps(self.payload, ensure_ascii=False))] \
            if self.payload is not None else []
        return SimpleNamespace(content=content, stop_reason=self.stop_reason, model=kw["model"], _request_id="req_test")


def test_request_shape():
    req = llm.build_request("C01", "원문")
    assert req["model"] == "claude-opus-5-5"
    assert req["output_config"]["format"] == {"type": "json_schema", "schema": EXTRACTION_SCHEMA}
    assert "tool_choice" not in req and "thinking" not in req  # Opus 5.5: 강제 tool_choice 400, thinking 항상 on
    assert req["fallbacks"] == "default" and req["betas"] == [llm.FALLBACK_BETA]
    assert "계산하거나 바꾸지 않는다" in req["system"]


def test_no_key_no_cache(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    r = llm.extract("C01", load_consultation("C01"), cache_dir=tmp_path)
    assert r["source"] == "none" and r["extraction"] is None and r["display_label"] == llm.NONE_LABEL


def test_live_writes_cache_then_replay(monkeypatch, tmp_path):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test-DO-NOT-STORE")
    text = load_consultation("C07")
    payload = {"items": load_answer("C07")["items"], "missing_info": []}
    fake = FakeClient(payload)
    r = llm.extract("C07", text, client=fake, cache_dir=tmp_path)
    assert r["source"] == "live" and r["display_label"] == "실시간 AI 추출"
    raw = (tmp_path / "C07.json").read_text(encoding="utf-8")
    assert "sk-test-DO-NOT-STORE" not in raw
    meta = json.loads(raw)["meta"]
    assert meta["live_api_call"] is True and meta["text_sha256"] == llm.text_hash(text)

    monkeypatch.delenv("ANTHROPIC_API_KEY")
    replay = llm.extract("C07", text, cache_dir=tmp_path)
    assert replay["source"] == "cache" and replay["display_label"] == "저장된 결과 재생"
    assert replay["extraction"] == payload


def test_stale_or_handwritten_cache_rejected(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    text = load_consultation("C07")
    llm.extract("C07", text, client=FakeClient({"items": [], "missing_info": []}), cache_dir=tmp_path)
    assert llm.extract("C07", text + "\n추가 문장", cache_dir=tmp_path)["source"] == "none"
    (tmp_path / "C01.json").write_text(json.dumps({"extraction": {"items": []}, "meta": {}}), encoding="utf-8")
    r = llm.extract("C01", load_consultation("C01"), cache_dir=tmp_path)
    assert r["source"] == "none" and any("실제 API 호출 결과가 아님" in n for n in r["notes"])


def test_refusal_falls_back_to_cache(monkeypatch, tmp_path):
    text = load_consultation("C07")
    llm.extract("C07", text, client=FakeClient({"items": [], "missing_info": []}), cache_dir=tmp_path)
    r = llm.extract("C07", text, client=FakeClient(None, stop_reason="refusal"), cache_dir=tmp_path)
    assert r["source"] == "cache"
    assert any("실시간 호출 실패" in n for n in r["notes"])


def test_answers_v4_attributes_and_normalization():
    """4차 3-2 정답지: 상담별 수정이 반영되고, 시점 표현은 상담일 기준 코드 환산, 모든 정답은 draft·입력 미승인."""
    from kcascade.extraction.corpus import consult_month
    from kcascade.extraction.schema import normalized_times
    ans = {c: {it["field"]: it for it in load_answer(c)["items"]} for c in consultation_ids()}
    assert ans["C01"]["mortgage_remaining_term"]["value"] == "7년 반" and ans["C01"]["mortgage_remaining_term"]["status"] == "confirmed"
    assert ans["C02"]["child_university_planned_entry_year"]["status"] == "confirmed"
    assert ans["C02"]["child_university_entry_year"]["status"] == "needs_confirmation"
    assert ans["C03"]["sibling_contribution"]["bound"] == "upper"
    assert (ans["C04"]["goal_priority_head"]["scope"], ans["C04"]["goal_priority_spouse"]["scope"]) == ("individual", "individual")
    assert (ans["C04"]["goal_priority"]["scope"], ans["C04"]["goal_priority"]["status"]) == ("household", "needs_confirmation")
    assert ans["C05"]["retirement_age_head"]["status"] == "confirmed" and ans["C05"]["retirement_age_head"]["value"] == "60"
    assert ans["C05"]["reemployment_until_62"]["status"] == "needs_confirmation"
    assert ans["C05"]["sibling_contribution"]["agreement"] == "not_agreed"
    assert ans["C07"]["sibling_contribution"]["agreement"] == "agreed"
    assert normalized_times(ans["C07"]["sibling_contribution"], consult_month("C07"))["normalized_effective_start"] == "2026-11"
    assert normalized_times(ans["C08"]["sibling_contribution"], consult_month("C08"))["normalized_potential_change_from"] == "2028"
    assert ans["C09"]["care_cost_home"]["bound"] == "lower" and ans["C09"]["care_cost_facility"]["evidence_verified"] is False
    assert {ans["C10"][f]["scope"] for f in ("care_mode_preference_mother", "care_mode_preference_head",
                                              "care_safety_concern_spouse")} == {"individual"}
    assert ans["C10"]["care_mode"]["status"] == "needs_confirmation"
    assert normalized_times(ans["C10"]["care_start"], consult_month("C10"))["normalized_effective_start"] == "2026-11"
    for c in consultation_ids():
        a = load_answer(c)
        assert approval_problem(a) is None  # 사람 승인 (내용 해시 일치)
        assert not any(it["input_approved"] or it["evidence_verified"] for it in a["items"])
        assert validate_extraction(a, load_consultation(c))["n_errors"] == 0


def test_attribute_accuracy_uses_normalized_times():
    """C08 정답 potential_change_from '내후년'(→ 2028)과 예측 '2028년'(→ 2028)은 같은 값. bound를 틀리면 그 속성만 0.
    7차: 정답이 비어 있는 속성(agreement)은 채점하지 않는다(None)."""
    gold = _approve(load_answer("C08"))
    gold["items"][0] = {**gold["items"][0], "bound": "exact"}
    text = load_consultation("C08")
    g = gold["items"][0]
    pred_item = {**g, "potential_change_from": "2028년", "bound": "approx", "agreement": "unknown"}
    ev = evaluate({"C08": gold}, {"C08": {"items": [pred_item], "missing_info": []}}, {"C08": text})
    acc = ev["overall"]["attribute_accuracy"]
    assert acc["potential_change_from"] == 1 and acc["change_type"] == 1
    assert acc["bound"] == 0 and acc["agreement"] is None
    row = ev["per_consultation"]["C08"]["rows"][0]
    assert row["attrs"]["potential_change_from"] == ("2028", "2028")
    # 다만 '2028년'은 원문에 없는 환산 표기 → 근거 검증에서는 오류 (LLM은 환산하지 않는다)
    assert any(e.startswith("attr_not_in_evidence") for e in row["validation_errors"])


# ---------- 5차 1: 정답지 v4 ----------

def test_c03_annual_upper_limit_not_monthly():
    """C03 '일 년에 480만 원까지' = 연 단위 상한 → 엔진 매핑에서 월 분담액으로 들어가지 않는다 (월 480으로 읽으면 실패)."""
    from kcascade.extraction.mapping import contribution_input
    it = {x["field"]: x for x in load_answer("C03")["items"]}["sibling_contribution"]
    assert (it["period"], it["bound"]) == ("annual", "upper")
    m = contribution_input(it)
    assert m["monthly"] is None and m["annual_upper_limit"] == 480 and not m["engine_usable"]
    misread = contribution_input({**it, "period": "monthly", "bound": None, "input_approved": True})
    assert misread["monthly"] == 480  # 이렇게 읽으면 월 480 — 정답 속성(annual·upper)이 이를 막는다
    exact = contribution_input({**it, "bound": "exact", "input_approved": True})
    assert exact["monthly"] == 40  # 연 480이 확정 금액이었다면 월 40 (코드 환산)


def test_c01_term_matches_customer_mortgage(example):
    """C01 '7년 반' → 코드 환산 90개월 = 고객 데이터 주담대 잔여 90개월, 월 원리금 157.34."""
    from kcascade.extraction.mapping import term_months
    it = {x["field"]: x for x in load_answer("C01")["items"]}["mortgage_remaining_term"]
    assert term_months(it["value"]) == 90
    d = example.debts[0]
    assert d.remaining_months == 90
    from kcascade.cashflow import simulate
    assert simulate(example).rows[0]["debt_payment"] == pytest.approx(157.34, abs=0.005)


def test_v4_conflicting_definition_and_attrs():
    """conflicting은 같은 사람의 앞뒤 모순만. 서로 다른 사람의 선호 차이(C04 가구 우선순위, C10 최종 돌봄 방식)는
    needs_confirmation + not_agreed + stakeholder_disagreement. C10 가구주 선호는 tentative, 배우자는 안전 우려 필드."""
    ans = {c: {it["field"]: it for it in load_answer(c)["items"]} for c in consultation_ids()}
    assert not any(it["status"] == "conflicting" for c in ans for it in ans[c].values())
    g = ans["C04"]["goal_priority"]
    assert (g["status"], g["agreement"], g["stakeholder_disagreement"]) == ("needs_confirmation", "not_agreed", True)
    assert ans["C10"]["care_mode"]["stakeholder_disagreement"] is True
    assert ans["C10"]["care_mode_preference_head"]["certainty"] == "tentative"
    assert "care_mode_preference_spouse" not in ans["C10"]
    sc = ans["C10"]["care_safety_concern_spouse"]
    assert sc["status"] == "confirmed" and "밤에 혼자 계시다가 넘어지신 적이 있어서 안전도 걱정이에요" in sc["evidence"][0]
    h = ans["C09"]["care_cost_home"]
    assert (h["bound"], h["bound_inclusive"]) == ("lower", False)
    assert ans["C09"]["care_cost_facility"]["evidence_verified"] is False
    from kcascade.extraction.mapping import contribution_input
    assert contribution_input({**h, "input_approved": True})["monthly"] is None  # '>140'을 140으로 쓰지 않음

