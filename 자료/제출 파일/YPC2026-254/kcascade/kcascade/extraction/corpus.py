"""가상 상담 기록과 사람 정답(answer key) 로딩, 승인 규칙.

정답 JSON은 AI(Claude Code)가 초안을 쓰므로 review.status = "draft"로 시작한다.
평가에는 사람이 승인한 정답만 쓴다 — AI가 낸 문제를 AI가 채점하는 순환을 막기 위해.

승인 조건 (모두 충족):
  - review.status == "approved"
  - review.reviewed_by 가 비어 있지 않고 AI 이름이 아님
  - review.approved_sha256 == 현재 items·missing_info 내용의 해시 (승인 뒤 내용이 바뀌면 승인 무효)
승인은 scripts/approve_answer.py 로 사람이 터미널에서 직접 한다 (대화형 확인 필요).
"""
from __future__ import annotations

import hashlib
import json
import re
from pathlib import Path

from ..model import ROOT

CONSULT_DIR = ROOT / "data" / "consultations"
ANSWER_DIR = CONSULT_DIR / "answers"
AI_NAMES = ("claude", "gpt", "llm", "ai 초안", "ai초안")


def consultation_ids(directory: Path = CONSULT_DIR) -> list[str]:
    return sorted(p.stem for p in directory.glob("C*.md"))


def load_consultation(cid: str, directory: Path = CONSULT_DIR) -> str:
    return (directory / f"{cid}.md").read_text(encoding="utf-8")


def consult_month(cid: str, directory: Path = CONSULT_DIR) -> str:
    """상담 기록 머리말의 '일시: YYYY-MM-DD' → 'YYYY-MM' (시점 표현 환산 기준)."""
    m = re.search(r"일시:\s*(\d{4})-(\d{2})-\d{2}", load_consultation(cid, directory))
    if not m:
        raise ValueError(f"{cid}: 상담 일시 없음")
    return f"{m.group(1)}-{m.group(2)}"


def load_answer(cid: str, directory: Path = ANSWER_DIR) -> dict | None:
    p = directory / f"{cid}.json"
    return json.loads(p.read_text(encoding="utf-8")) if p.exists() else None


def content_hash(answer: dict) -> str:
    """승인 대상 내용(items, missing_info)의 정규화 해시."""
    payload = {"items": answer.get("items", []), "missing_info": answer.get("missing_info", [])}
    return hashlib.sha256(json.dumps(payload, ensure_ascii=False, sort_keys=True).encode("utf-8")).hexdigest()


def approval_problem(answer: dict | None) -> str | None:
    """평가에 쓸 수 없는 이유. 쓸 수 있으면 None."""
    if answer is None:
        return "정답 파일 없음"
    rv = answer.get("review", {})
    if rv.get("status") != "approved":
        return f"승인 전 (review.status={rv.get('status')!r}) — draft, 사람 검토 필요"
    who = (rv.get("reviewed_by") or "").strip()
    if not who:
        return "reviewed_by 없음"
    if any(n in who.lower() for n in AI_NAMES):
        return f"검토자가 AI로 보임 ({who!r}) — 사람 승인만 인정"
    if rv.get("approved_sha256") != content_hash(answer):
        return "승인 후 정답 내용이 바뀜 (approved_sha256 불일치) — 재승인 필요"
    return None


def approved_answers(directory: Path = ANSWER_DIR, ids: list[str] | None = None) -> tuple[dict, dict]:
    """(평가에 쓸 정답, 제외 사유)."""
    ok, excluded = {}, {}
    for cid in ids or consultation_ids():
        a = load_answer(cid, directory)
        why = approval_problem(a)
        if why is None:
            ok[cid] = a
        else:
            excluded[cid] = why
    return ok, excluded
