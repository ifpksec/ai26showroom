"""추출 항목 → 엔진 입력 매핑 (결정론적). LLM은 환산하지 않고 이 코드가 한다.

- 분담액: 월 금액(bound 없음·exact)만 '확정 월 분담액' 후보. 연 단위 상한(bound=upper, period=annual)은
  annual_upper_limit 으로 따로 둔다 — 월 금액으로 들어가지 않는다 (5차 1, C03 '연 480만 원까지').
- 하한·추정(lower·approx) 금액은 계산 입력 금액으로 쓰지 않는다 (C09 '140만 원 넘게').
- 엔진 반영은 input_approved=true 이고 status가 confirmed·assumed 일 때만 (care.Contribution.usable).
- 기간 표현 '7년 반' → 90개월.
"""
from __future__ import annotations

import re

from .schema import to_manwon, with_defaults


def contribution_input(item: dict) -> dict:
    it = with_defaults(item)
    amount = to_manwon(it["value"], it["unit"]) if it["value"] else None
    out = {"field": it["field"], "status": it["status"], "input_approved": bool(it["input_approved"]),
           "monthly": None, "annual_upper_limit": None, "not_usable_reason": None}
    if amount is None:
        out["not_usable_reason"] = "금액 없음"
    elif it["bound"] == "upper" and it["period"] == "annual":
        out["annual_upper_limit"] = amount
        out["not_usable_reason"] = "연 단위 상한 — 확정 월 분담액 아님"
    elif it["bound"] in ("lower", "approx", "upper"):
        out["not_usable_reason"] = f"bound={it['bound']} — 정확한 금액 아님"
    elif it["period"] == "monthly":
        out["monthly"] = amount
    elif it["period"] == "annual":
        out["monthly"] = amount / 12
    else:
        out["not_usable_reason"] = f"period={it['period']}"
    out["engine_usable"] = (out["monthly"] is not None and out["input_approved"]
                            and it["status"] in ("confirmed", "assumed"))
    return out


def term_months(text: str) -> int | None:
    """'7년 반' → 90, '3년' → 36, '18개월' → 18."""
    t = text.replace(" ", "")
    m = re.fullmatch(r"(?:(\d+)년)?(반)?(?:(\d+)개월)?(?:남았\w*)?", t)
    if not m or not any(m.groups()):
        return None
    return int(m.group(1) or 0) * 12 + (6 if m.group(2) else 0) + int(m.group(3) or 0)
