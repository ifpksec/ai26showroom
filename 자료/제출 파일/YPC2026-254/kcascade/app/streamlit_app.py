"""K-Family Cascade AI — Streamlit 3화면 (AFPK 영 플래너 챌린지 2026, B안 가상고객).

    streamlit run app/streamlit_app.py

① 상담정보 확인 (AI 추출 → 사람 확인)  ② 재무진단·돌봄 충격 (엔진 A·B·C)  ③ 대안 비교·검증·경보 (엔진 D·검증기)
계산은 전부 결정론적 엔진(kcascade). AI는 상담정보 추출과 설명 문장에만 쓰이고, 숫자는 엔진·상담 원문에서만 온다.
"""
from __future__ import annotations

import sys
from pathlib import Path

import altair as alt
import pandas as pd
import streamlit as st

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade import ui_data as U  # noqa: E402
from kcascade.alternatives import run_alternatives, s7_redesign  # noqa: E402
from kcascade.audit import ALT_BASES, run_audit  # noqa: E402
from kcascade.caregiver import comparison  # noqa: E402
from kcascade.education import path_sensitivity  # noqa: E402
from kcascade.scenarios import KEY_QUESTION, build_scenarios, duration_note, ordered, outcome  # noqa: E402

st.set_page_config(page_title="K-Family Cascade AI", layout="wide")

# 차트 색 (dataviz 기본 팔레트 categorical 1·2, status critical) — 색만으로 의미를 전달하지 않도록 범례·라벨 병기
C_CASH, C_MIN, C_CRIT, C_BASE = "#2a78d6", "#eb6834", "#d03b3b", "#9a9a96"
SCREENS = ("① 상담정보 확인", "② 재무진단·돌봄 충격", "③ 대안 비교·검증·경보")


def ok(v) -> str:
    return "✅ 충족" if v else "❌ 미충족"


def verdict(o: dict) -> str:
    t = o["threshold_same_condition"]
    if o["goals_met"] and t is not None and o["net_burden_first_month"] > t:
        return "⚠️ 경계선 (첫 달 기준 초과, 전체 경로 충족)"
    return ok(o["goals_met"])


def won(v) -> str:
    return "-" if v is None else f"{v:,.1f}만원" if abs(v) < 1000 else f"{v:,.0f}만원"


# ---------- 캐시된 계산 ----------

@st.cache_data(show_spinner="시나리오·대안 계산 중…")
def scenarios_and_alts():
    hh = U.load_household()
    cases = build_scenarios(hh)
    cases["S7"] = s7_redesign(hh, cases["S1"])
    scen = {k: outcome(c) for k, c in ordered(cases).items()}
    alts = {b: run_alternatives(cases[b]) for b in ALT_BASES}
    return scen, alts


@st.cache_data(show_spinner="독립 검증·경보·설명 계산 중…")
def audit_report(use_llm: bool):
    return run_audit(U.load_household(), use_llm=use_llm)


@st.cache_data(show_spinner="간병퇴직(S8) 비교 계산 중…")
def caregiver_comparison():
    return comparison(U.load_household())


@st.cache_data(show_spinner="교육 경로 민감도 계산 중…")
def edu_sensitivity():
    return path_sensitivity(U.load_household())


@st.cache_data(show_spinner="돌봄 충격 계산 중…")
def shock(path: str, mode: str, duration, share_mode: str, ui_sibling, ui_mother, reviewer: str, approved: bool):
    hh = U.build_household(path)
    contribs = U.ui_contributions(ui_sibling, ui_mother, reviewer, approved)
    sc = U.build_care(hh, mode, duration, share_mode, contribs)
    return U.shock_view(hh, sc), U.diagnosis_view(hh, sc), U.diagnosis_view(hh)


# ---------- 사이드바: 시연 모드 ----------

