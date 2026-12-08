"""AI 상담정보 추출 스키마 (설계서 Ⅵ AI 모듈 A, CLAUDE.md M4).

항목마다: 필드, 값(원문 그대로의 문자열), 단위, 월/연(period), 세전/세후(tax_basis), 범위(scope: 가족 전체 vs 본인 부담),
원문 근거(evidence, 원문 그대로 인용), status, 추가 질문.

LLM은 숫자를 계산·변환하지 않는다. 값은 원문에 적힌 그대로 옮기고(연 480이면 "480" + annual),
월 환산·만원 환산은 결정론적 코드(normalize)가 한다. 같은 스키마를 사람 정답 JSON에도 쓴다.
"""
from __future__ import annotations

import re

FIELDS = {
    "salary_head_net": "가구주 세후 급여",
    "salary_head_gross": "가구주 세전 급여",
    "salary_spouse_net": "배우자 세후 급여",
    "salary_spouse_gross": "배우자 세전 급여",
    "retirement_age_head": "가구주 은퇴 희망 연령",
    "retirement_age_spouse": "배우자 은퇴 희망 연령",
    "cash_assets": "현금성자산",
    "education_fund_balance": "교육자금 적립액",
    "mortgage_balance": "주택담보대출 잔액",
    "mortgage_rate": "주택담보대출 금리",
    "child_university_entry_year": "자녀 대학 입학 연도",
    "education_path": "자녀 교육 경로(재수·군 복무 휴학 등)",
    "ltc_grade": "어머니 장기요양등급",
    "care_mode": "돌봄 방식(재가/시설)",
    "care_start": "돌봄 시작 시점",
    "care_duration": "돌봄 지속기간",
    "care_cost_home": "재가 돌봄 비용",
    "care_cost_facility": "시설 돌봄 비용",
    "care_cost_client_share": "고객 가구 순부담",
    "sibling_contribution": "누나 분담액",
    "sibling_contribution_end": "누나 분담 종료 시점",
    "mother_pension": "어머니 연금 수령액",
    "mother_contribution": "어머니 연금 중 돌봄비 사용액",
    "caregiver_quit_intent": "가족 근로자의 돌봄 사유 퇴직·휴직 검토 (조기경보 R7)",
    "mortgage_remaining_term": "주택담보대출 잔여기간",
    "child_university_planned_entry_year": "자녀 대학 입학 계획 연도 (진술)",
    "reemployment_until_62": "가구주 정년 후 62세까지 재고용 가능성 (조건부 대안)",
    "goal_priority_head": "가구주 개인의 재무목표 우선순위",
    "goal_priority_spouse": "배우자 개인의 재무목표 우선순위",
    "care_mode_preference_mother": "어머니의 돌봄 방식 선호",
    "care_mode_preference_head": "가구주의 돌봄 방식 선호",
    "care_safety_concern_spouse": "배우자의 돌봄 안전 우려 (돌봄 방식 선호 아님)",
    "goal_priority": "재무목표 우선순위",
    "min_liquidity_preference": "희망 비상금 수준",
    "other": "기타",
}
UNITS = ["만원", "원", "억원", "%", "세", "개월", "년", "등급", "text", "none"]
PERIODS = ["monthly", "annual", "one_time", "na", "unknown"]
TAX_BASES = ["after_tax", "pre_tax", "na", "unknown"]
# scope: 금액의 범위(가족 전체/본인 몫/누나/어머니) + 4차 3-1의 개인 선호(individual) vs 가구 합의(household)
SCOPES = ["household", "individual", "family_total", "client_share", "sibling", "mother", "na", "unknown"]
# conflicting = 같은 사람·같은 상담 안에서 진술이 앞뒤로 모순될 때만 (5차 1). 서로 다른 사람의 선호 차이는 conflicting이 아니라
# needs_confirmation + agreement=not_agreed + stakeholder_disagreement=true
STATUSES = ["confirmed", "needs_confirmation", "conflicting", "assumed"]
ITEM_KEYS = ["field", "value", "unit", "period", "tax_basis", "scope", "evidence", "status", "follow_up_question"]

