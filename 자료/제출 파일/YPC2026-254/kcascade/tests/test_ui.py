"""M6: Streamlit 3화면 스모크 테스트 (헤드리스 AppTest) + UI 데이터 계층."""
from pathlib import Path

import pytest

from kcascade import ui_data as U

APP = str(Path(__file__).resolve().parent.parent / "app" / "streamlit_app.py")
st_testing = pytest.importorskip("streamlit.testing.v1")


@pytest.fixture(autouse=True)
def _no_key_and_tmp_history(monkeypatch, tmp_path):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    monkeypatch.setattr(U, "HISTORY_PATH", tmp_path / "hist.jsonl")


def _run(screen: str | None = None):
    at = st_testing.AppTest.from_file(APP, default_timeout=120)
    at.run()
    if screen:
        at.sidebar.radio(key="screen").set_value(screen).run()
    assert not at.exception, [e.value for e in at.exception]
    return at


def _texts(at) -> str:
    parts = [x.value for x in at.markdown] + [x.value for x in at.caption] + [x.value for x in at.info] \
        + [x.value for x in at.warning] + [x.value for x in at.error] + [x.value for x in at.sidebar.info]
    return "\n".join(str(p) for p in parts)


def test_screen1_demo_mode_label():
    at = _run()
    assert at.sidebar.toggle(key="demo").value is True  # 키 없으면 시연 모드 기본
    t = _texts(at)
    assert "저장된 결과 재생" in t
    from kcascade.extraction.llm import CACHE_DIR
    if not (CACHE_DIR / "C01.json").exists():
        assert "추출 결과 없음" in t  # 캐시 없음 → 정직하게 표시


def test_screen2_runs_and_shows_verdict():
    at = _run("② 재무진단·돌봄 충격")
    labels = {m.label: m.value for m in at.metric}
    # S1 재가: 110.9 ≤ 306 → 충족
    assert labels["첫 달 고객 순부담"] == "110.9만원"
    assert labels["임계점 (같은 조건)"] == "306.0만원"
    assert labels["판정 (전체 경로)"] == "충족"


def test_screen2_diagnosis_uses_selected_care_scenario():
    """팀원 B 11/16 검토: 화면 ② 상단 재무진단이 S0 값(61.5%·3.5개월·528.63)으로 나오던 문제.
    기본 선택(재가·36개월·분담 미확정 0) = 보고서 S1: 70.30%, 3.09개월, 투자자산→현금 609.52만원."""
    at = _run("② 재무진단·돌봄 충격")
    labels = {m.label: m.value for m in at.metric}
    assert labels["가계수지상태지표"] == "70.30%"
    assert labels["비상예비자금지표"] == "3.09개월"
    assert labels["투자자산 → 현금 이동"] == "609.52만원"
    t = _texts(at)
    assert "돌봄비 순부담 포함" in t and "S0 가계수지상태지표 61.51%" in t and "528.63만원" in t


def test_diagnosis_view_s1_matches_report_and_s0_unchanged():
    hh = U.build_household("base")
    sc = U.build_care(hh, U.HOME, 36, U.SHARE_MODES[0])
    s1, s0 = U.diagnosis_view(hh, sc), U.diagnosis_view(hh)
    assert round(s1["kpi"]["household_balance"] * 100, 2) == 70.30 and round(s1["kpi"]["emergency_months"], 2) == 3.09
    assert round(s1["diagnosis"]["min_liquidity"]["moved_from_investments"], 2) == 609.52
    assert round(s0["kpi"]["household_balance"] * 100, 2) == 61.51 and round(s0["kpi"]["emergency_months"], 2) == 3.53
    assert round(s0["diagnosis"]["min_liquidity"]["moved_from_investments"], 2) == 528.63
    assert s1["kpi"]["net_worth"] == s0["kpi"]["net_worth"]  # 재무상태표(시점 잔액)는 돌봄과 무관


def test_screen2_assumed_sharing_changes_verdict_not_threshold():
    at = _run("② 재무진단·돌봄 충격")
    at.selectbox(key="share").set_value(U.SHARE_MODES[1]).run()
    labels = {m.label: m.value for m in at.metric}
    assert labels["첫 달 고객 순부담"] == "40.9만원"  # 110.9 − 누나 40 − 어머니 30
    assert labels["임계점 (같은 조건)"] == "306.0만원"  # 분담이 바뀌어도 임계점은 그대로
    assert labels["판정 (전체 경로)"] == "충족"


