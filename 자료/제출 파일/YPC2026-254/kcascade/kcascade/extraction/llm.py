"""LLM 상담정보 추출 — 실시간 호출 또는 저장된 결과(cache/) 재생.

- 환경변수 ANTHROPIC_API_KEY 가 있으면 Claude API 호출 (구조화 출력 output_config.format = EXTRACTION_SCHEMA).
- 키가 없거나 호출이 실패하면 cache/extractions/<id>.json 을 재생하고 "저장된 결과 재생"으로 표시.
- 캐시는 실제 API 호출 결과만 저장한다 (사람·AI가 손으로 쓴 결과를 캐시에 넣지 않음).
  캐시를 만든 상담 원문 해시가 지금 원문과 다르면 재생하지 않는다.
- API 키는 어디에도 저장하지 않는다.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
from pathlib import Path

from ..model import ROOT
from .schema import EXTRACTION_SCHEMA

MODEL = "claude-opus-5-5"
EFFORT = "high"
MAX_TOKENS = 16000
FALLBACK_BETA = "server-side-fallback-2026-07-01"  # 안전 분류기 거절 시 서버가 대체 모델로 재실행
PROMPT_VERSION = "m4-v3"  # 5차 1: conflicting 정의, certainty
CACHE_DIR = ROOT / "cache" / "extractions"

LIVE_LABEL = "실시간 AI 추출"
CACHE_LABEL = "저장된 결과 재생"
NONE_LABEL = "추출 결과 없음"

SYSTEM_PROMPT = """당신은 한국 재무설계(AFPK) 상담 기록에서 고객 정보를 구조화하는 보조자다. 결과는 재무설계사가 검토한 뒤에만 계산에 쓰인다.

규칙:
1. 숫자를 계산하거나 바꾸지 않는다. 값(value)은 상담 원문에 적힌 표기 그대로 옮긴다 (예: "일 년에 480만 원" → value "480", unit "만원", period "annual"). 월 환산·합계·차감은 하지 않는다. "내후년", "반", "이번 달" 같은 표현도 연도·금액으로 바꾸지 말고 그대로 적는다.
2. evidence에는 근거가 된 문장을 원문에서 글자 그대로 복사한다. 요약하거나 고쳐 쓰지 않는다. 상충하면 양쪽 문장을 모두 넣는다.
3. status:
   - confirmed: 고객이 단정적으로 말한 사실 (금액·합의가 분명함)
   - needs_confirmation: 금액·조건이 미정이거나 유보 표현("보태준다고는 했다", "아직", "상의해 봐야", "정도", "대충")이 있음, 또는 전해 들은 말
   - conflicting: 같은 사람이 같은 상담 안에서 앞뒤로 모순되게 말함 (번복). 서로 다른 사람의 선호 차이는 conflicting이 아니다 —
     needs_confirmation으로 두고 agreement=not_agreed로 표시한다
   - assumed: 원문에 없는 가정 — 추출 단계에서는 쓰지 않는다
   확신이 없으면 confirmed로 올리지 말고 needs_confirmation으로 둔다.
4. scope: 금액이 가족 전체 비용인지(family_total), 고객 가구가 실제로 낼 몫인지(client_share), 누나(sibling)·어머니(mother) 몫인지 구분한다. 원문으로 구분이 안 되면 unknown.
5. period(monthly/annual/one_time)와 tax_basis(세전 pre_tax/세후 after_tax)는 원문 표현으로만 정한다. 알 수 없으면 unknown.
6. confirmed가 아니면 follow_up_question에 고객에게 물을 구체적 질문을 쓴다.
7. 원문에 값이 없으면 value는 빈 문자열로 두고, 재무설계에 필요한데 빠진 정보는 missing_info에 적는다.
8. 돌봄 방식(재가/시설)은 비용만으로 판단하지 않는다. 어머니 의사·안전 관련 발언은 근거로 함께 남긴다.
9. confirmed는 "상담에서 명확히 진술됨"이라는 뜻이다. 증빙 확인이나 계산 입력 승인이 아니다 (그 둘은 사람이 한다 — 출력하지 않는다).
10. 속성 (해당 없으면 bound·change_type·agreement·cost_basis는 "none", 시점 속성은 빈 문자열):
   - bound: 금액이 정확값(exact)인지, "~까지"(upper), "~넘게"(lower), "~정도"(approx)인지
   - effective_start / effective_end: 적용 시작·종료 시점을 원문 표기 그대로 ("다음 달"). 연월로 바꾸지 않는다 — 환산은 코드가 한다
   - potential_change_from / change_type: 앞으로 바뀔 수 있다고 한 시점(원문 표기)과 변화 종류. 미래 가능성을 종료 시점으로 쓰지 않는다.
     현재 금액이 유지된다고 했으면 현재 금액은 그대로 두고 변화 가능성만 이 속성에 적는다
   - scope: 한 사람의 의견·선호면 individual, 가구가 합의한 것이면 household (금액은 기존 범위 값)
   - agreement: 관련 가족(예: 매형)의 동의가 있었는지 agreed / not_agreed / unknown
   - cost_basis: 돌봄 비용이 공단 부담 전 전체 비용인지(before_ltc_benefit), 뺀 본인부담인지(after_ltc_benefit), 모르면 unknown
   - certainty: 단정이면 firm, "~것 같은데" 같은 잠정 판단이면 tentative
   - 안전 걱정처럼 돌봄 방식 선호가 아닌 우려는 선호 필드에 넣지 않는다 (care_safety_concern_spouse 등)
