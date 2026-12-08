"""5차 6: 오류 영향 분석 — 정답 사본에 오류 주입 (LLM 없음)."""
import pytest

from kcascade.error_impact import run
from kcascade.extraction.corpus import load_answer
from kcascade.model import load_household


@pytest.fixture(scope="module")
def rows():
    return {r["id"]: r for r in run(load_household())}


def test_five_errors_and_threshold_unchanged(rows):
    assert list(rows) == ["E1", "E2", "E3", "E4", "E5"]
    for r in rows.values():
        assert r["gold"]["threshold"] == r["if_passed"]["threshold"]  # 임계점은 순돌봄비 기준 — 분담·비용 오류와 무관


def test_contribution_errors_blocked_by_gate_and_k08(rows):
    for k in ("E1", "E2", "E5"):
        g = rows[k]["guards"]
        assert g["gate_blocks"] is True and g["k08_detects_bypass"] is True
    assert rows["E1"]["guards"]["mapping"] == "월 480"          # 오류가 매핑을 통과하면 월 480으로 읽힌다
    assert any("hedged_confirmed" in w for w in rows["E2"]["guards"]["validation_warnings"])


def test_cost_errors_structurally_blocked(rows):
    for k in ("E3", "E4"):
        assert rows[k]["guards"]["mapping"].startswith("구조 차단")
        assert rows[k]["auto_blocked"]


def test_hand_calc(rows):
    """손계산: E3 고객 몫 = 가족 전체 102 − 누나 40 − 어머니 30 = 32 (오류 시 102). E1 월 480 분담 ≥ 재가 순부담 110.89 → 0. E2 정답 110.89 − 오류 70.89 = 40."""
    # E3 손계산: 102 − 누나 40 − 어머니 30 = 32
    assert rows["E3"]["gold"]["net_first_month"] == 32 and rows["E3"]["if_passed"]["net_first_month"] == 102
    # E1: 월 480 분담이 재가 순부담 110.89를 전부 지움 → 0
    assert rows["E1"]["if_passed"]["net_first_month"] == 0
    assert rows["E2"]["gold"]["net_first_month"] - rows["E2"]["if_passed"]["net_first_month"] == pytest.approx(40)
    # E5: '내후년'(상담일 기준 2028) 종료 확정 → 2027-12까지 분담, 이후 자산 감소
    assert "2027-12" in rows["E5"]["if_passed_note"]
    assert rows["E5"]["if_passed"]["retirement_assets"] < rows["E5"]["gold"]["retirement_assets"]


def test_answers_not_mutated(rows):
    assert next(i for i in load_answer("C05")["items"] if i["field"] == "sibling_contribution")["status"] \
        == "needs_confirmation"
