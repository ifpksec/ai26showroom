"""7차 평가기 보완: other 1:1 근거 짝짓기, 겹침 0 → 누락, 정답 null 차원 미채점, 요약 표현 값 값 채점 제외."""
from kcascade.extraction.evaluate import compare, evidence_overlap, is_summary_value, lcs_len, summarize

TEXT = """# H99 — ※ 가상 상담 기록 (테스트용)
- 일시: 2026-11-02 / 참석: 플래너, 가구주
가구주: 차 할부가 매달 35만 원 나가요.
가구주: 어머니 보험료는 제가 연 120만 원 내고 있어요.
가구주: 동생은 아직 한 푼도 못 보탠대요.
가구주: 회사 대출 이자는 월 12만 원이에요.
"""
S1 = "차 할부가 매달 35만 원 나가요."
S2 = "어머니 보험료는 제가 연 120만 원 내고 있어요."
S3 = "동생은 아직 한 푼도 못 보탠대요."
S4 = "회사 대출 이자는 월 12만 원이에요."


def gold(value, period, ev, status="confirmed", **kw):
    """간단 양식 정답: 항목·값·월/연·확정 여부·근거만 (tax_basis·scope·unit·속성 없음)."""
    return {"field": "other", "value": value, "period": period, "status": status, "evidence": [ev], **kw}


def pred(value, unit, period, ev, status="confirmed"):
    return {"field": "other", "value": value, "unit": unit, "period": period, "tax_basis": "na", "scope": "household",
            "evidence": [ev], "status": status, "follow_up_question": "", "bound": "exact"}


def test_lcs_and_overlap():
    assert lcs_len("abcdef", "zcdez") == 3
    assert evidence_overlap({"evidence": [S1]}, {"evidence": ["가구주: " + S1]}) == 1.0
    assert evidence_overlap({"evidence": [S1]}, {"evidence": [S3]}) < 0.3


def test_other_three_pairs_one_to_one_by_evidence():
    g = {"items": [gold("35", "monthly", S1), gold("120", "annual", S2), gold("미수령", "na", S3, "needs_confirmation")]}
    # 예측 순서를 뒤섞어도 근거로 짝지어진다
    p = {"items": [pred("120", "만원", "annual", S2), pred("0", "만원", "na", S3, "needs_confirmation"),
                   pred("35", "만원", "monthly", S1)]}
    r = compare(g, p, TEXT)
    rows = r["rows"]
    assert all(x["found"] for x in rows)
    assert [x["pred_value"] for x in rows] == ["35", "120", "0"]  # 1:1, 근거 기준
    assert rows[0]["value_ok"] and rows[1]["value_ok"]
    assert r["extra_fields"] == []


def test_one_prediction_not_used_twice_and_zero_overlap_is_missing():
    g = {"items": [gold("35", "monthly", S1), gold("12", "monthly", S4)]}
    p = {"items": [pred("35", "만원", "monthly", S1), pred("120", "만원", "annual", S2)]}
    rows = compare(g, p, TEXT)["rows"]
    assert rows[0]["found"] and rows[0]["pred_value"] == "35"
    # S4와 S2는 겹침이 일부 있을 수 있으나, 0이 아니면 짝이 되고 값이 틀린다 — 0이면 누락
    ov = evidence_overlap(g["items"][1], p["items"][1])
    assert rows[1]["found"] == (ov > 0)
    g2 = {"items": [gold("12", "monthly", "월급통장")]}
    p2 = {"items": [pred("35", "만원", "monthly", S1), pred("0", "만원", "na", S3)]}
    assert evidence_overlap(g2["items"][0], p2["items"][0]) == 0 and evidence_overlap(g2["items"][0], p2["items"][1]) == 0
    assert compare(g2, p2, TEXT)["rows"][0]["found"] is False


def test_null_dimensions_not_scored():
    g = {"items": [gold("35", "monthly", S1), gold("120", "annual", S2)]}
    p = {"items": [pred("35", "만원", "monthly", S1), pred("120", "만원", "annual", S2)]}
    r = compare(g, p, TEXT)
    assert all(x["tax_basis_ok"] is None and x["scope_ok"] is None for x in r["rows"])
    s = summarize(r["rows"], [r["validation"]])
    assert s["tax_basis_accuracy"] is None and s["scope_accuracy"] is None   # 분모 0 → 미평가
    assert s["attribute_counts"]["bound"] == 0 and s["attribute_accuracy"]["bound"] is None  # 예측 exact지만 정답 없음
    assert s["value_accuracy"] == 1.0  # unit 미기재 → 예측 unit으로 해석해 값 비교
    g["items"][0]["tax_basis"] = "after_tax"  # 정답에 적으면 채점
    s2 = summarize(compare(g, p, TEXT)["rows"], [r["validation"]])
    assert s2["tax_basis_accuracy"] == 0.0


def test_summary_value_excluded_from_value_denominator_only():
    g_sum = gold("미수령", "na", S3, "needs_confirmation")
    assert is_summary_value(g_sum)
    assert not is_summary_value(gold("35", "monthly", S1))            # 숫자
    assert not is_summary_value(gold("한 푼도", "na", S3))             # 원문에 그대로 있는 텍스트
    g = {"items": [gold("35", "monthly", S1), g_sum]}
    p = {"items": [pred("35", "만원", "monthly", S1), pred("없음", "text", "na", S3, "needs_confirmation")]}
    r = compare(g, p, TEXT)
    s = summarize(r["rows"], [r["validation"]])
    assert s["n_value_scored"] == 1 and s["value_accuracy"] == 1.0   # 요약 표현 값은 분모에서 빠짐
    assert s["field_recall"] == 1.0 and s["status_accuracy"] == 1.0   # 짝짓기·status는 그대로 채점
    assert s["period_accuracy"] == 1.0


def test_single_field_keeps_previous_behaviour():
    """field별 정답·예측이 하나씩이면 근거 겹침과 무관하게 기존처럼 짝짓는다."""
    g = {"items": [{**gold("35", "monthly", S1), "field": "sibling_contribution"}]}
    p = {"items": [{**pred("35", "만원", "monthly", S3), "field": "sibling_contribution"}]}
    assert compare(g, p, TEXT)["rows"][0]["found"]