with st.sidebar:
    st.title("K-Family Cascade AI")
    st.caption("핵심 질문: " + KEY_QUESTION)
    st.caption("가상 고객 · 단위 만원 · 기간 월 (2026-11 ~ 2041-12)")
    screen = st.radio("화면", SCREENS, key="screen")
    has_key = U.api_key_present()
    demo = st.toggle("시연 모드 (저장된 결과 재생)", value=not has_key, key="demo",
                     help="켜면 AI 호출 없이 cache/ 에 저장된 실제 AI 결과만 재생합니다.")
    if demo:
        st.info("시연 모드: AI 결과는 **저장된 결과 재생**입니다 (실시간 추론 아님).")
    elif has_key:
        st.success("ANTHROPIC_API_KEY 감지 — 실시간 AI 호출 가능")
    else:
        st.warning("API 키 없음 — AI 결과는 저장된 결과가 있을 때만 재생됩니다.")
    st.divider()
    st.caption("최종 선택은 재무설계사와 고객이 합니다. 재가·시설 등 돌봄 적합성은 사람이 판단합니다.")


# ---------- 화면 ① ----------

def screen_consultation():
    st.header("① 상담정보 확인 — AI 추출 → 사람 확인")
    st.caption("AI는 상담 원문에서 값을 '원문 표기 그대로' 옮기기만 합니다. 환산·계산은 엔진이 하고, 원문 근거·숫자는 검증기가 대조합니다.")
    ids = U.consultation_ids()
    cid = st.selectbox("가상 상담 기록", ids, key="cid")
    live_run = False
    if not demo and U.api_key_present():
        live_run = st.button("이 상담 실시간 추출 실행 (API 호출·비용 발생)")
    v = U.extraction_view(cid, demo=demo or not live_run)
    run = v["run"]

    left, right = st.columns([2, 3])
    with left:
        st.subheader("상담 원문 (가상)")
        st.text(v["text"])
    with right:
        st.subheader("AI 추출 결과")
        label = run["display_label"]
        if run["source"] == "cache":
            st.info(f"**{label}** — {run['meta'].get('created_at')} 실제 API 호출 결과 (모델 {run['meta'].get('model_served')})")
        elif run["source"] == "live":
            st.success(f"**{label}**")
        else:
            st.warning(f"**{label}** — {'; '.join(n for n in run['notes'] if n)}. "
                       "API 키를 설정하고 `python scripts/run_m4.py --live` 를 실행하면 결과가 저장됩니다.")
        if run["extraction"]:
            items = run["extraction"]["items"]
            checks = v["validation"]["items"]
            df = pd.DataFrame([{
                "항목": v["field_labels"].get(it["field"], it["field"]), "값": it["value"] or "(없음)",
                "단위": it["unit"], "월/연": it["period"], "세전/세후": it["tax_basis"], "범위": it["scope"],
                "status": it["status"], "원문 근거": " / ".join(it["evidence"]),
                "검증": "OK" if c["valid"] and not c["warnings"] else "; ".join(c["errors"] + c["warnings"]),
                "추가 질문": it["follow_up_question"]} for it, c in zip(items, checks)])
            st.dataframe(df, hide_index=True, width="stretch")
            st.caption(f"원문 근거 검증 통과 {v['validation']['n_valid']}/{v['validation']['n_items']}")
        for a in v["quit_alerts"]:  # 상담 추출 caregiver_quit_intent → 조기경보 R7
            st.error(f"**경보 R7 {a['title']}** — {a['cause']}  \n다시 분석: {', '.join(a['reanalyze_inputs'])}")

        st.subheader("누나·어머니 분담 정보 타임라인 (상담 차수 순)")
        tl = U.contribution_timeline()
        st.dataframe(pd.DataFrame([{"상담": r["consultation"], "일시": r["date"], "누구": r["who"], "내용": r["summary"],
                                    "status": r["status"], "증빙 확인": "예" if r["evidence_verified"] else "아니오",
                                    "입력 승인": "예" if r["input_approved"] else "아니오"} for r in tl]),
                     hide_index=True, width="stretch")
        st.caption("입력 미승인이면 S1(분담 0), 승인 가정이면 S3, 2028 변화면 S5. confirmed = 상담에서 명확히 진술됨 — "
                   "증빙 확인·계산 입력 승인은 사람이 따로 한다.")

        st.subheader("사람 정답")
        st.caption(f"상태: {v['answer_status']}")
        if v["answer"]:
            st.dataframe(pd.DataFrame([{
                "항목": v["field_labels"].get(it["field"], it["field"]), "값": it["value"] or "(없음)",
                "단위": it["unit"], "월/연": it["period"], "범위": it["scope"], "status": it["status"],
                "bound": it.get("bound") or "-", "합의": it.get("agreement") or "-",
                "시점(원문 → 환산)": "; ".join(f"{it[k]} → {n}" for k, n in v["normalized"][i].items() if it.get(k)) or "-",
                "추가 질문": it["follow_up_question"]} for i, it in enumerate(v["answer"]["items"])]),
                hide_index=True, width="stretch")

    st.divider()
    st.subheader("미확정 입력 → 사람이 승인한 시나리오 가정")
    hh = U.load_household()
    with st.expander("계산에 쓰이는 미확정·가정 항목 (status)"):
        st.dataframe(pd.DataFrame(U.unconfirmed_inputs(hh)), hide_index=True, width="stretch")
    st.caption("여기서 입력한 분담액은 고객 원본을 바꾸지 않고, 화면 ②에서 '화면에서 입력한 가정'을 고를 때만 쓰입니다. "
               "검토자 이름과 승인 체크가 없으면 0으로 계산됩니다 (confirmed로 바꾸지 않음).")
    with st.form("assumption_form"):
        c1, c2, c3 = st.columns(3)
        sib = c1.number_input("누나 월 분담 (만원)", min_value=0, max_value=500, value=int(st.session_state.get("ui_sibling") or 0))
        mom = c2.number_input("어머니 연금 중 돌봄비 (만원/월)", min_value=0, max_value=500,
                              value=int(st.session_state.get("ui_mother") or 0))
        reviewer = c3.text_input("검토자 (사람)", value=st.session_state.get("ui_reviewer", ""))
        approved = st.checkbox("상담 원문을 확인했고, 이 값을 시나리오 가정으로 승인합니다",
                               value=st.session_state.get("ui_approved", False))
        if st.form_submit_button("가정 저장"):
            for key, new in (("ui_sibling", sib), ("ui_mother", mom), ("ui_reviewer", reviewer), ("ui_approved", approved)):
                old = st.session_state.get(key)
                if old != new:
                    U.record_edit(key, old, new, reviewer or "(미입력)", "화면 ① 시나리오 가정")
                st.session_state[key] = new
            st.success("저장했습니다. 변경 이력이 outputs/ui_edit_history.jsonl 에 남습니다.")
    hist = U.read_history()
    if hist:
        with st.expander(f"변경 이력 ({len(hist)}건)"):
            st.dataframe(pd.DataFrame(hist[::-1]), hide_index=True, width="stretch")


