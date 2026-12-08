"""의도적 오류유발 테스트 — 일부러 틀린 '추출 결과'를 넣어 검증기·평가기가 잡는지 확인.
(실제 개발 오류는 logs/dev_errors.md, AI 결과 검증은 logs/ai_verification.md 에 따로 기록)
"""
import copy

from kcascade.extraction.corpus import content_hash, load_answer, load_consultation
from kcascade.extraction.evaluate import evaluate
from kcascade.extraction.validate import validate_extraction


def _item(**kw):
    base = {"field": "sibling_contribution", "value": "", "unit": "만원", "period": "unknown", "tax_basis": "na",
            "scope": "sibling", "evidence": [], "status": "needs_confirmation", "follow_up_question": "확인 필요"}
    base.update(kw)
    return base


def _errors(cid, item):
    v = validate_extraction({"items": [item], "missing_info": []}, load_consultation(cid))
    return v["items"][0]["errors"], v["items"][0]["warnings"]


def _approved(cid):
    a = copy.deepcopy(load_answer(cid))
    a["review"].update(status="approved", reviewed_by="검토자A", approved_sha256=content_hash(a))
    return a


def test_annual_converted_to_monthly_is_caught():
    """C03 '일 년에 480만 원' → LLM이 월 40으로 환산해 내면 숫자 생성 위반."""
    e, _ = _errors("C03", _item(value="40", period="monthly", evidence=["일 년에 480만 원까지는 보탤 수 있대요"]))
    assert any(x.startswith("number_not_in_evidence") for x in e)


def test_fabricated_quote_is_caught():
    """원문에 없는 인용문("확정했어요")을 근거로 지어낸 경우."""
    e, _ = _errors("C01", _item(value="40", period="monthly", status="confirmed",
                                evidence=["누나가 매달 40만 원 보내기로 확정했어요"]))
    assert any(x.startswith("evidence_not_in_text") for x in e)


def test_paraphrase_rejected_but_whitespace_tolerated():
    """인용문을 바꿔 쓴(의역) 경우는 거부, 공백·줄바꿈 차이만 있으면 허용."""
    e, _ = _errors("C07", _item(value="40", period="monthly", evidence=["누나가 매달 40만 원 보내기로 함"]))
    assert any(x.startswith("evidence_not_in_text") for x in e)
    ok, _ = _errors("C07", _item(value="40", period="monthly",
                                 evidence=["누나가  다음 달부터\n매달 40만 원씩 보내기로 했고"]))
    assert ok == []


def test_hedged_promise_marked_confirmed_is_flagged_and_counted():
    """C01 '보태준다고는 했어요' 를 confirmed로 올림 → 경고 + 잘못된 확정률에 반영."""
    quote = "누나가 보태준다고는 했어요. 근데 얼마를 줄지는 아직 얘기 안 해봤어요."
    bad = _item(status="confirmed", evidence=[quote], follow_up_question="")
    e, w = _errors("C01", bad)
    assert e == [] and any(x.startswith("hedged_confirmed") for x in w)
    gold = _approved("C01")
    pred = {"items": [bad], "missing_info": []}
    o = evaluate({"C01": gold}, {"C01": pred}, {"C01": load_consultation("C01")})["overall"]
    assert o["false_confirmation_rate"] > 0


def test_family_total_taken_as_client_share():
    """C02 '한 달에 150' (범위 불명)을 고객 본인부담으로 확정 → 범위 오류 + 오확정."""
    gold = _approved("C02")
    g = {it["field"]: it for it in gold["items"]}["care_cost_home"]
    bad = {**g, "scope": "client_share", "status": "confirmed", "follow_up_question": ""}
    ev = evaluate({"C02": gold}, {"C02": {"items": [bad], "missing_info": []}}, {"C02": load_consultation("C02")})
    row = next(r for r in ev["per_consultation"]["C02"]["rows"] if r["field"] == "care_cost_home")
    assert row["scope_ok"] is False and row["false_confirm"] is True


def test_relative_year_converted_is_caught():
    """C08 '내후년' 을 2028로 바꿔 내면 숫자 생성 위반."""
    e, _ = _errors("C08", _item(field="sibling_contribution_end", value="2028", unit="년", period="na",
                                evidence=["누나네 둘째가 내후년에 대학에 들어가요."]))
    assert any(x.startswith("number_not_in_evidence") for x in e)


def test_computed_client_share_is_caught():
    """C09 고객 순부담을 102 − 40 − 30 = 32 로 계산해 내면 숫자 생성 위반 (순부담은 엔진이 계산)."""
    e, _ = _errors("C09", _item(field="care_cost_client_share", value="32", period="monthly", scope="client_share",
                                evidence=["누나네랑 어머니 연금에서 나오는 걸 빼면 저희 몫은 그것보다 적겠죠"]))
    assert any(x.startswith("number_not_in_evidence") for x in e)


def test_text_value_not_in_quote_is_caught():
    """텍스트 값("절반 이상")이 인용문에 없는 경우."""
    e, _ = _errors("C02", _item(value="절반 이상", unit="text",
                                evidence=["남편은 누나가 반은 내줄 거라고 하던데, 저는 잘 모르겠어요."]))
    assert any(x.startswith("text_not_in_evidence") for x in e)


def test_schema_violations_are_caught():
    """스키마에 없는 항목명·status 값을 낸 경우."""
    e, _ = _errors("C01", _item(field="sister_money", status="probably",
                                evidence=["누나가 보태준다고는 했어요."]))
    assert any("field=" in x for x in e) and any("status=" in x for x in e)


def test_missing_evidence_is_caught():
    """원문 근거 없이 값을 확정한 경우."""
    e, _ = _errors("C06", _item(field="cash_assets", value="3,600", period="na", scope="household",
                                status="confirmed", evidence=[]))
    assert "evidence_missing" in e
