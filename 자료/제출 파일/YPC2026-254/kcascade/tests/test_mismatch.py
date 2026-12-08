"""M4 불일치 검토 — 보정 규칙과 분류 (원래 지표·정답은 읽기만)."""
import json

import pytest

from kcascade.extraction.mismatch import A, B, C, REPORT, adjusted_metrics, bound_adjusted, review_rows, text_contains


def test_text_contains_rule():
    assert text_contains("등록금", "애 등록금이 제일 먼저")
    assert text_contains("다음 달", "다음 달부터")
    assert not text_contains("560", "560")          # 숫자는 보정 대상 아님
    assert not text_contains("", "몇십")
    assert not text_contains("노후", "등록금")


def test_bound_rule():
    assert bound_adjusted(None, "12,000") == "exact"
    assert bound_adjusted(None, "7년 반") is None    # 텍스트 값은 그대로
    assert bound_adjusted("upper", "480") == "upper"


@pytest.mark.skipif(not REPORT.exists(), reason="실제 추출 리포트 없음")
def test_review_on_real_report():
    rep = json.loads(REPORT.read_text(encoding="utf-8"))
    rows = review_rows(rep)
    assert rows and all(r["category"] in (A, B, C) for r in rows)  # 미분류 없음
    adj = adjusted_metrics(rep)
    assert adj["value_accuracy"]["original"] == rep["evaluation"]["overall"]["value_accuracy"]  # 원래 지표 그대로
    assert adj["value_accuracy"]["adjusted"] >= adj["value_accuracy"]["original"]


@pytest.mark.skipif(not REPORT.exists(), reason="실제 추출 리포트 없음")
def test_human_final_classification_and_stages():
    """6차: 사람 최종 분류 집계와 지표 3단계. ①은 원래 리포트 그대로, ③은 사람 승인된 정답 v5 재채점."""
    from collections import Counter

    from kcascade.extraction.mismatch import final_classification
    from kcascade.extraction.stages import stages
    rep = json.loads(REPORT.read_text(encoding="utf-8"))
    fin = final_classification(review_rows(rep))
    assert len(fin) == 89
    assert Counter(r["final"] for r in fin) == {A: 26, B: 49, C: 14}
    assert [r["no"] for r in fin if r["changed"]] == [9, 48, 49, 52, 53, 66, 67]
    assert sum(r["reviewed"] for r in fin) == 14
    st = stages(rep)
    o = rep["evaluation"]["overall"]
    rows = {r["key"]: r for r in st["rows"]}
    assert rows["value_accuracy"]["original"] == o["value_accuracy"]
    assert rows["false_confirmation_rate"]["final"] == 0
    assert st["final_status"] == "승인 완료" and st["pending_approval"] == []
    assert rows["tax_basis_accuracy"]["final"] > rows["tax_basis_accuracy"]["original"]  # 사람 결정 tax_basis 반영
    assert rows["period_accuracy"]["final"] > rows["period_accuracy"]["original"]  # v5 period 수정 반영