def test_screen3_runs():
    at = _run("③ 대안 비교·검증·경보")
    t = _texts(at)
    assert "실패 0건" in t
    assert "돌봄 적합성은 사람 판단" in t
    assert len(at.dataframe) >= 4  # 시나리오·대안·검증·교육 경로 (S0은 경보 없음)
    at.selectbox(key="alert_sid").set_value("S5").run()
    assert not at.exception
    assert "가족 분담 중단" in " ".join(str(d.value.to_string()) for d in at.dataframe)


# ---------- UI 데이터 계층 ----------

def test_ui_contributions_need_reviewer_and_approval():
    assert all(c.status == "needs_confirmation" and not c.usable for c in U.ui_contributions(40, 30, "", True))
    assert all(not c.usable for c in U.ui_contributions(40, 30, "검토자A", False))
    ok = U.ui_contributions(40, 30, "검토자A", True)
    assert all(c.status == "assumed" and c.approved and c.usable for c in ok)
    assert not any(c.status == "confirmed" for c in ok)  # 화면에서 confirmed로 바꾸지 않음


def test_ui_input_sharing_flows_to_engine():
    hh = U.build_household("base")
    sc = U.build_care(hh, U.HOME, 60, U.SHARE_MODES[2], U.ui_contributions(40, 30, "검토자A", True))
    s = U.shock_view(hh, sc)
    assert s["care_first_month"]["contributions_used"] == 70
    unapproved = U.build_care(hh, U.HOME, 60, U.SHARE_MODES[2], U.ui_contributions(40, 30, "검토자A", False))
    assert U.shock_view(hh, unapproved)["care_first_month"]["contributions_used"] == 0


def test_edit_history(tmp_path):
    p = tmp_path / "h.jsonl"
    U.record_edit("ui_sibling", None, 40, "검토자A", "test", path=p)
    U.record_edit("ui_sibling", 40, 35, "검토자A", path=p)
    h = U.read_history(p)
    assert [(x["before"], x["after"]) for x in h] == [(None, 40), (40, 35)]


def test_extraction_view_demo_never_calls_live(monkeypatch):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "sk-test")

    def boom(*a, **k):
        raise AssertionError("시연 모드에서 실시간 호출 금지")
    monkeypatch.setattr(U.llm, "call_live", boom)
    v = U.extraction_view("C01", demo=True)
    assert v["run"]["source"] in ("cache", "none")
    assert any(k in v["answer_status"] for k in ("draft", "사람 승인됨", "재승인 필요"))


def test_screen3_caregiver_quit_section():
    at = _run("③ 대안 비교·검증·경보")
    t = _texts(at)
    assert any("간병퇴직(S8, 고위험 스트레스 시나리오) vs 근로 유지 대안" in h.value for h in at.subheader)
    assert "2029-04 이후" in t and "306만원" in t
    scen_df = at.dataframe[0].value
    assert scen_df[scen_df["ID"] == "S8"].iloc[0]["첫 위반"] == "2028-06"
    at.selectbox(key="alt_base").set_value("S8").run()
    assert not at.exception
    assert "간병퇴직 대신 돌봄 서비스 구매" in " ".join(str(d.value.to_string()) for d in at.dataframe)


def test_screen3_verdict_labels():
    at = _run("③ 대안 비교·검증·경보")
    scen_df = at.dataframe[0].value
    assert scen_df[scen_df["ID"] == "S7"].iloc[0]["판정(전체 경로)"] == "✅ 충족"
    assert scen_df[scen_df["ID"] == "S1"].iloc[0]["판정(전체 경로)"] == "✅ 충족"
    assert scen_df[scen_df["ID"] == "S0"].iloc[0]["임계점"] == "-"


def test_shock_view_borderline_label(example):
    """E04 경계선 표시: 첫 달 340.9 > 임계점 306, 누나 확정·입력 승인 분담 60이 2027-01부터 → 전체 경로 충족."""
    from kcascade import months as M
    from kcascade.care import Contribution, scenario_from_household
    sc = scenario_from_household(example, "home", duration=36, home_uncovered=306.75,
                                 contributions=[Contribution("sibling", "누나", 60, "confirmed", approved=True, start=M.parse("2027-01"))])
    assert U.shock_view(example, sc)["verdict"].startswith("경계선")


def test_screen1_contribution_timeline():
    """4차 3-3: 화면 ①에 누나·어머니 분담 타임라인 (C07 '다음 달' → 2026-11, C08 2028 변화 가능성)."""
    at = _run("① 상담정보 확인")
    assert any("분담 정보 타임라인" in h.value for h in at.subheader)
    text = " ".join(str(d.value.to_string()) for d in at.dataframe)
    assert "2026-11" in text and "2028" in text
