import copy
import json
import sys
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.model import CUSTOMER_PATH, POLICY_PATH, load_household  # noqa: E402


def _ex(rec: dict) -> dict:
    return {**rec, "status": "example"}


def toy_customer() -> dict:
    """손계산 검산용 장난감 가구. 수익률·물가·상승률 0, 4개월."""
    return {
        "_meta": {"price_base_year": 2026},
        "simulation": {"start": "2026-11", "end": "2027-02", "status": "assumed"},
        "persons": {
            "head": _ex({"label": "가구주", "birth_month": "1974-05", "retire_age": 60}),
            "spouse": _ex({"label": "배우자", "birth_month": "1976-09", "retire_age": 60}),
        },
        "incomes": [_ex({"id": "salary_head", "owner": "head", "type": "salary",
                         "net_monthly": 300, "gross_monthly": 400, "annual_growth": 0.0})],
        "expenses": [
            _ex({"id": "fx", "name": "고정필수", "monthly": 100, "kind": "fixed", "essential": True}),
            _ex({"id": "vr", "name": "변동비필수아님", "monthly": 50, "kind": "variable", "essential": False}),
        ],
        "savings_plans": [_ex({"id": "s", "to": "investments", "monthly": 20, "end": "2027-12"})],
        "assets": [
            _ex({"id": "cash", "name": "현금", "category": "cash_equivalent", "balance": 1000, "return_class": "zero"}),
            _ex({"id": "edu_fund", "name": "교육", "category": "savings_investment", "balance": 0,
                 "return_class": "zero", "earmark": "education"}),
            _ex({"id": "investments", "name": "투자", "category": "savings_investment", "balance": 500, "return_class": "zero"}),
            _ex({"id": "house", "name": "주택", "category": "use", "balance": 50000}),
        ],
        "debts": [_ex({"id": "loan", "name": "주담대", "type": "housing", "balance": 1200, "annual_rate": 0.12,
                       "remaining_months": 12, "method": "annuity"})],
        "goals": [
            _ex({"id": "education", "type": "education", "first_academic_year": 2027, "semesters": 1,
                 "payment_months": [2], "tuition_policy_key": "tuition_annual_avg_4yr_private_2026",
                 "annual_tuition_override": 600, "priority": 1, "adjustable": False}),
            _ex({"id": "retirement", "type": "retirement", "target_financial_assets": 0, "due": "2027-02",
                 "priority": 2, "adjustable": True}),
            _ex({"id": "liquidity", "type": "min_liquidity", "essential_months": 6, "override_amount": None,
                 "priority": 1, "adjustable": True}),
        ],
        "care": {"status": "needs_confirmation"},
        "assumptions": {"status": "assumed", "inflation": 0.0, "tuition_growth": 0.0, "returns": {"zero": 0.0},
                        "retirement_benefit_tax_rate": 0.0, "pension_withdrawal_tax_rate": 0.0,
                        "pension_access_age": 55, "care_cost_growth": 0.0, "facility_days_per_month": 30.0,
                        "post_2041_return": 0.0, "retirement_living_ratio": 1.0},
    }


@pytest.fixture
def write_customer(tmp_path):
    def _write(data: dict):
        p = tmp_path / "customer.json"
        p.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
        return load_household(p, POLICY_PATH)
    return _write


@pytest.fixture
def toy(write_customer):
    return write_customer(toy_customer())


@pytest.fixture
def example_raw():
    return copy.deepcopy(json.loads(CUSTOMER_PATH.read_text(encoding="utf-8")))


@pytest.fixture(scope="session")
def example():
    return load_household()