# ---------- 화면 ② ----------

def cash_chart(rows: list[dict]) -> alt.Chart:
    df = pd.DataFrame(rows)
    df["date"] = pd.to_datetime(df["month"] + "-01")
    long = df.melt(id_vars=["date", "month"], value_vars=["월말 현금", "최소 유동성"], var_name="구분", value_name="만원")
    color = alt.Color("구분:N", scale=alt.Scale(domain=["월말 현금", "최소 유동성"], range=[C_CASH, C_MIN]),
                      legend=alt.Legend(orient="top", title=None))
    lines = alt.Chart(long).mark_line(strokeWidth=2).encode(
        x=alt.X("date:T", title=None, axis=alt.Axis(format="%Y", grid=False)),
        y=alt.Y("만원:Q", title="만원", axis=alt.Axis(gridOpacity=0.3)),
        color=color, tooltip=[alt.Tooltip("month:N", title="월"), "구분:N", alt.Tooltip("만원:Q", format=",.0f")])
    layers = [lines]
    bad = df[~df["liquidity_ok"]]
    if len(bad):
        first = bad.iloc[[0]].assign(label="첫 유동성 위반 " + bad.iloc[0]["month"])
        layers += [alt.Chart(first).mark_rule(color=C_CRIT, strokeDash=[4, 3]).encode(x="date:T"),
                   alt.Chart(first).mark_text(color=C_CRIT, align="left", dx=4, dy=-8).encode(
                       x="date:T", y=alt.value(12), text="label:N")]
    return alt.layer(*layers).properties(height=320)


