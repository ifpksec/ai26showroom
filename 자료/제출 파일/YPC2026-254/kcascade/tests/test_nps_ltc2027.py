"""국민연금 원장·2027 장기요양 민감도 (팀원 B 2026-11-10 요청). 손계산 검산 포함."""
import importlib.util
import json
from pathlib import Path

import pytest

from kcascade import months as M
from kcascade.model import CUSTOMER_PATH, household_from_raw, load_policy
from kcascade.scenarios import build_scenarios

ROOT = Path(__file__).resolve().parent.parent
spec = importlib.util.spec_from_file_location("v", ROOT / "scripts" / "run_verify_nps_ltc2027.py")
v = importlib.util.module_from_spec(spec)
spec.loader.exec_module(v)


def _hh():
    return household_from_raw(json.loads(CUSTOMER_PATH.read_text(encoding="utf-8")), load_policy())


def test_nps_ledger_hand_calc():
    """손계산: 가구주 Σα·P = 172.8 + 18 + Σ(2009~2025 α×12) + 1.29×101 = 599.55, P=413, n=173
    179.50 = 599.55/413 × (319.3511 × 2.7) × (1 + 0.05×173/12) / 12"""
    _, d = v.nps_ledger(_hh())
    s = 172.8 + 18 + sum((1.5 - 0.015 * (y - 2008)) * 12 for y in range(2009, 2026)) + 1.29 * 101
    assert s == pytest.approx(599.55)
    hand = s / 413 * (319.3511 * 2.7) * (1 + 0.05 * 173 / 12) / 12
    assert d["head"]["monthly_2026"] == pytest.approx(hand)
    assert d["head"]["monthly_2026"] == pytest.approx(179.50, abs=0.01)
    assert d["spouse"]["monthly_2026"] == pytest.approx(155.07, abs=0.01)
    assert d["head"]["months_alpha_129"] == 101


def test_ltc_2027_jan_hand_calc():
    """손계산: 0.15 × (22 × 6.459 × 1.03 + 15 × 5.919) + 76.75 × 1.03 = 114.32 (한도 268.23 이내)"""
    hh = _hh()
    case = build_scenarios(hh)["S1"]
    f, detail, k = v.path_2027(case.hh, case.care)
    hand = 0.15 * (22 * 6.459 * 1.03 + 15 * 5.919) + 76.75 * 1.03
    assert f(M.parse("2027-01")) == pytest.approx(hand)
    assert detail(M.parse("2027-01"))["over"] == 0
    # 2026년은 기존 경로 그대로
    assert f(M.parse("2026-11")) == pytest.approx(110.8942, abs=1e-3)


def test_ltc_2027_keeps_baseline_and_goals():
    md, d = v.ltc_2027(_hh())
    assert d["old"]["goals_met"] and d["new"]["goals_met"]
    assert d["jan2027_old"] == pytest.approx(114.22, abs=0.01)