11. 같은 주제라도 사람마다 선호가 다르면 사람별 필드(예: goal_priority_head, care_mode_preference_mother)로 나누고,
   가구 전체 결정은 공통 필드(goal_priority, care_mode)에 둔다."""


def text_hash(text: str) -> str:
    return hashlib.sha256(text.encode("utf-8")).hexdigest()


def schema_hash() -> str:
    return hashlib.sha256(json.dumps(EXTRACTION_SCHEMA, sort_keys=True).encode("utf-8")).hexdigest()


def build_request(cid: str, text: str) -> dict:
    return {
        "model": MODEL,
        "max_tokens": MAX_TOKENS,
        "betas": [FALLBACK_BETA],
        "fallbacks": "default",
        "output_config": {"effort": EFFORT, "format": {"type": "json_schema", "schema": EXTRACTION_SCHEMA}},
        "system": SYSTEM_PROMPT,
        "messages": [{"role": "user", "content": f"<consultation id=\"{cid}\">\n{text}\n</consultation>\n\n"
                                                 "위 상담 기록에서 항목을 추출하라."}],
    }


def _cache_path(cid: str, cache_dir: Path) -> Path:
    return cache_dir / f"{cid}.json"


def load_cache(cid: str, text: str, cache_dir: Path = CACHE_DIR) -> tuple[dict | None, str | None]:
    p = _cache_path(cid, cache_dir)
    if not p.exists():
        return None, "캐시 없음"
    rec = json.loads(p.read_text(encoding="utf-8"))
    meta = rec.get("meta", {})
    if not meta.get("live_api_call"):
        return None, "캐시가 실제 API 호출 결과가 아님 — 재생 거부"
    if meta.get("text_sha256") != text_hash(text):
        return None, "캐시를 만든 상담 원문과 현재 원문이 다름 — 재생 거부"
    return rec, None


def call_live(cid: str, text: str, client=None) -> dict:
    """Claude API 호출. 실패하면 예외."""
    if client is None:
        import anthropic
        client = anthropic.Anthropic()
    req = build_request(cid, text)
    resp = client.beta.messages.create(**req)
    if resp.stop_reason == "refusal":
        raise RuntimeError("모델이 요청을 거절함 (stop_reason=refusal)")
    if resp.stop_reason == "max_tokens":
        raise RuntimeError("출력이 max_tokens에서 잘림")
    body = next(b.text for b in resp.content if b.type == "text")
    extraction = json.loads(body)
    return {
        "consultation_id": cid,
        "extraction": extraction,
        "meta": {
            "live_api_call": True,
            "model_requested": MODEL,
            "model_served": getattr(resp, "model", None),
            "stop_reason": resp.stop_reason,
            "request_id": getattr(resp, "_request_id", None),
            "prompt_version": PROMPT_VERSION,
            "text_sha256": text_hash(text),
            "schema_sha256": schema_hash(),
            "created_at": dt.datetime.now(dt.timezone.utc).isoformat(timespec="seconds"),
        },
    }


def extract(cid: str, text: str, mode: str = "auto", client=None, cache_dir: Path = CACHE_DIR) -> dict:
    """mode: auto(키 있으면 실시간, 없거나 실패하면 캐시) | live | cache.
    반환: source(live|cache|none), display_label, extraction, meta, notes."""
    notes = []
    want_live = mode == "live" or (mode == "auto" and (client is not None or os.environ.get("ANTHROPIC_API_KEY")))
    if want_live:
        try:
            rec = call_live(cid, text, client)
            cache_dir.mkdir(parents=True, exist_ok=True)
            _cache_path(cid, cache_dir).write_text(json.dumps(rec, ensure_ascii=False, indent=2), encoding="utf-8")
            return {**rec, "source": "live", "display_label": LIVE_LABEL, "notes": notes}
        except Exception as e:  # noqa: BLE001 — 어떤 실패든 캐시로 넘어가고 사유를 남긴다
            notes.append(f"실시간 호출 실패 → 캐시 사용 시도: {type(e).__name__}: {e}")
    elif mode == "auto":
        notes.append("ANTHROPIC_API_KEY 없음 → 캐시 사용")
    if mode in ("auto", "cache") or notes:
        rec, why = load_cache(cid, text, cache_dir)
        if rec is not None:
            return {**rec, "source": "cache", "display_label": CACHE_LABEL, "notes": notes}
        notes.append(why)
    return {"consultation_id": cid, "extraction": None, "meta": None, "source": "none",
            "display_label": NONE_LABEL, "notes": notes}
