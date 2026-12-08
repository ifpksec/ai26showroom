"""개인재무상태표 (설계서 Ⅳ 엔진 A, 교재 제2장 45~60쪽).

자산 분류는 프로젝트 분류: 현금성자산 / 저축·투자자산 / 은퇴자산 / 사용자산.
주택 등 사용자산은 총자산·순자산에는 포함하지만 유동성 판정에는 쓰지 않는다.
"""
from __future__ import annotations

from .model import Household

ASSET_CATEGORIES = {
    "cash_equivalent": "현금성자산",
    "savings_investment": "저축·투자자산",
    "retirement": "은퇴자산",
    "use": "사용자산",
}
DEBT_TYPES = {"housing": "주거관련부채", "consumer": "소비성부채", "other": "기타부채"}


def balance_sheet(hh: Household) -> dict:
    """데이터 기준 시점(시뮬레이션 시작 직전) 재무상태표."""
    assets = {cat: {} for cat in ASSET_CATEGORIES}
    for a in hh.assets:
        assets[a.category][a.id] = float(a.balance)
    debts = {t: {} for t in DEBT_TYPES}
    for d in hh.debts:
        debts[d.type][d.id] = float(d.balance)

    asset_sub = {cat: sum(v.values()) for cat, v in assets.items()}
    debt_sub = {t: sum(v.values()) for t, v in debts.items()}
    total_assets = sum(asset_sub.values())
    total_debts = sum(debt_sub.values())
    earmarked = sum(float(a.balance) for a in hh.assets if a.earmark)
    return {
        "assets": assets,
        "asset_subtotals": asset_sub,
        "total_assets": total_assets,
        "debts": debts,
        "debt_subtotals": debt_sub,
        "total_debts": total_debts,
        "net_worth": total_assets - total_debts,
        # 유동성 판정용: 현금성 + 저축·투자 중 용도 미확정분. 은퇴자산(인출 제약)·사용자산 제외
        "liquid_assets": asset_sub["cash_equivalent"] + asset_sub["savings_investment"] - earmarked,
        "earmarked_assets": earmarked,
        "financial_assets": total_assets - asset_sub["use"],
    }