def threshold_chart(by_duration: list[dict], net: float) -> alt.Chart:
    df = pd.DataFrame(by_duration).dropna()
    df["기간"] = df["기간"].str.replace("(2041-12까지)", "", regex=False)
    bars = alt.Chart(df).mark_bar(color=C_CASH, cornerRadiusEnd=4, size=22).encode(
        y=alt.Y("기간:N", sort=None, title=None, axis=alt.Axis(labelLimit=120)),
        x=alt.X("임계점(만원/월):Q", title="감당 가능한 월 최대 순돌봄비 (만원)"),
        tooltip=["기간:N", "임계점(만원/월):Q"])
    text = bars.mark_text(align="left", dx=4, color="#333").encode(text="임계점(만원/월):Q")
    rule = alt.Chart(pd.DataFrame({"x": [net]})).mark_rule(color=C_MIN, strokeWidth=2).encode(
        x="x:Q", tooltip=[alt.Tooltip("x:Q", title="선택 시나리오 첫 달 순부담", format=",.1f")])
    return alt.layer(bars, text, rule).properties(height=180)


def screen_shock():
    st.header("② 재무진단·돌봄 충격 — 엔진 A·B·C")
    c = st.columns(4)
    paths = U.path_options()
    path = c[0].selectbox("교육 경로", list(paths), format_func=paths.get, key="edu_path")
    mode = c[1].selectbox("돌봄 방식", [U.HOME, U.FACILITY], format_func=U.MODE_LABEL.get, key="mode")
    base_dur = U.build_household().scenario_settings["base_duration_months"]  # 기본 돌봄기간 (팀 확정표 1차: 36개월)
    dur_label = c[2].selectbox("돌봄 기간 (가정)", list(U.DURATIONS), key="dur",
                               index=list(U.DURATIONS.values()).index(base_dur),
                               help=duration_note(base_dur) + ". 평균 생존기간 자료(516.2일)는 참고 자료(2차 자료, 연구 대상·기간에 따라 다름)일 뿐")
    share = c[3].selectbox("가족 분담 반영", U.SHARE_MODES, key="share")
    s, dv, dv0 = shock(path, mode, U.DURATIONS[dur_label], share, st.session_state.get("ui_sibling"),
                  st.session_state.get("ui_mother"), st.session_state.get("ui_reviewer", ""),
                  st.session_state.get("ui_approved", False))
    k, k0 = dv["kpi"], dv0["kpi"]
    st.caption(f"재무진단 기준: **선택한 돌봄 시나리오({U.MODE_LABEL.get(mode, mode)}·{dur_label}) 첫 달, 돌봄비 순부담 포함**. "
               f"지표 아래 변화값은 돌봄 없음(S0) 대비 — S0 가계수지상태지표 {k0['household_balance']:.2%}, "
               f"비상예비자금지표 {k0['emergency_months']:.2f}개월, 투자자산 → 현금 이동 "
               f"{dv0['diagnosis']['min_liquidity']['moved_from_investments']:,.2f}만원")
    m = st.columns(4)
    m[0].metric("순자산 (2026-11)", won(k["net_worth"]))
    m[1].metric("월 순수입", won(k["income_net"]))
    m[2].metric("가계수지상태지표", f"{k['household_balance']:.2%}",
                delta=f"{(k['household_balance'] - k0['household_balance']) * 100:+.2f}%p (S0 대비)", delta_color="inverse",
                help="월 총지출(돌봄비 순부담 포함) / 월 순수입, 100% 이하 (교재 64쪽)")
    m[3].metric("비상예비자금지표", f"{k['emergency_months']:.2f}개월",
                delta=f"{k['emergency_months'] - k0['emergency_months']:+.2f}개월 (S0 대비)",
                help="현금성자산 / 월 총지출(돌봄비 순부담 포함), 3~6개월 (교재 65쪽)")
    liq, plan = dv["diagnosis"]["min_liquidity"], dv["diagnosis"]["execution_plan"][0]
    q = st.columns(4)
    q[0].metric(f"최소 유동성 ({liq['month']})", won(liq["required"]), help=liq["formula"] + " — " + liq["basis"])
    q[1].metric("현금만으로 부족", won(liq["shortfall_vs_opening_cash"]), help=f"현금 {won(liq['cash_opening'])} 기준")
    q[2].metric("투자자산 → 현금 이동", f"{liq['moved_from_investments']:,.2f}만원", help="엔진이 그달 수입·지출 후 부족분을 옮긴 금액")
    q[3].metric("필수지출 항목", f"{len(liq['essential_items'])}개 + 주담대",
                help=", ".join(f"{i['name']} {i['monthly']:,.2f}" for i in liq["essential_items"]))
    st.info(f"**실행안 1번** — {plan['text']}  \n{plan['why']}  \n계산식: {liq['formula']}  \n판정 기준: {liq['rule']}")
    with st.expander("가계수지상태지표 계산식과 현금흐름 원장 대조 (교재 59·61·64쪽)"):
        comp = next(r for r in dv["diagnosis"]["ratios"] if r["key"] == "household_balance")["spending_components"]
        lc = dv["diagnosis"]["ledger_check"]
        st.markdown(f"월 총지출 = {comp['formula']}")
        st.dataframe(pd.DataFrame([
            {"원장": "세후 소득", "금액": round(lc["income_net"], 2)},
            {"원장": "− 월 총지출", "금액": round(lc["total_spending"], 2)},
            {"원장": "− 대출 원금상환", "금액": round(lc["debt_principal"], 2)},
            {"원장": "− 저축(적립)", "금액": round(lc["savings"], 2)},
            {"원장": "= 순현금흐름 (원장)", "금액": round(lc["ledger_net_cashflow"], 2)},
            {"원장": "엔진 현금 잔액 변화", "금액": round(lc["engine_cash_change"], 2)}]), hide_index=True)
        st.caption("일치" if lc["ok"] else "불일치 — 엔진 점검 필요")

    st.subheader("돌봄 충격 판정")
    first, th = s["care_first_month"], s["threshold"]["value"]
    r = st.columns(4)
    r[0].metric("첫 달 고객 순부담", won(first["net"]), help=f"총부담 {won(first['gross_burden'])} − 반영 분담 {won(first['contributions_used'])}. "
                f"기존 가계 대비 추가 현금유출 {won(s['additional_outflow_first_month'])} (어머니 용돈 흡수 반영)")
    r[1].metric("임계점 (같은 조건)", won(th) if th is not None else "-", help="가구가 감당 가능한 월 최대 순돌봄비. 가족 분담과 무관")
    r[2].metric("판정 (전체 경로)", s["verdict"])
    mm = s["max_months"]
    r[3].metric("기간 임계점", mm["label"] if mm.get("censored") else f"{mm['value']}개월",
                help=(mm.get("note", "") + ". " + mm.get("long_term_reference_note", "")) if mm.get("censored") else None)
    if s["goals"]["events"]:
        st.error("위반: " + " / ".join(f"{e['month']} {e['detail']}" for e in s["goals"]["events"]))
    if s["used"]:
        st.caption("분담 반영: " + ", ".join(f"{u['who']} 월 {u['monthly']:.0f}만원 ({u['status']}, 사람 승인 가정)" for u in s["used"]))
    if s["excluded"]:
        st.caption("미확정이라 0으로 계산: " + ", ".join(f"{x['who']}({x['status']})" for x in s["excluded"]))
    st.caption(s["suitability_note"])

    g1, g2 = st.columns([3, 2])
    with g1:
        st.markdown("**월말 현금 vs 최소 유동성** (투자·연금계좌 보충 후, 주택 제외)")
        st.altair_chart(cash_chart(s["rows"]), width="stretch")
    with g2:
        st.markdown("**돌봄 기간별 임계점**")
        st.altair_chart(threshold_chart(s["by_duration"], first["net"]), width="stretch")
        st.caption(f"파란 막대 = 기간별 임계점, 주황 세로선 = 선택 시나리오 첫 달 순부담 {first['net']:,.1f}만원. "
                   "기간이 길수록 감당 가능한 월 금액이 줄어듭니다.")
        lt = s["long_term"]
        st.markdown("**2041 이후 장기 노후자금** (배우자 90·95세)")
        st.dataframe(pd.DataFrame([{"기준": f"배우자 {h['spouse_age']}세", "필요(현재가치)": round(h["required_pv_at_as_of"]),
                                    "가용": round(lt["available_assets"]), "판정": ok(h["ok"]),
                                    "고갈 예상": h["depletion_month"] or "-"} for h in lt["horizons"]]),
                     hide_index=True, width="stretch")
    with st.expander("돌봄비 구성 (첫 달)"):
        st.dataframe(pd.DataFrame([{k: (round(v, 2) if isinstance(v, float) else v) for k, v in first.items()}]),
                     hide_index=True, width="stretch")
    with st.expander("AFPK 재무비율 (교재 쪽수)"):
        st.dataframe(pd.DataFrame([{"지표": x["name"], "산식": x["formula"],
                                    "값": "-" if x["value"] is None else (f"{x['value']:.1f}개월" if x["key"] == "emergency_fund" else f"{x['value']:.1%}"),
                                    "기준": x["guideline"], "판정": ok(x["ok"]), "쪽": x["page"]}
                                   for x in dv["diagnosis"]["ratios"]]), hide_index=True, width="stretch")
    with st.expander("월별 데이터 (표)"):
        st.dataframe(pd.DataFrame(s["rows"]).round(1), hide_index=True, width="stretch")