# 4차 3-1 속성 (없으면 null). confirmed = "상담에서 명확히 진술됨" — 증빙 확인·계산 입력 승인과 다르다.
BOUNDS = ["exact", "upper", "lower", "approx"]  # 금액이 정확값/상한/하한/추정인지
AGREEMENTS = ["agreed", "not_agreed", "unknown"]  # 관련 가족의 합의 여부
CHANGE_TYPES = ["감액", "중단", "감액 또는 중단 미정", "증액", "미정"]
CERTAINTIES = ["firm", "tentative"]  # 진술의 확신 정도: 단정 / 잠정 판단 ("~것 같은데")
COST_BASES = ["before_ltc_benefit", "after_ltc_benefit", "unknown"]  # 돌봄비가 공단 부담 전 전체 비용인지, 뺀 본인부담인지
RAW_TEXT_ATTRS = ["effective_start", "effective_end", "potential_change_from"]  # 원문 표기 그대로 (코드가 normalized_* 환산)
EXTRA_ATTRS = {  # 속성: 기본값
    "bound": None, "effective_start": None, "effective_end": None, "potential_change_from": None, "change_type": None,
    "change_evidence": None, "agreement": None, "cost_basis": None,
    "certainty": None, "stakeholder_disagreement": None,  # 5차 1: 잠정 판단, 이해관계자 간 의견 차이
    "bound_inclusive": None,  # bound 경계 포함 여부 ('140만 원 넘게' = 하한 미포함 → false)
    "evidence_verified": False,  # 증빙(통장·계약서 등) 확인 — 사람만 true
    "input_approved": False,  # 계산 입력 승인 — 사람만 true. 엔진은 승인된 분담액만 반영
    "note": None,  # 사람 메모
}
HUMAN_ONLY_ATTRS = ("evidence_verified", "input_approved", "note")
LLM_ATTRS = ["bound", "effective_start", "effective_end", "potential_change_from", "change_type", "agreement", "cost_basis",
             "certainty"]
NONE_TOKEN = "none"  # LLM 출력에서 '없음' (null 대신 — 코드가 None으로 바꾼다)


def _enum(values: list[str]) -> dict:
    return {"type": "string", "enum": values}


ITEM_SCHEMA = {
    "type": "object",
    "properties": {
        "field": _enum(list(FIELDS)),
        "value": {"type": "string", "description": "원문에 적힌 그대로 (숫자는 쉼표 포함 원문 표기). 원문에 없으면 빈 문자열"},
        "unit": _enum(UNITS),
        "period": _enum(PERIODS),
        "tax_basis": _enum(TAX_BASES),
        "scope": _enum(SCOPES),
        "evidence": {"type": "array", "items": {"type": "string"},
                     "description": "원문에서 그대로 복사한 인용문 (1개 이상, 상충이면 양쪽 모두)"},
        "status": _enum(STATUSES),
        "follow_up_question": {"type": "string", "description": "confirmed가 아니면 고객에게 물을 질문, 없으면 빈 문자열"},
        "bound": _enum(BOUNDS + [NONE_TOKEN]),
        "effective_start": {"type": "string", "description": "적용 시작 시점 — 원문 표기 그대로('다음 달'), 없으면 빈 문자열. 연월로 바꾸지 않는다"},
        "effective_end": {"type": "string", "description": "적용 종료 시점 — 원문 표기 그대로, 없으면 빈 문자열"},
        "potential_change_from": {"type": "string",
                                  "description": "앞으로 바뀔 수 있다고 한 시점 — 원문 표기 그대로('내후년'), 없으면 빈 문자열"},
        "change_type": _enum(CHANGE_TYPES + [NONE_TOKEN]),
        "agreement": _enum(AGREEMENTS + [NONE_TOKEN]),
        "cost_basis": _enum(COST_BASES + [NONE_TOKEN]),
        "certainty": _enum(CERTAINTIES + [NONE_TOKEN]),
    },
    "required": ITEM_KEYS + LLM_ATTRS,
    "additionalProperties": False,
}

