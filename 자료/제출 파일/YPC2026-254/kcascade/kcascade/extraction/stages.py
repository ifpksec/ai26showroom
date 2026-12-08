"""M4 지표 3단계 (6차 3): ① 원래(정답 v4, 채점 그대로) ② 보정(채점 기준 보정) ③ 최종(정답 v5 + 보정 채점).

캐시(cache/extractions/)를 다시 채점만 한다 — API 호출 없음. 동결 파일(evaluate.py 등)은 호출만 하고 고치지 않는다.
③은 v5 정답의 사람 승인 여부와 무관하게 계산하되, 승인이 안 된 상담이 있으면 '승인 대기'로 표시한다.
"""
from __future__ import annotations

import json

from .corpus import ANSWER_DIR, approval_problem, consultation_ids, load_answer, load_consultation
from .evaluate import evaluate
from .mismatch import CACHE, V4_DIR, adjusted_metrics

METRICS = (("field_recall", "항목 회수율"), ("value_accuracy", "값 정확도"), ("status_accuracy", "status 정확도"),
           ("period_accuracy", "월/연 정확도"), ("tax_basis_accuracy", "세전/세후 정확도"),
           ("scope_accuracy", "범위(scope) 정확도"), ("bound", "경계(bound) 정확도"),
           ("evidence_valid_rate", "원문 근거 통과율"), ("false_confirmation_rate", "잘못된 확정률"))


def _get(overall: dict, key: str):
    return overall["attribute_accuracy"]["bound"] if key == "bound" else overall[key]


def _with_adjusted(overall: dict, adj: dict) -> dict:
    """보정 채점: value_accuracy·bound만 보정값으로 바꾸고 나머지는 그대로."""
    return {k: (adj[k]["adjusted"] if k in adj else _get(overall, k)) for k, _ in METRICS}


def eval_report(answer_dir) -> dict:
    """정답 폴더(answers_v4/ 또는 answers/) 전체로 캐시를 현재 평가기로 다시 채점. 승인 여부는 따로 기록."""
    ids = consultation_ids()
    texts = {c: load_consultation(c) for c in ids}
    gold = {c: load_answer(c, answer_dir) for c in ids}
    preds = {c: json.loads((CACHE / f"{c}.json").read_text(encoding="utf-8"))["extraction"] for c in ids}
    return {"evaluation": evaluate(gold, preds, texts),
            "approval": {c: approval_problem(gold[c]) for c in ids}}


def v5_report() -> dict:
    return eval_report(ANSWER_DIR)


def stages(report: dict | None = None) -> dict:
    """①은 정답 v4를 현재 평가기(7차 보완)로 다시 채점한다. outputs/m4_extraction_report.json은 1차 평가기 기록으로 남긴다."""
    v4 = eval_report(V4_DIR)
    o1 = v4["evaluation"]["overall"]
    adj1 = adjusted_metrics(v4)
    v5 = v5_report()
    o3 = v5["evaluation"]["overall"]
    adj3 = adjusted_metrics(v5)
    pending = sorted(c for c, why in v5["approval"].items() if why)
    rows = []
    s2, s3 = _with_adjusted(o1, adj1), _with_adjusted(o3, adj3)
    for k, label in METRICS:
        rows.append({"key": k, "label": label, "original": _get(o1, k), "adjusted": s2[k], "final": s3[k],
                     "adjusted_applied": k in adj1})
    return {"rows": rows, "pending_approval": pending, "final_status": "승인 대기" if pending else "승인 완료",
            "n_items_v4": o1["n_gold_items"], "n_items_v5": o3["n_gold_items"],
            "n_unconfirmed_v4": o1["n_gold_unconfirmed"], "n_unconfirmed_v5": o3["n_gold_unconfirmed"],
            "attribute_counts_v4": o1["attribute_counts"], "attribute_counts_v5": o3["attribute_counts"],
            "evaluator": "7차 보완 (근거 겹침 1:1 짝짓기, 정답 null 차원·요약 표현 값 미채점)",
            "adjusted_n": {"v4": {k: v.get("adjusted_n") for k, v in adj1.items()},
                           "v5": {k: v.get("adjusted_n") for k, v in adj3.items()}}}
