"""미공개 평가 보고서 재료: 불일치 표·AI 1차 분류가 1회 실행 기록(run_record.json)과 맞고 점수를 바꾸지 않는다."""
import json

import pytest

from kcascade.extraction.holdout import RUN_RECORD
from kcascade.extraction.mismatch import A, B, C

pytestmark = pytest.mark.skipif(not RUN_RECORD.exists(), reason="미공개 1회 실행 기록 없음")


def test_mismatch_counts_match_recorded_metrics():
    from kcascade.extraction.holdout_review import review_rows
    rec = json.loads(RUN_RECORD.read_text(encoding="utf-8"))
    o = rec["evaluation"]["overall"]
    rows = review_rows(rec)
    n = o["n_gold_items"]
    missing = sum(r["dim"] == "missing" for r in rows)
    assert missing == round(n * (1 - o["field_recall"]))
    found = n - missing
    # status 정확도 분모 = 전체 정답 항목 (누락은 status 오답)
    assert sum(r["dim"] == "status" for r in rows) + missing == round(n * (1 - o["status_accuracy"]))
    assert sum(r["dim"] == "period" for r in rows) == round(found * (1 - o["period_accuracy"]))
    assert sum(r["dim"] == "value" for r in rows) == round(o["n_value_scored"] * (1 - o["value_accuracy"]))
    assert all(r["category"] in (A, B, C) for r in rows)  # 미분류 없음


def test_comparison_does_not_change_scores():
    from kcascade.report import OUT
    rec = json.loads(RUN_RECORD.read_text(encoding="utf-8"))
    cmp_ = json.loads((OUT / "holdout_comparison.json").read_text(encoding="utf-8"))
    for d in cmp_["dimensions"]:
        assert d["holdout"] == rec["evaluation"]["overall"][d["key"]]
    assert cmp_["holdout"]["freeze_combined_sha256"] == rec["freeze_combined_sha256"]
    assert cmp_["holdout"]["n_false_confirm"] == 1 and cmp_["holdout"]["n_unconfirmed"] == 16