EXTRACTION_SCHEMA = {
    "type": "object",
    "properties": {
        "items": {"type": "array", "items": ITEM_SCHEMA},
        "missing_info": {"type": "array", "items": {"type": "string"},
                         "description": "재무설계에 필요한데 상담에서 나오지 않은 정보"},
    },
    "required": ["items", "missing_info"],
    "additionalProperties": False,
}

_NUM = re.compile(r"\d[\d,]*(?:\.\d+)?")


def numbers_in(text: str) -> list[float]:
    """문자열 속 숫자 토큰 (쉼표 제거). '2,500만' → 2500, '4%' → 4."""
    out = []
    for tok in _NUM.findall(text):
        try:
            out.append(float(tok.replace(",", "")))
        except ValueError:
            pass
    return out


def parse_number(value: str) -> float | None:
    """값 문자열이 순수한 숫자 표기면 숫자, 아니면 None ('반', '내후년' 등)."""
    v = value.strip()
    if not v or not re.fullmatch(r"\d[\d,]*(?:\.\d+)?", v):
        return None
    return float(v.replace(",", ""))


def to_monthly_manwon(value: str, unit: str, period: str) -> float | None:
    """결정론적 단위 환산: 만원 기준 월 금액. 금액이 아니거나 기간이 월/연이 아니면 None."""
    n = parse_number(value)
    if n is None or unit not in ("만원", "원", "억원"):
        return None
    manwon = {"만원": n, "원": n / 10000, "억원": n * 10000}[unit]
    if period == "monthly":
        return manwon
    if period == "annual":
        return manwon / 12
    return None


def to_manwon(value: str, unit: str) -> float | None:
    n = parse_number(value)
    if n is None or unit not in ("만원", "원", "억원"):
        return None
    return {"만원": n, "원": n / 10000, "억원": n * 10000}[unit]


def with_defaults(item: dict) -> dict:
    """새 속성이 없는 항목(이전 정답·LLM 출력)에 기본값을 채운다. LLM의 'none'·빈 문자열은 None."""
    out = dict(item)
    for k, v in EXTRA_ATTRS.items():
        x = out.get(k, v)
        out[k] = None if x in (NONE_TOKEN, "") and k not in HUMAN_ONLY_ATTRS else x
    return out


# ---------- 시점 표현 → 연월 (결정론적, 상담일 기준) ----------

_REL_MONTH = {"이번 달": 0, "이번달": 0, "이달": 0, "다음 달": 1, "다음달": 1, "내달": 1, "지난달": -1, "지난 달": -1}
_REL_YEAR = {"올해": 0, "금년": 0, "내년": 1, "내후년": 2, "작년": -1}


def normalize_when(text: str | None, consult_month: str) -> str | None:
    """원문 시점 표현을 상담일(YYYY-MM) 기준으로 환산: 월 단위면 'YYYY-MM', 연 단위면 'YYYY'. 모르면 None.
    LLM은 이 환산을 하지 않는다 (원문 표기만 옮김)."""
    if not text:
        return None
    t = text.strip()
    y, m = (int(x) for x in consult_month.split("-"))
    if re.fullmatch(r"\d{4}-\d{2}", t):
        return t
    mm = re.fullmatch(r"(\d{4})년\s*(\d{1,2})월", t)
    if mm:
        return f"{int(mm.group(1)):04d}-{int(mm.group(2)):02d}"
    yy = re.fullmatch(r"(\d{4})년?", t)
    if yy:
        return yy.group(1)
    for k, d in _REL_MONTH.items():
        if t.startswith(k):
            idx = y * 12 + (m - 1) + d
            return f"{idx // 12:04d}-{idx % 12 + 1:02d}"
    for k, d in _REL_YEAR.items():
        if t.startswith(k):
            return f"{y + d:04d}"
    after = re.fullmatch(r"(\d+)개월\s*(?:후|뒤)", t)
    if after:
        idx = y * 12 + (m - 1) + int(after.group(1))
        return f"{idx // 12:04d}-{idx % 12 + 1:02d}"
    return None


def normalized_times(item: dict, consult_month: str) -> dict:
    """normalized_effective_start / _end / _potential_change_from."""
    return {f"normalized_{k}": normalize_when(item.get(k), consult_month) for k in RAW_TEXT_ATTRS}

