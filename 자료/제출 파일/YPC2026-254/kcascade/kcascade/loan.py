"""부채 상환 스케줄."""
from __future__ import annotations

from dataclasses import dataclass

from .model import Debt


@dataclass(frozen=True)
class LoanRow:
    month: int
    payment: float
    interest: float
    principal: float
    balance_end: float


def annuity_payment(balance: float, annual_rate: float, n_months: int) -> float:
    """원리금균등 월 상환액. 월이율 = 연이율/12."""
    if n_months <= 0:
        raise ValueError("n_months must be positive")
    r = annual_rate / 12
    if r == 0:
        return balance / n_months
    return balance * r / (1 - (1 + r) ** -n_months)


def schedule(debt: Debt, start_month: int) -> list[LoanRow]:
    """start_month부터 첫 상환. 마지막 회차는 잔액을 정확히 0으로 맞춘다."""
    if debt.method != "annuity":
        raise ValueError(f"{debt.id}: unsupported repayment method {debt.method}")
    r = debt.annual_rate / 12
    pay = annuity_payment(debt.balance, debt.annual_rate, debt.remaining_months)
    bal = debt.balance
    rows = []
    for i in range(debt.remaining_months):
        interest = bal * r
        principal = pay - interest
        if i == debt.remaining_months - 1:
            principal = bal
        bal -= principal
        rows.append(LoanRow(start_month + i, interest + principal, interest, principal, bal))
    return rows