# ---------- 화면 ③ ----------

def screen_compare():
    st.header("③ 대안 비교·검증·경보 — 엔진 D · 독립 검증기")
    st.caption("시나리오 S0~S8과 대안은 고객 원본 데이터(기본 교육 경로) 기준입니다. 최종 선택은 재무설계사와 고객이 합니다.")
    scen, alts = scenarios_and_alts()
    st.subheader("시나리오 S0~S8")
    st.dataframe(pd.DataFrame([{
        "ID": o["id"], "시나리오": o["name"], "돌봄": o["care_mode"], "첫 달 순부담": round(o["net_burden_first_month"], 1),
        "추가 현금유출": round(o["additional_outflow_first_month"], 1),
        "임계점": "-" if o["threshold_same_condition"] is None else str(o["threshold_same_condition"]),
        "판정(전체 경로)": verdict(o), "교육": ok(o["education_ok"]), "은퇴": ok(o["retirement_ok"]),
        "유동성": ok(o["liquidity_ok"]), "첫 위반": o["first_violation_month"] or "-",
        "장기 95세": ok(o["long_term_95_ok"]), "보충 없이(참고)": ok(o["goals_met_without_refill"]),
        "가정 기반": "가정 기반" if o["assumption_based"] else ""}
        for o in scen.values()]), hide_index=True, width="stretch")

    st.subheader("재설계 대안 (A1~A5, 간병퇴직 S8에는 A6 추가)")
    base = st.selectbox("기준 시나리오", list(ALT_BASES), format_func=lambda b: f"{b} {scen[b]['name']}", key="alt_base")
    st.dataframe(pd.DataFrame([{
        "대안": a["name"], "판정": verdict(a), "임계점": a["threshold_same_condition"],
        "교육": ok(a["education_ok"]), "은퇴": ok(a["retirement_ok"]), "유동성": ok(a["liquidity_ok"]),
        "제약 위반": ", ".join(a["constraint_violations"]) or "없음",
        "조정·포기 목표": "; ".join(a["goals_adjusted_or_given_up"]) or "-",
        "추가 조건": "; ".join(a["additional_conditions"]),
        "비고": "조건부(기본 권고 제외)" if a["conditional_not_default_recommendation"] else ("가정 기반" if a["assumption_based"] else "")}
        for a in alts[base]]), hide_index=True, width="stretch")
    st.info(scen[base]["care_suitability_note"])

    cg = caregiver_comparison()
    st.subheader(f"간병퇴직(S8, 고위험 스트레스 시나리오) vs 근로 유지 대안(S1·A7·A8) — {cg['label']}")
    st.dataframe(pd.DataFrame([{
        "ID": r["id"], f"{cg['label']} 근로": r["work"],
        "주말 간병인(일)": r["weekend_caregiver_days"], "첫 달 순돌봄비": round(r["net_burden_first_month"], 1),
        "추가 현금유출": round(r["additional_outflow_first_month"], 1),
        "교육": ok(r["education_ok"]), "은퇴": ok(r["retirement_ok"]), "유동성": ok(r["liquidity_ok"]),
        "첫 위반": r["first_violation_month"] or "-", "2041-12 은퇴자산": round(r["retirement_assets_2041_12"]),
        "90세 장기 여유": round(r["long_term_surplus_spouse_90"]), "95세 장기 여유": round(r["long_term_surplus_spouse_95"]),
        "국민연금(2026 가치)": round(r["spouse_nps_monthly_2026"], 2), "퇴직급여(세전)": round(r["spouse_db_lump_sum_gross"])}
        for r in cg["rows"]]), hide_index=True, width="stretch")
    q = cg["earliest_quit"]
    st.markdown(f"- 돈으로 사는 돌봄의 상한: 월 순돌봄비 **{cg['purchase_care_threshold']}만원** 이하면 간병퇴직 없이 목표 충족 "
                f"(S1 조건 금액 임계점)\n- 퇴직 시점 임계점: {cg['label']}가 **{q['value']} 이후** 퇴직하면 충족"
                + (f" — 돌봄 종료월({q['care_end_month']}) 뒤라 돌봄 기간 중 퇴직은 목표 미충족" if q.get("after_care_ends") else ""))
    st.caption("반영하지 않은 것: " + "; ".join(cg["not_reflected"]) + ". 최종 선택은 가족·재무설계사.")

    rep = audit_report(use_llm=(not demo) and U.api_key_present())
    s = rep["summary"]
    st.subheader("독립 검증 (설계서 Ⅶ-1)")
    st.caption(f"시나리오·대안 {s['n_cases']}건 × 체크리스트 — 검증 {s['n_checks']}건 중 실패 {s['n_failed']}건")
    agg = {}
    for k in rep["household_checks"] + [k for c in rep["cases"].values() for k in c["checks"]]:
        a = agg.setdefault(k["id"], {"ID": k["id"], "항목": k["name"].split(" (")[0], "통과": 0, "전체": 0})
        a["전체"] += 1
        a["통과"] += k["passed"]
    st.dataframe(pd.DataFrame([{**a, "결과": "✅ 전체 통과" if a["통과"] == a["전체"] else "❌ 실패 있음"}
                               for a in sorted(agg.values(), key=lambda x: x["ID"])]), hide_index=True,
                 width="stretch")

    sid = st.selectbox("경보·설명을 볼 시나리오", list(scen), index=1, format_func=lambda x: f"{x} {scen[x]['name']}",
                       key="alert_sid")
    case = rep["cases"][sid]
    a1, a2 = st.columns(2)
    with a1:
        st.subheader("조기경보 (AFPK 6단계 모니터링)")
        if case["alerts"]:
            st.dataframe(pd.DataFrame([{"규칙": a["rule"], "긴급도": a["urgency"], "예상 시점": a["month"] or "-",
                                        "내용": a["title"], "원인": a["cause"],
                                        "다시 분석할 입력값": ", ".join(a["reanalyze_inputs"])} for a in case["alerts"]]),
                         hide_index=True, width="stretch")
            st.caption("긴급도는 예상 시점까지 남은 시간 기준(12개월 이내 high). borderline = 첫 달 기준 초과·전체 경로 충족.")
        else:
            st.write("경보 없음")
    with a2:
        st.subheader("설명")
        e = case["explanation"]
        src = {"template": "템플릿 설명", "cache": "저장된 결과 재생", "live": "실시간 AI 설명"}[e["source"]]
        st.caption(f"{src} · 금액 일치 검사 {'통과' if e['check']['ok'] else '불일치'} "
                   f"(숫자 {e['check']['n_numbers']}개·연월 {e['check']['n_months']}개 대조)")
        st.markdown(e["text"].replace("\n", "  \n"))

    st.subheader("교육 경로 민감도 (S0~S8과 별도)")
    st.dataframe(pd.DataFrame([{
        "경로": r["label"], "입학": r["entry_year"], "휴학": r["leave"] or "-", "마지막 등록금": r["last_tuition"],
        "가구주 은퇴 후 납부": "예" if r["tuition_after_head_retirement"] else "아니오",
        "은퇴까지 남은 개월": r["months_last_tuition_to_head_retirement"], "재수비용 합계": round(r["retake_cost_total"]),
        "S0 목표": ok(r["s0_goals_met"]), "S1 판정": ok(r["s1_goals_met"]), f"임계점({r['threshold_duration_months']}개월)": r["threshold_base"],
        "변화": r["threshold_change_vs_base"]} for r in edu_sensitivity()]), hide_index=True, width="stretch")


{SCREENS[0]: screen_consultation, SCREENS[1]: screen_shock, SCREENS[2]: screen_compare}[screen]()
