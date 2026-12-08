"""월 단위 시간 표현.

월은 정수 인덱스 m = 연도*12 + (월-1) 로 다룬다. 문자열 표기는 "YYYY-MM".
"""
from __future__ import annotations


def ym(year: int, month: int) -> int:
    if not 1 <= month <= 12:
        raise ValueError(f"month out of range: {month}")
    return year * 12 + (month - 1)


def parse(s: str) -> int:
    """'2026-11' -> 월 인덱스."""
    y, m = s.split("-")
    return ym(int(y), int(m))


def fmt(m: int) -> str:
    return f"{m // 12:04d}-{m % 12 + 1:02d}"


def year_of(m: int) -> int:
    return m // 12


def month_of(m: int) -> int:
    return m % 12 + 1


def add_years(m: int, years: int) -> int:
    return m + 12 * years


def span(start: int, end: int) -> range:
    """start~end (양끝 포함)."""
    return range(start, end + 1)


def monthly_rate(annual: float) -> float:
    """연율 → 월 복리율."""
    return (1 + annual) ** (1 / 12) - 1
