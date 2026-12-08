"""보고서 재료(T1~T3): 그림·표·캡션 숫자가 엔진 출력과 일치하는지."""
import pytest

from kcascade import report as R
from kcascade.model import load_household

FIGS = ["fig1_liquidity", "fig2_threshold", "fig3_quit_timing", "fig4_s1_vs_s8", "fig5_sensitivity", "fig6_extraction"]


@pytest.fixture(scope="module")
def facts():
    return R.key_facts()


def test_cross_check_all_ok(facts):
    """그림 CSV·캡션 ↔ outputs/*.json 자동 대조 (scripts/build_report.py 결과)."""
    checks = R.cross_check(facts)
    assert checks and all(c["ok"] for c in checks), [c for c in checks if not c["ok"]]


@pytest.mark.parametrize("name,fn", [("fig1_liquidity", R.fig1_data), ("fig3_quit_timing", R.fig3_data)])
def test_fig_csv_matches_fresh_engine_run(name, fn):
    """커밋된 그림 원자료가 지금 엔진을 다시 돌린 값과 같다 (엔진이 바뀌면 build_report 재실행 필요)."""
    fresh = fn(load_household())
    saved = R.read_csv(R.REPORT / f"{name}.csv")
    assert len(fresh) == len(saved)
    for a, b in zip(fresh, saved):
        for k, v in a.items():
            if isinstance(v, float):
                assert float(b[k]) == pytest.approx(round(v, 4), abs=1e-4), (k, a)
            else:
                assert b[k] == str(v), (k, a)


@pytest.mark.parametrize("name", FIGS)
def test_png_a4_width_300dpi(name):
    import matplotlib.image as mpimg
    img = mpimg.imread(R.REPORT / f"{name}.png")
    assert abs(img.shape[1] - 16 / 2.54 * 300) <= 2  # A4 본문 폭 16cm × 300dpi
    assert (R.REPORT / f"{name}.csv").exists()


def test_captions_use_engine_values(facts):
    text, v = R.captions(facts)
    m2 = R.load_json("m2_stress_results.json")["thresholds"]
    q = R.load_json("s8_caregiver_quit.json")["earliest_quit"]
    assert v["th36"] == m2["36개월"]["value"] and v["quit_th"] == q["value"] and v["care_end"] == q["care_end_month"]
    assert f"{v['th36']}만원" in text and v["quit_th"] in text and v["care_end"] in text
    assert ("보다 뒤다" in text) == bool(q["after_care_ends"])  # 결론 문구가 엔진 값에 따라 바뀜


def test_tables_textbook_classification(facts):
    """표 2: 고정지출 = 생활 고정 + 대출이자(이자만), 저축·투자 = 적립 + 원금 (교재 59·61쪽). 표 1: 자산 = 부채 + 순자산."""
    t = (R.REPORT / "tables.md").read_text(encoding="utf-8")
    dg = R.load_json("m1_baseline_diagnosis.json")["diagnosis"]
    cf, bs = dg["cashflow_statement"], dg["balance_sheet"]
    assert cf["fixed_expenses"] == pytest.approx(cf["fixed_expenses_living"] + cf["debt_interest"])
    assert cf["savings_investment"] == pytest.approx(cf["savings_contributions"] + cf["debt_principal"])
    assert bs["total_assets"] == pytest.approx(bs["total_debts"] + bs["net_worth"])
    assert "| | 고정지출 — 대출이자 | 45 |" in t and "| | 대출 원금상환 | 112.34 |" in t
    assert "**73,200**" in t and "**61,200**" in t
    for sid in ("S0", "S1", "S1+", "S8"):
        assert f"| {sid} |" in t
    assert "A6 간병퇴직 대신 돌봄 서비스 구매" in t


def test_monitoring_plan_dates_from_engine():
    """계획표 시점이 엔진 출력의 날짜와 같다: 첫·마지막 등록금, 36개월 임계점 결정월, 돌봄 종료, 퇴직 시점 임계점, 완납, 은퇴."""
    t = (R.REPORT / "monitoring_plan.md").read_text(encoding="utf-8")
    s8 = R.load_json("s8_caregiver_quit.json")["earliest_quit"]
    m2 = R.load_json("m2_stress_results.json")["thresholds"]
    dg = R.load_json("m1_baseline_diagnosis.json")["diagnosis"]
    for m in ("2028-02", "2031-08", m2["36개월"]["first_violation_month_at_value_plus_1"], s8["care_end_month"],
              s8["value"], dg["debt_burden"]["debt_free_month"], dg["retirement"]["nps_start"]["head"]):
        assert f"| {m}" in t, m
    for rule in ("R1", "R2", "R3", "R4", "R5", "R6", "R7"):
        assert rule in t
    assert "101~102쪽" in t


def test_fig1_cma_same_basis_as_liquidity_judgement():
    """[그림 2] 개정판: 선은 월말 CMA(cash_end) — 최소 유동성 판정과 같은 자산 범위 (팀원 B 11/16 검토)."""
    import matplotlib.image as mpimg
    for name in ("fig1_cma", "fig1_cma_wide"):  # wide = 보고서 본문 [그림 2] 자리(2.89:1)
        img = mpimg.imread(R.REPORT / f"{name}.png")
        assert abs(img.shape[1] - 16 / 2.54 * 300) <= 2
    rows = R.read_csv(R.REPORT / "fig1_liquidity.csv")
    for r in rows:  # 판정(liquidity_ok)은 CMA 잔액 ≥ 최소 유동성과 정확히 같다
        assert (r["liquidity_ok"] == "True") == (float(r["cash_end"]) >= float(r["min_liquidity"]) - 1e-6), r
    first = {sid: next((r["month"] for r in rows if r["scenario"] == sid and r["liquidity_ok"] != "True"), None)
             for sid in ("S0", "S1", "S8")}
    assert first == {"S0": None, "S1": None, "S8": "2028-06"}
