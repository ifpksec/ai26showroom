"""보고서용 그림·표 재료 (docs/tasks_2026-10-30.md T1~T3).

원칙: 그림·표의 숫자는 엔진 출력에서만 가져온다. 손으로 입력하지 않는다.
- 이미 `outputs/*.json`에 있는 값(시나리오 결과, 임계점, 민감도, S8 비교)은 그 파일에서 읽는다.
- `outputs/`에 없는 시계열(S1·S8 월별, 임계점 곡선, 퇴직월별 결과)은 엔진을 돌려 `outputs/report/fig_*.csv`로 저장하고,
  그림은 그 CSV만 읽어 그린다.
- `cross_check()`가 그림 CSV·캡션·표의 숫자를 엔진 출력 파일과 자동 대조한다.
"""
from __future__ import annotations

import csv
import json
import re
from pathlib import Path

from . import months as M
from .model import ROOT, Household

OUT = ROOT / "outputs"
REPORT = OUT / "report"


def load_json(name: str) -> dict:
    return json.loads((OUT / name).read_text(encoding="utf-8"))


def write_csv(path: Path, rows: list[dict]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    with open(path, "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0]))
        w.writeheader()
        for r in rows:
            w.writerow({k: round(v, 4) if isinstance(v, float) else v for k, v in r.items()})


def read_csv(path: Path) -> list[dict]:
    with open(path, encoding="utf-8-sig") as fh:
        return list(csv.DictReader(fh))


# ---------- T1 그림 데이터 (엔진 → CSV) ----------

def fig1_data(hh: Household) -> list[dict]:
    """월별 유동자산(현금 + 투자자산) S0/S1/S8 + 최소 유동성선 + 등록금 납부월."""
    from .care import net_path
    from .cashflow import simulate
    from .scenarios import build_scenarios
    cases = build_scenarios(hh)
    out = []
    for sid in ("S0", "S1", "S8"):
        c = cases[sid]
        rows = simulate(c.hh, net_path(c.hh, c.care) if c.care else None).rows
        for r in rows:
            out.append({"scenario": sid, "month": r["month"], "liquid_assets": r["cash_end"] + r["investments_end"],
                        "cash_end": r["cash_end"], "investments_end": r["investments_end"],
                        "min_liquidity": r["min_liquidity"], "liquidity_ok": r["liquidity_ok"],
                        "tuition_due": r["tuition_due"], "net_care": r["extra_outflow"]})
    return out


def fig2_data(hh: Household, durations=(36, 60, 120), step: int = 5, c_max: int = 400) -> list[dict]:
    """월 순돌봄비(돌봄 시작연도, 매년 3% 증가) 격자별 2041-12 은퇴자산(세후 가용)과 목표 충족 여부."""
    from .stress import constant_path, evaluate
    start, g = hh.start, hh.assumptions.care_cost_growth
    out = []
    for d in durations:
        for c in range(0, c_max + 1, step):
            ev = evaluate(hh, constant_path(c, start, d, g))
            out.append({"duration": d, "net_care": c, "retirement_assets_2041_12": ev["summary"]["retirement_financial_assets"],
                        "goals_met": ev["goals_met"], "first_violation_month": ev["first_violation_month"] or ""})
    return out


def fig3_data(hh: Household) -> list[dict]:
    """부인 퇴직월(근로 마지막 달)별 결과 — 돌봄비는 S8 구조(주말 간병인 0일) 고정."""
    from .care import net_path
    from .scenarios import build_scenarios
    from .stress import evaluate, with_caregiver_quit
    ss = hh.scenario_settings
    who, first = ss["caregiver_quit_person"], M.parse(ss["caregiver_quit_month"])
    sc = build_scenarios(hh)["S8"].care
    f = net_path(hh, sc)
    out = []
    for q in range(first, hh.persons[who].normal_last_work_month + 1):
        ev = evaluate(with_caregiver_quit(hh, who, q), f)
        out.append({"quit_month": M.fmt(q), "retirement_assets_2041_12": ev["summary"]["retirement_financial_assets"],
                    "retirement_target_2041_12": ev["summary"]["retirement_target"],
                    "goals_met": ev["goals_met"], "first_violation_month": ev["first_violation_month"] or ""})
    return out


def fig4_data() -> list[dict]:
    """S1 vs A7 vs A8 vs S8 비교 (outputs/s8_caregiver_quit.json)."""
    rows = {r["id"]: r for r in load_json("s8_caregiver_quit.json")["rows"]}
    items = [("retirement_assets_2041_12", "2041-12 은퇴자산"), ("spouse_nps_monthly_2026", "부인 국민연금 월액(2026 가치)"),
             ("spouse_db_lump_sum_gross", "부인 퇴직금(세전)"), ("long_term_surplus_spouse_90", "배우자 90세 장기 여유")]
    return [{"item": k, "label": lab, **{sid: rows[sid][k] for sid in FIG4_IDS}} for k, lab in items]


FIG4_IDS = ("S1", "A7", "A8", "S8")


def fig5_data() -> list[dict]:
    """민감도: 변형별 금액 임계점 변화 (outputs/sensitivity.json, 기준 = base)."""
    rows = load_json("sensitivity.json")
    base = next(r for r in rows if r["key"] == "base")
    return [{"key": r["key"], "label": r["label"], "threshold": r["threshold_base_duration"],
             "base_threshold": base["threshold_base_duration"], "change": r["threshold_change"],
             "flips": "|".join(r["flips"])} for r in rows if r["key"] != "base"]


M4_METRICS = (("field_recall", "항목 회수율"), ("value_accuracy", "값 정확도"), ("status_accuracy", "status 정확도"),
              ("period_accuracy", "월/연 정확도"), ("tax_basis_accuracy", "세전/세후 정확도"),
              ("scope_accuracy", "범위(scope) 정확도"), ("bound", "경계(bound) 정확도"),
              ("evidence_valid_rate", "원문 근거 통과율"))


def m4_facts() -> dict:
    """실제 추출(outputs/m4_extraction_report.json) 원래 지표 + 보정 지표(outputs/m4_adjusted_metrics.json)."""
    rep = load_json("m4_extraction_report.json")
    adj = load_json("m4_adjusted_metrics.json")
    o = rep["evaluation"]["overall"]
    return {"overall": o, "adjusted": adj["adjusted"], "categories": adj["category_counts"],
            "final_categories": adj.get("final_category_counts", {}), "changed": adj.get("human_changed", []),
            "stages": load_json("m4_stages.json"),
            "holdout": load_json("holdout_comparison.json") if (OUT / "holdout_comparison.json").exists() else None,
            "unsupported_numbers": sum(u["numeric"] for u in adj["unsupported_numbers"]),
            "validation_errors": len(adj["unsupported_numbers"]), "n_answers": len(rep["answers_used"]),
            "model": rep["model"], "mode": rep["mode"]}


def fig6_data() -> list[dict]:
    """지표 3단계 (outputs/m4_stages.json): ① 원래 ② 보정 ③ 최종(정답 v5; 재승인 전이면 승인 대기). 잘못된 확정률은 그림 상자로."""
    st = load_json("m4_stages.json")
    ho = holdout_dims()
    return [{"key": r["key"], "label": r["label"], "original_pct": round(r["original"] * 100, 1),
             "adjusted_pct": round(r["adjusted"] * 100, 1), "final_pct": round(r["final"] * 100, 1),
             "holdout_pct": round(ho[r["key"]] * 100, 1) if r["key"] in ho else "",
             "adjusted_applied": r["adjusted_applied"], "final_status": st["final_status"]}
            for r in st["rows"] if r["key"] != "false_confirmation_rate"]


def holdout_dims() -> dict:
    """미공개 1회 평가 결과(outputs/holdout_comparison.json) — 채점한 차원만. 없으면 빈 dict."""
    p = OUT / "holdout_comparison.json"
    if not p.exists():
        return {}
    return {d["key"]: d["holdout"] for d in json.loads(p.read_text(encoding="utf-8"))["dimensions"]}


def fig2_points() -> list[dict]:
    """fig2 위 시나리오 점: S1·S3·S2(시설)는 outputs/m3_results.json, S1+는 outputs/s8_caregiver_quit.json."""
    sc = load_json("m3_results.json")["scenarios"]
    s8 = {r["id"]: r for r in load_json("s8_caregiver_quit.json")["rows"]}
    pts = [{"id": sid, "label": lab, "net_care": sc[sid]["net_burden_first_month"],
            "retirement_assets_2041_12": sc[sid]["retirement_assets_2041_12"], "goals_met": sc[sid]["goals_met"]}
           for sid, lab in (("S1", "S1 재가"), ("S3", "S3 분담 가정"), ("S2", "S2 시설"))]
    pts.insert(1, {"id": "S1+", "label": "S1+ 주말 전부", "net_care": s8["S1+"]["net_burden_first_month"],
                   "retirement_assets_2041_12": s8["S1+"]["retirement_assets_2041_12"], "goals_met": s8["S1+"]["goals_met"]})
    return pts


def build_fig_data(hh: Household) -> dict[str, list[dict]]:
    data = {"fig1_liquidity": fig1_data(hh), "fig2_threshold": fig2_data(hh), "fig2_points": fig2_points(),
            "fig3_quit_timing": fig3_data(hh), "fig4_s1_vs_s8": fig4_data(), "fig5_sensitivity": fig5_data(),
            "fig6_extraction": fig6_data()}
    for name, rows in data.items():
        write_csv(REPORT / f"{name}.csv", rows)
    return data


def key_facts() -> dict:
    """캡션·표·모니터링 계획에서 쓰는 단일 값들 (모두 outputs/*.json에서)."""
    m2 = load_json("m2_stress_results.json")
    m3 = load_json("m3_results.json")["scenarios"]
    s8 = load_json("s8_caregiver_quit.json")
    m1 = load_json("m1_baseline_diagnosis.json")
    return {
        "threshold": {k: v["value"] for k, v in m2["thresholds"].items()},
        "binding_month": {k: v.get("first_violation_month_at_value_plus_1") for k, v in m2["thresholds"].items()},
        "scenarios": m3,
        "s8": s8,
        "retirement": m1["diagnosis"]["retirement"],
        "head_retirement_month": M.fmt(M.parse(m1["diagnosis"]["retirement"]["head_last_work_month"]) + 1),
        "debt_free_month": m1["diagnosis"]["debt_burden"]["debt_free_month"],
        "sensitivity": load_json("sensitivity.json"),
        "m4": m4_facts(),
    }


def _fmt(v: float, d: int = 1) -> str:
    return f"{v:,.{d}f}" if abs(v) < 1000 else f"{v:,.0f}"


def captions(facts: dict) -> tuple[str, dict]:
    """그림 캡션 초안. 반환: (마크다운, 캡션에 쓴 값 {이름: 값}) — 값은 전부 key_facts(outputs/*.json)에서."""
    sc, s8 = facts["scenarios"], facts["s8"]
    rows = {r["id"]: r for r in s8["rows"]}
    q = s8["earliest_quit"]
    th = facts["threshold"]
    sens = [r for r in facts["sensitivity"] if r["key"] != "base"]
    lo = min(sens, key=lambda r: r["threshold_base_duration"])
    hi = max(sens, key=lambda r: r["threshold_base_duration"])
    v = {
        "s8_first_violation": sc["S8"]["first_violation_month"], "head_retirement_month": facts["head_retirement_month"],
        "th36": th["36개월"], "th60": th["60개월"], "th120": th["120개월"], "bind36": facts["binding_month"]["36개월"],
        "s1_net": sc["S1"]["net_burden_first_month"], "s1x_net": rows["S1+"]["net_burden_first_month"],
        "s3_net": sc["S3"]["net_burden_first_month"], "s2_net": sc["S2"]["net_burden_first_month"],
        "s2r_net": sc["S2-R"]["rent_check"]["net_after_rent_2026_price"], "s2r_start": sc["S2-R"]["rent_check"]["rent_start"],
        "quit_th": q["value"], "care_end": q["care_end_month"], "quit_age": q["age_at_value"],
        "s1_assets": rows["S1"]["retirement_assets_2041_12"], "s8_assets": rows["S8"]["retirement_assets_2041_12"],
        "s1_nps": rows["S1"]["spouse_nps_monthly_2026"], "s8_nps": rows["S8"]["spouse_nps_monthly_2026"],
        "s1_db": rows["S1"]["spouse_db_lump_sum_gross"], "s8_db": rows["S8"]["spouse_db_lump_sum_gross"],
        "s1_lt90": rows["S1"]["long_term_surplus_spouse_90"], "s8_lt90": rows["S8"]["long_term_surplus_spouse_90"],
        "a7_assets": rows["A7"]["retirement_assets_2041_12"], "a8_assets": rows["A8"]["retirement_assets_2041_12"],
        "sens_lo": lo["threshold_base_duration"], "sens_lo_label": lo["label"],
        "sens_hi": hi["threshold_base_duration"], "sens_hi_label": hi["label"],
        "sens_base": next(r for r in facts["sensitivity"] if r["key"] == "base")["threshold_base_duration"],
        "flips": sum(bool(r["flips"]) for r in sens),
    }
    m4 = facts["m4"]
    o, cat, fcat, st = m4["overall"], m4["categories"], m4["final_categories"], m4["stages"]
    srow = {r["key"]: r for r in st["rows"]}
    v.update({
        "m4_n": m4["n_answers"], "m4_items": o["n_gold_items"], "m4_unconf": o["n_gold_unconfirmed"],
        **{f"m4_{k}_{i}": round(srow[k][s_] * 100, 1) for k in ("value_accuracy", "bound", "period_accuracy",
                                                                   "scope_accuracy", "status_accuracy")
           for i, s_ in ((1, "original"), (2, "adjusted"), (3, "final"))},
        "m4_fcr": round(o["false_confirmation_rate"] * 100, 1), "m4_unsup": m4["unsupported_numbers"],
        "m4_mm": sum(cat.values()), "m4_cat_a": cat.get("(가) AI 오류", 0), "m4_cat_b": cat.get("(나) 채점 기준 문제", 0),
        "m4_cat_c": cat.get("(다) 정답 자체 문제 의심", 0), "m4_fin_a": fcat.get("(가) AI 오류", 0),
        "m4_fin_b": fcat.get("(나) 채점 기준 문제", 0), "m4_fin_c": fcat.get("(다) 정답 자체 문제 의심", 0),
        "m4_changed": len(m4["changed"]), "m4_status": st["final_status"],
        **({f"ho_{d['key']}": round(d["holdout"] * 100, 1) for d in m4["holdout"]["dimensions"]}
           if m4["holdout"] else {}),
        **({"ho_n": m4["holdout"]["holdout"]["n_consultations"], "ho_items": m4["holdout"]["holdout"]["n_items"],
            "ho_unconf": m4["holdout"]["holdout"]["n_unconfirmed"], "ho_fc": m4["holdout"]["holdout"]["n_false_confirm"]}
           if m4["holdout"] else {}),
        "m4_bound_n1": st["attribute_counts_v4"]["bound"], "m4_bound_n2": int(st["adjusted_n"]["v4"]["bound"].split("/")[1]),
        "m4_bound_n3": int(st["adjusted_n"]["v5"]["bound"].split("/")[1]),
    })
    md = ["# 보고서 그림 캡션 초안", "", "숫자는 엔진 출력(`outputs/*.json`, `outputs/report/fig_*.csv`) 그대로. 단위 만원.", "",
          f"**그림 1. 월별 유동자산과 최소 유동성 (2026-11~2041-12).** 선은 월말 현금과 보충 재원인 투자자산의 합이다. "
          f"판정 기준은 하나다: 월말 CMA가 최소 유동성 이상이어야 하고, 부족하면 같은 달 투자자산을 CMA로 보충 이체한 뒤 판단한다 "
          f"(보충할 투자자산이 없으면 위반). "
          f"부인이 계속 일하는 S0·S1은 전 기간 최소 유동성을 지키지만, 간병퇴직을 선택할 경우의 고위험 스트레스 시나리오인 S8은 "
          f"{v['s8_first_violation']}에 처음 최소 유동성 아래로 떨어진다. 세로 점선은 등록금 납부월, "
          f"굵은 세로선은 가구주 은퇴({v['head_retirement_month']}부터 근로소득 0)다.", "",
          f"**그림 2. 월 순돌봄비에 따른 2041-12 은퇴자산과 금액 임계점.** 돌봄 시작연도 월 순돌봄비가 매년 3% 오른다고 "
          f"보고 돌봄기간별로 계산했다(36개월 = 재무설계 기본 계획기간, 명시적 가정 / 60·120개월 = 장기화 스트레스). 36개월이면 월 {v['th36']}만원까지 교육·은퇴·유동성을 모두 지키며"
          f"(한 단계 위에서는 {v['bind36']} 유동성이 먼저 깨짐), 60·120개월은 각각 {v['th60']}·{v['th120']}만원이다. "
          f"S1 재가(월 {_fmt(v['s1_net'])}), 주말 간병인을 주말 전부로 늘린 S1+(월 {_fmt(v['s1x_net'])}), "
          f"분담 가정 S3(월 {_fmt(v['s3_net'])}), 시설 S2(월 {_fmt(v['s2_net'])}) 모두 임계점 안쪽이다. "
          f"어머니 집 임대가 성사되는 조건부 S2-R은 {v['s2r_start']}부터 월 {_fmt(v['s2r_net'])}(2026 가격)로 줄어든다.", "",
          f"**그림 3. 부인 간병퇴직 시점별 2041-12 은퇴자산.** 돌봄비는 S8 구조(주말 간병인 0일)로 고정했다. "
          f"부인이 {v['quit_th']} 이후(만 {v['quit_age']}세)에 퇴직해야 모든 목표를 지키며, "
          + (f"이는 돌봄 종료월({v['care_end']})보다 뒤다. 즉 돌봄 기간 중 퇴직하면 어느 달이든 목표를 지키지 못한다."
             if q.get("after_care_ends") else
             f"돌봄 종료월({v['care_end']})보다 앞이다. 즉 돌봄이 시작된 뒤 {v['quit_th']} 전에 퇴직하면 목표를 지키지 못한다."),
          "",
          f"**그림 4. 부인의 근로 유지 방식별 비교 — S1(계속 근무·간병인 구매), A7(가족돌봄휴직), A8(근로시간 단축), "
          f"S8(간병퇴직).** S1 → S8: 2041-12 은퇴자산 "
          f"{_fmt(v['s1_assets'])} → {_fmt(v['s8_assets'])}만원, 부인 국민연금 월액(2026 가치) {_fmt(v['s1_nps'], 2)} → "
          f"{_fmt(v['s8_nps'], 2)}만원, 부인 퇴직금(세전) {_fmt(v['s1_db'])} → {_fmt(v['s8_db'])}만원, "
          f"배우자 90세 기준 장기 여유 {_fmt(v['s1_lt90'])} → {_fmt(v['s8_lt90'])}만원. 근로를 유지하는 가족돌봄휴직(A7)과 "
          f"근로시간 단축(A8)은 2041-12 은퇴자산 {_fmt(v['a7_assets'])}·{_fmt(v['a8_assets'])}만원으로 목표를 지킨다.", "",
          f"**그림 5. 가정 민감도(금액 임계점, 기준 {v['sens_base']}만원·36개월).** 물가·임금·수익률 ±1%p, 임금 동결, "
          f"국가장학금, 최소 노후생활비를 하나씩 바꿨다. 임계점은 {v['sens_lo_label']} {v['sens_lo']}만원에서 "
          f"{v['sens_hi_label']} {v['sens_hi']}만원 사이이며, S0·S1·S3 판정이 뒤집힌 변형은 {v['flips']}개다.", "",
          f"**그림 6. AI 상담정보 추출 정확도 — ① 원래 · ② 보정 · ③ 최종 (가상 상담 {v['m4_n']}건, 정답 "
          f"{v['m4_items']}항목).** ①은 사람 승인 정답 v4로 채점한 그대로, ②는 채점 기준만 보정(정답 bound가 비어 있고 값이 "
          f"숫자면 exact, 텍스트 값은 원문 포함관계), ③은 사람이 불일치 {v['m4_mm']}건을 원인별로 다시 판정해 정답 쪽 문제만 고친 "
          f"정답 v5에 ② 채점을 적용한 값이다({'정답 v5 사람 승인 완료' if v['m4_status'] == '승인 완료' else '승인 대기 — 사람 재승인 전'}). 값 정확도 {v['m4_value_accuracy_1']}% → "
          f"{v['m4_value_accuracy_2']}% → {v['m4_value_accuracy_3']}%, 경계(bound) {v['m4_bound_1']}% → {v['m4_bound_2']}% → "
          f"{v['m4_bound_3']}%(분모 {v['m4_bound_n1']}·{v['m4_bound_n2']}·{v['m4_bound_n3']}항목 — 7차 평가기는 정답에 적힌 bound만 채점하고, "
          f"②③은 정답 bound가 비고 값이 숫자면 exact로 본다), 범위(scope) {v['m4_scope_accuracy_1']}% → {v['m4_scope_accuracy_3']}%. 핵심 안전 지표인 "
          f"잘못된 확정률은 세 단계 모두 {v['m4_fcr']}%(정답이 미확정인 {v['m4_unconf']}항목 중 AI가 confirmed로 올린 항목 없음)이고, "
          f"원문에 없는 숫자는 {v['m4_unsup']}건이다. status {v['m4_status_accuracy_3']}%가 낮은 것은 AI가 미확정 쪽으로 "
          f"보수적으로 표시한 영향이 크다. 불일치 분류는 AI 1차 (가) {v['m4_cat_a']}·(나) {v['m4_cat_b']}·(다) {v['m4_cat_c']}건 → "
          f"사람 최종 (가) {v['m4_fin_a']}·(나) {v['m4_fin_b']}·(다) {v['m4_fin_c']}건이다(분류가 바뀐 {v['m4_changed']}건은 "
          f"모두 사람이 AI 오류로 판정). 검은 테두리 흰 막대는 추출 프롬프트를 동결한 뒤 팀원이 직접 쓴 미공개 상담 "
          f"{v['ho_n']}건({v['ho_items']}항목)을 1회 채점한 값이다(세전/세후·scope·속성은 정답 미기재로 미평가): field 회수율 "
          f"{v['ho_field_recall']}%, 값 {v['ho_value_accuracy']}%, 월/연 {v['ho_period_accuracy']}%, status "
          f"{v['ho_status_accuracy']}%, 원문 근거 {v['ho_evidence_valid_rate']}%, 잘못된 확정률 {v['ho_false_confirmation_rate']}%"
          f"(미확정 {v['ho_unconf']}항목 중 {v['ho_fc']}항목). 개발셋보다 회수율·status가 낮다 — 정답 쪽 항목 분할(other)과 "
          f"AI의 보수적 status 표시가 주된 원인이다(AI 1차 분류, `docs/holdout_mismatch_review.md`). 개발셋 {v['m4_n']}건·미공개 {v['ho_n']}건 "
          "규모의 기능 검증이며 일반화 목적이 아니다.", ""]
    return "\n".join(md), v


def cross_check(facts: dict | None = None) -> list[dict]:
    """그림 CSV·캡션 숫자를 엔진 출력 파일과 자동 대조. 항목마다 {check, ok, detail}."""
    from .explain import check_amounts
    facts = facts or key_facts()
    out = []

    def add(name, ok, detail=""):
        out.append({"check": name, "ok": bool(ok), "detail": detail})

    f1 = read_csv(REPORT / "fig1_liquidity.csv")
    base = {r["month"]: r for r in read_csv(OUT / "m1_baseline_cashflow.csv")}
    s0 = [r for r in f1 if r["scenario"] == "S0"]
    add("fig1 S0 유동자산 = m1_baseline_cashflow.csv 현금+투자 (전 월)",
        len(s0) == len(base) and all(abs(float(r["liquid_assets"]) - float(base[r["month"]]["cash_end"])
                                         - float(base[r["month"]]["investments_end"])) < 0.02 for r in s0), f"{len(s0)}개월")
    add("fig1 S0 최소 유동성 = m1_baseline_cashflow.csv",
        all(abs(float(r["min_liquidity"]) - float(base[r["month"]]["min_liquidity"])) < 0.02 for r in s0))
    sc = facts["scenarios"]
    for sid in ("S0", "S1", "S8"):
        first = next((r["month"] for r in f1 if r["scenario"] == sid and r["liquidity_ok"] == "False"), None)
        liq = next((e["month"] for e in sc[sid]["events"] if e["goal"] == "liquidity"), None)
        add(f"fig1 {sid} 첫 유동성 위반월 = m3_results.json", first == liq, f"{first} / {liq}")
    f2 = read_csv(REPORT / "fig2_threshold.csv")
    for d in (36, 60, 120):
        t = facts["threshold"][f"{d}개월"]
        rs = [r for r in f2 if int(r["duration"]) == d]
        last_ok = max(float(r["net_care"]) for r in rs if r["goals_met"] == "True")
        first_bad = min(float(r["net_care"]) for r in rs if r["goals_met"] == "False")
        add(f"fig2 {d}개월 곡선 경계가 m2 임계점 {t}을 감쌈", last_ok <= t < first_bad, f"충족 {last_ok} ≤ {t} < 미충족 {first_bad}")
    s8rows = {r["id"]: r for r in facts["s8"]["rows"]}
    for p in read_csv(REPORT / "fig2_points.csv"):
        src = s8rows["S1+"] if p["id"] == "S1+" else sc[p["id"]]
        add(f"fig2 점 {p['id']} = 엔진 출력", abs(float(p["net_care"]) - src["net_burden_first_month"]) < 1e-3
            and abs(float(p["retirement_assets_2041_12"]) - src["retirement_assets_2041_12"]) < 0.01)
    f3 = read_csv(REPORT / "fig3_quit_timing.csv")
    q = facts["s8"]["earliest_quit"]
    first_ok = next(r["quit_month"] for r in f3 if r["goals_met"] == "True")
    add("fig3 첫 충족 퇴직월 = s8 퇴직 시점 임계점", first_ok == q["value"], f"{first_ok} / {q['value']}")
    flags = [r["goals_met"] == "True" for r in f3]
    add("fig3 단조성 (첫 충족 이후 전부 충족)", all(flags[flags.index(True):]) and not any(flags[:flags.index(True)]))
    add("fig3 2026-12 퇴직 = S8 은퇴자산", abs(float(f3[0]["retirement_assets_2041_12"])
                                         - s8rows["S8"]["retirement_assets_2041_12"]) < 0.01)
    for r in read_csv(REPORT / "fig4_s1_vs_s8.csv"):
        add(f"fig4 {r['item']} = s8_caregiver_quit.json",
            all(abs(float(r[sid]) - s8rows[sid][r["item"]]) < 0.01 for sid in FIG4_IDS))
    sens = {r["key"]: r for r in facts["sensitivity"]}
    for r in read_csv(REPORT / "fig5_sensitivity.csv"):
        add(f"fig5 {r['key']} = sensitivity.json", int(r["threshold"]) == sens[r["key"]]["threshold_base_duration"]
            and int(r["change"]) == sens[r["key"]]["threshold_change"])
    st = {r["key"]: r for r in facts["m4"]["stages"]["rows"]}
    for r in read_csv(REPORT / "fig6_extraction.csv"):
        ok = all(abs(float(r[f"{c}_pct"]) - st[r["key"]][c] * 100) < 0.051 for c in ("original", "adjusted", "final"))
        add(f"fig6 {r['key']} ①②③ = m4_stages.json", ok)
    ho_path = ROOT / "outputs" / "holdout" / "run_record.json"
    if ho_path.exists():
        ho = json.loads(ho_path.read_text(encoding="utf-8"))["evaluation"]["overall"]
        for r in read_csv(REPORT / "fig6_extraction.csv"):
            if r["holdout_pct"]:
                add(f"fig6 미공개 {r['key']} = outputs/holdout/run_record.json", abs(float(r["holdout_pct"]) - ho[r["key"]] * 100) < 0.051)
        add("holdout_comparison.json = run_record.json (점수 불변)",
            all(abs(d["holdout"] - ho[d["key"]]) < 1e-12 for d in facts["m4"]["holdout"]["dimensions"]))
    o4 = facts["m4"]["overall"]
    # ①은 7차 평가기로 정답 v4를 다시 채점한 값. 1차 평가기 기록(m4_extraction_report.json)과는 속성(bound)만 다르다
    # (7차: 정답이 비어 있는 속성은 미채점). 나머지 지표는 같아야 한다.
    add("fig6 ① (bound 외) = m4_extraction_report.json 1차 기록",
        all(abs(st[k]["original"] - o4[k]) < 1e-12 for k in st if k != "bound"))
    text, vals = captions(facts)
    cap = (REPORT / "captions.md").read_text(encoding="utf-8") if (REPORT / "captions.md").exists() else ""
    add("captions.md = 엔진 값으로 다시 만든 캡션", cap == text)
    nums = {k: float(x) for k, x in vals.items() if isinstance(x, (int, float))}
    nums.update({f"fig_no_{n}": n for n in range(1, 7)})  # 그림 번호
    nums.update({"growth_pct": 3, "d36": 36, "d60": 60, "d120": 120, "shift_pp": 1, "zero_days": 0,
                 "price_base_year": 2026, "spouse_age_90": 90})  # 분석 조건
    months = [x for x in vals.values() if isinstance(x, str) and len(x) == 7 and x[4] == "-"]
    months += ["2026-11", "2041-12"]
    chk = check_amounts(text, {"numbers": nums, "months": months})
    add("캡션 속 숫자·연월이 모두 엔진 값", chk["ok"], f"숫자 {chk['n_numbers']}개·연월 {chk['n_months']}개, "
        f"불일치 {chk['unmatched_numbers'] + chk['unmatched_months']}")
    if (REPORT / "tables.md").exists():
        from .model import load_household
        t = (REPORT / "tables.md").read_text(encoding="utf-8")
        add("tables.md = 엔진 출력으로 다시 만든 표", t == tables(load_household(), facts))
        src = table_sources()
        out.append(check_doc_numbers("tables.md", t, src,
                                     TABLE_CONSTANTS | {"n_ratios": len(src["m1"]["diagnosis"]["ratios"])}))
    if (REPORT / "liquidity_note.md").exists():
        t = (REPORT / "liquidity_note.md").read_text(encoding="utf-8")
        add("liquidity_note.md = 엔진 출력으로 다시 만든 노트", t == liquidity_note())
        out.append(check_doc_numbers("liquidity_note.md", t, {"m1": load_json("m1_baseline_diagnosis.json"),
                                                                "fm": json.loads((REPORT / "first_month_s0_s1.json").read_text(encoding="utf-8"))
                                                                if (REPORT / "first_month_s0_s1.json").exists() else {}},
                                     {"textbook_p64": 64, "textbook_p65": 65, "age_55": 55, "band_lo": 3, "band_hi": 6,
                                      "plan_no": 1}))
    if (REPORT / "threshold_note.md").exists():
        t = (REPORT / "threshold_note.md").read_text(encoding="utf-8")
        add("threshold_note.md = 엔진 출력으로 다시 만든 노트", t == threshold_note())
        out.append(check_doc_numbers("threshold_note.md", t, {"m2": load_json("m2_stress_results.json"),
                                                               "m3": load_json("m3_results.json")["scenarios"],
                                                               "avg": facility_average_days_value()},
                                     {"d28": 28, "d29": 29, "d30": 30, "d31": 31, "year": 365, "leap": 366,
                                      "plus_one": 1, "spouse_age_90": 90, "spouse_age_95": 95}))
    if (REPORT / "contribution_timeline.md").exists():
        from .extraction.corpus import consultation_ids, load_answer
        t = (REPORT / "contribution_timeline.md").read_text(encoding="utf-8")
        add("contribution_timeline.md = 정답 초안·엔진 출력으로 다시 만든 타임라인", t == contribution_timeline())
        out.append(check_doc_numbers("contribution_timeline.md", t,
                                     {"answers": [load_answer(c) for c in consultation_ids()],
                                      "dates": [r["date"] for r in timeline_rows()],
                                      "m3": load_json("m3_results.json")["scenarios"]},
                                     {"price_year": 2026, "s3_sibling": 40, "s3_mother": 30}))
    if (REPORT / "monitoring_plan.md").exists():
        t = (REPORT / "monitoring_plan.md").read_text(encoding="utf-8")
        add("monitoring_plan.md = 엔진 출력으로 다시 만든 계획", t == monitoring_plan())
        src = monitoring_sources() | {"sensitivity": load_json("sensitivity.json")}
        n_ltc = len(next(a for a in src["alerts"]["S1"] if a["rule"] == "R6" and "제도값" in a["title"])["reanalyze_inputs"])
        out.append(check_doc_numbers("monitoring_plan.md", t, src, MONITOR_CONSTANTS | {"n_ltc_unconfirmed": n_ltc}))
    return out


MONITOR_CONSTANTS = {"textbook_p101": 101, "textbook_p102": 102, "stage": 6, "months_6": 6, "months_12": 12,
                     "spouse_age_90": 90, "spouse_age_95": 95}  # 근거 쪽수·분석 조건


TABLE_CONSTANTS = {"textbook_p59": 59, "textbook_p61": 61, "months_6": 6, "spouse_age_95": 95}  # 분류 근거 쪽수·분석 조건


# ---------- T2 보고서용 표 ----------

ASSET_CAT_KO = {"cash_equivalent": "현금성자산", "savings_investment": "저축·투자자산", "retirement": "은퇴자산",
                "use": "사용자산"}
DEBT_KO = {"housing": "주거관련부채", "consumer": "소비성부채", "other": "기타부채"}


def _w(v: float) -> str:
    return f"{v:,.0f}" if abs(v) >= 1000 else f"{v:,.2f}".rstrip("0").rstrip(".")


def _w2(v: float) -> str:
    return f"{v:,.2f}"


def _ok(v: bool) -> str:
    return "충족" if v else "미충족"


def tables(hh: Household, facts: dict) -> str:
    """tables.md — 워드에 붙여넣기 좋은 마크다운 표. 숫자는 outputs/*.json, 이름은 고객 데이터의 항목명."""
    import json as _json
    raw = _json.loads((ROOT / "data" / "customer_example.json").read_text(encoding="utf-8"))
    names = {a["id"]: a["name"] for a in raw["assets"]} | {d["id"]: d["name"] for d in raw["debts"]}
    dg = load_json("m1_baseline_diagnosis.json")["diagnosis"]
    bs, cf = dg["balance_sheet"], dg["cashflow_statement"]
    cash0 = next(r for r in read_csv(OUT / "m1_baseline_cashflow.csv") if r["month"] == cf["month"])
    md = ["# 보고서용 표", "",
          "숫자는 엔진 출력(`outputs/m1_baseline_diagnosis.json`, `m1_baseline_cashflow.csv`, `m3_results.json`, "
          "`s8_caregiver_quit.json`) 그대로. 단위 만원. 가상 고객(B안).", ""]

    md += [f"## 표 1. 개인재무상태표 (기준일 {raw['_meta']['balance_sheet_as_of']})", "",
           "| 구분 | 항목 | 금액 | 구분 | 항목 | 금액 |", "|---|---|---:|---|---|---:|"]
    left = []
    for cat, ko in ASSET_CAT_KO.items():
        for aid, v in bs["assets"][cat].items():
            left.append((ko, names[aid], _w(v)))
        left.append((f"**{ko} 소계**", "", f"**{_w(bs['asset_subtotals'][cat])}**"))
    left.append(("**자산 총계**", "", f"**{_w(bs['total_assets'])}**"))
    right = []
    for t, ko in DEBT_KO.items():
        for did, v in bs["debts"][t].items():
            right.append((ko, names[did], _w(v)))
        right.append((f"**{ko} 소계**", "", f"**{_w(bs['debt_subtotals'][t])}**"))
    right += [("**부채 총계**", "", f"**{_w(bs['total_debts'])}**"), ("**순자산**", "", f"**{_w(bs['net_worth'])}**")]
    for i in range(max(len(left), len(right))):
        a = left[i] if i < len(left) else ("", "", "")
        b = right[i] if i < len(right) else ("", "", "")
        md.append(f"| {a[0]} | {a[1]} | {a[2]} | {b[0]} | {b[1]} | {b[2]} |")
    md += ["", f"- 금융자산(사용자산 제외) {_w(bs['financial_assets'])}, 유동성 판정용 자산(현금성 + 저축·투자 중 용도 미확정) "
           f"{_w(bs['liquid_assets'])}, 용도 지정(교육자금) {_w(bs['earmarked_assets'])}. 주택은 유동자산이 아니다.", ""]

    md += [f"## 표 2. 월 현금흐름표 ({cf['month']})", "",
           "교재 59·61쪽 분류: 고정지출에는 대출 **이자만**, 대출 **원금상환은 저축·투자액**.", "",
           "| 구분 | 항목 | 금액 |", "|---|---|---:|",
           f"| 수입 | 가구주 근로소득(세후) | {_w(float(cash0['salary_head']))} |",
           f"| | 배우자 근로소득(세후) | {_w(float(cash0['salary_spouse']))} |",
           f"| | **월 순수입** | **{_w(cf['income_net'])}** |",
           f"| | (참고) 월 총수입(세전) | {_w(cf['income_gross'])} |",
           f"| 지출 | 고정지출 — 생활 | {_w(cf['fixed_expenses_living'])} |",
           f"| | 고정지출 — 대출이자 | {_w(cf['debt_interest'])} |",
           f"| | 고정지출 계 | {_w(cf['fixed_expenses'])} |",
           f"| | 변동지출 | {_w(cf['variable_expenses'])} |",
           f"| | **월 총지출** | **{_w(cf['total_spending'])}** |",
           f"| 저축·투자 | 적립(교육·투자·연금계좌) | {_w(cf['savings_contributions'])} |",
           f"| | 대출 원금상환 | {_w(cf['debt_principal'])} |",
           f"| | **저축·투자 계** | **{_w(cf['savings_investment'])}** |",
           f"| 잉여 | 저축·투자 전 | {_w(cf['surplus_before_savings'])} |",
           f"| | 저축·투자 후 | {_w(cf['surplus_after_savings'])} |", ""]
    lc = dg["ledger_check"]
    comp = next(r for r in dg["ratios"] if r["key"] == "household_balance")["spending_components"]
    md += [f"### 표 2-1. 가계수지상태지표 계산식과 현금흐름 원장 대조 ({lc['month']})", "",
           f"- 월 총지출 = {comp['formula']}", "",
           "| 원장 (교재 분류) | 금액 |", "|---|---:|",
           f"| 세후 소득 (월 순수입) | {_w(lc['income_net'])} |",
           f"| − 월 총지출 | {_w(lc['total_spending'])} |",
           f"| − 대출 원금상환 | {_w(lc['debt_principal'])} |",
           f"| − 저축(적립) | {_w(lc['savings'])} |",
           f"| **= 순현금흐름 (원장)** | **{_w(lc['ledger_net_cashflow'])}** |",
           f"| 엔진 현금 잔액 변화 (월말 − 월초 − 이자 − 투자자산 이동) | {_w(lc['engine_cash_change'])} |",
           f"| 차이 | {abs(lc['difference']):.2f} |", ""]

    md += [f"## 표 3. AFPK 재무비율 ({len(dg['ratios'])}개)", "", "| 지표 | 산식 | 값 | 가이드라인 | 판정 | 교재 쪽 |", "|---|---|---:|---|---|---:|"]
    for r in dg["ratios"]:
        val = f"{r['value']:.2f}개월" if r["key"] == "emergency_fund" else f"{r['value'] * 100:.1f}%"
        md.append(f"| {r['name']} | {r['formula']} | {val} | {r['guideline']} | {'적정' if r['ok'] else '부적정'} | {r['page']} |")
    ef = dg["emergency_fund"]["project"]
    md += ["", f"- 프로젝트 최소유동성(자체 가정, 교재 기준 아님): 필수지출 6개월분 {_w(ef['required'])} 대비 현금성자산 "
           f"{_w(ef['cash_equivalents'])} → {'충족' if ef['ok'] else '부족'}({_w(ef['gap'])}). 부족분은 매월 투자자산에서 보충.", ""]

    sc = facts["scenarios"]
    s1x = next(r for r in facts["s8"]["rows"] if r["id"] == "S1+")
    md += ["## 표 4. 시나리오 결과 (S0~S8, S1+)", "",
           "판정은 모두 **보충 이체 후** 기준(월말 CMA ≥ 최소 유동성, 부족분은 같은 달 투자자산에서 이체). "
           "'보충 없이(참고)'는 이체를 전혀 하지 않았을 때의 판정과 처음 깨지는 달이다.", "",
           "| ID | 시나리오 | 첫 달 순돌봄비 | 기존 대비 추가 현금유출 | 임계점 | 교육 | 은퇴 | 유동성 | 처음 깨지는 달 | 2041-12 은퇴자산 | 배우자 95세 장기 여유 | 보충 없이(참고) | 비고 |",
           "|---|---|---:|---:|---:|---|---|---|---|---:|---:|---|---|"]
    rows = [(sid, sc[sid]) for sid in sc]
    rows.insert(2, ("S1+", {"name": s1x["name"], "net_burden_first_month": s1x["net_burden_first_month"],
                             "additional_outflow_first_month": s1x["additional_outflow_first_month"],
                             "threshold_same_condition": s1x["threshold_same_condition"],
                             "education_ok": s1x["education_ok"], "retirement_ok": s1x["retirement_ok"],
                             "liquidity_ok": s1x["liquidity_ok"], "first_violation_month": s1x["first_violation_month"],
                             "retirement_assets_2041_12": s1x["retirement_assets_2041_12"],
                             "long_term_95_surplus": s1x["long_term_surplus_spouse_95"], "assumption_based": False,
                             "goals_met_without_refill": s1x["goals_met_without_refill"],
                             "first_violation_without_refill": s1x["first_violation_without_refill"]}))
    for sid, o in rows:
        th = "-" if o["threshold_same_condition"] is None else str(o["threshold_same_condition"])
        note = "가정 기반" if o.get("assumption_based") else ""
        md.append(f"| {sid} | {o['name']} | {_w(o['net_burden_first_month'])} | {_w(o['additional_outflow_first_month'])} | "
                  f"{th} | {_ok(o['education_ok'])} | "
                  f"{_ok(o['retirement_ok'])} | {_ok(o['liquidity_ok'])} | {o['first_violation_month'] or '-'} | "
                  f"{_w(o['retirement_assets_2041_12'])} | {_w(o['long_term_95_surplus'])} | "
                  f"{_ok(o['goals_met_without_refill'])} ({o['first_violation_without_refill'] or '-'}) | {note} |")
    stops = [f"{sid}: {x['text']}" for sid, o in rows for x in o.get("contribution_stops") or []]
    md += [""] + [f"- 분담 중단 전후 — {t}" for t in stops]
    md += ["- 기존 대비 추가 현금유출 = 순돌봄비 − 돌봄 기간에 흡수되는 어머니 용돈. 임계점은 순돌봄비 기준이다.",
           "- 임계점 = 같은 조건에서 고객 가구가 감당 가능한 월 최대 순돌봄비 (분담과 무관). S8은 돌봄비가 0이어도 "
           "목표를 못 지켜 임계점이 없다(-).", ""]

    alts = load_json("m3_results.json")["alternatives"]
    md += ["## 표 5. 재설계 대안 비교", ""]
    for base, rs in alts.items():
        md += [f"### 기준 {base} {sc[base]['name']}", "",
               "| 대안 | 교육 | 은퇴 | 유동성 | 제약 위반 | 추가 조건 | 조정·포기 목표 | 비고 |", "|---|---|---|---|---|---|---|---|"]
        for a in rs:
            note = "조건부(기본 권고 제외)" if a["conditional_not_default_recommendation"] else (
                "가정 기반" if a["assumption_based"] else "")
            md.append(f"| {a['id'].split('-')[-1]} {a['name']} | {_ok(a['education_ok'])} | {_ok(a['retirement_ok'])} | "
                      f"{_ok(a['liquidity_ok'])} | {', '.join(a['constraint_violations']) or '없음'} | "
                      f"{'; '.join(a['additional_conditions'])} | {'; '.join(a['goals_adjusted_or_given_up']) or '-'} | {note} |")
        md.append("")
    md += ["최종 선택은 재무설계사와 고객이 한다. 재가·시설 선택은 돌봄 적합성(사람 판단)을 함께 본다.", ""]
    return "\n".join(md)


def _numbers_in(obj, out: dict, prefix: str = "") -> None:
    """JSON 안의 숫자(문자열 속 숫자 포함)를 모두 모은다. 비율(0~1)은 % 값도 함께."""
    from .explain import NUM_RE
    if isinstance(obj, bool) or obj is None:
        return
    if isinstance(obj, (int, float)):
        out[prefix] = float(obj)
        if abs(obj) <= 1.5:
            out[prefix + "%"] = float(obj) * 100
        return
    if isinstance(obj, str):
        for i, tok in enumerate(NUM_RE.findall(obj)):
            out[f"{prefix}#{i}"] = float(tok.replace(",", ""))
        return
    items = obj.items() if isinstance(obj, dict) else enumerate(obj)
    for k, v in items:
        _numbers_in(v, out, f"{prefix}.{k}")


def table_sources() -> dict:
    """표에 쓴 엔진 출력 원본 (대조용)."""
    import json as _json
    return {"m1": load_json("m1_baseline_diagnosis.json"), "m3": load_json("m3_results.json"),
            "s8": load_json("s8_caregiver_quit.json"),
            "cash0": read_csv(OUT / "m1_baseline_cashflow.csv")[0],
            "meta": _json.loads((ROOT / "data" / "customer_example.json").read_text(encoding="utf-8"))["_meta"]}


def check_doc_numbers(name: str, text: str, sources: dict, extra: dict | None = None) -> dict:
    """문서 속 숫자·연월이 모두 엔진 출력 원본(sources)에 있는지. extra = 분석 조건 상수."""
    from .explain import MONTH_RE, check_amounts
    nums: dict = {}
    _numbers_in(sources, nums)
    for k, v in (extra or {}).items():
        nums[k] = v
    months: set = set()

    def walk(o):
        if isinstance(o, str):
            months.update(f"{y}-{m}" for y, m in MONTH_RE.findall(o))
        elif isinstance(o, dict):
            for v in o.values():
                walk(v)
        elif isinstance(o, list):
            for v in o:
                walk(v)
    walk(sources)
    chk = check_amounts(text, {"numbers": nums, "months": sorted(months)})
    return {"check": f"{name} 속 숫자·연월이 모두 엔진 출력에 있음", "ok": chk["ok"],
            "detail": f"숫자 {chk['n_numbers']}개·연월 {chk['n_months']}개, 불일치 "
                      f"{chk['unmatched_numbers'] + chk['unmatched_months']}"}


# ---------- T3 6단계 모니터링 계획표 ----------

def monitoring_sources() -> dict:
    """계획표에 쓰는 엔진 출력 원본 (대조용)."""
    audit = load_json("m5_audit.json")
    cash = read_csv(OUT / "m1_baseline_cashflow.csv")
    return {"m1": load_json("m1_baseline_diagnosis.json")["diagnosis"], "m2": load_json("m2_stress_results.json")["thresholds"],
            "m3": load_json("m3_results.json")["scenarios"], "s8": load_json("s8_caregiver_quit.json"),
            "alerts": {cid: audit["cases"][cid]["alerts"] for cid in ("S1", "S5", "S8")},
            "tuition": [r for r in cash if float(r["tuition_due"]) > 0],
            "db": [r for r in cash if float(r["db_lump_sum_gross"]) > 0], "first_row": cash[0]}


def monitoring_plan() -> str:
    """AFPK 6단계(실행 내용·고객 상황 모니터링) 점검 계획. 시점·금액은 엔진 출력, 기준은 경보 규칙 R1~R7."""
    src = monitoring_sources()
    m1, m2, sc, s8, al = src["m1"], src["m2"], src["m3"], src["s8"], src["alerts"]
    s1 = sc["S1"]
    q = s8["earliest_quit"]
    rows8 = {r["id"]: r for r in s8["rows"]}
    tu = src["tuition"]
    r5 = next(a for a in al["S5"] if a["rule"] == "R5")
    r4 = next(a for a in al["S5"] if a["rule"] == "R4")
    r7 = next(a for a in al["S8"] if a["rule"] == "R7")
    r1_8 = next(a for a in al["S8"] if a["rule"] == "R1")
    ltc = next(a for a in al["S1"] if a["rule"] == "R6" and "제도값" in a["title"])
    unconf = [a["title"].split(": ")[1] for a in al["S1"] if a["rule"] == "R6" and "분담" in a["title"]]
    care_start = M.parse(s1["care_start"])
    care_end = care_start + s1["care_duration_months"] - 1
    ret = m1["retirement"]
    db = {r["month"]: float(r["db_lump_sum_gross"]) for r in src["db"]}
    head_db_month = M.fmt(M.parse(ret["head_last_work_month"]) + 1)
    sp_db_month = M.fmt(M.parse(ret["spouse_last_work_month"]) + 1)
    plan = [
        ("상시 (발생 즉시)", "가족 근로자(부인)의 돌봄 사유 퇴직·휴직 검토", f"S8 재계산: {q['value']} 이전 퇴직이면 목표 미충족 "
         f"(2026-12 퇴직 시 {rows8['S8']['first_violation_month']} 첫 위반). 대안 A6(돌봄 서비스 구매, 월 순돌봄비 "
         f"{s8['purchase_care_threshold']}만원까지 충족)과 비교", "R7", "; ".join(r7["reanalyze_inputs"])),
        ("매월", "월말 현금 ≥ 최소 유동성 (필수지출 6개월분)", f"{s1['care_start']} 최소 유동성 {_w(float(src['first_row']['min_liquidity']))}만원, "
         f"현금 부족분은 투자자산에서 보충({m1['liquidity']['first_drawdown_month']}부터)", "R1", "월 순돌봄비, 비필수 지출, 최소 유동성 기준"),
        (M.fmt(care_start + 1) + " (돌봄 시작 다음 달)", f"{'·'.join(unconf)}액 확정 여부",
         f"확정 전에는 0으로 계산. 분담 미확정 S1 순부담 {_w(s1['net_burden_first_month'])}만원 ≤ 임계점 {s1['threshold_same_condition']}만원, "
         f"분담 가정 S3 {_w(sc['S3']['net_burden_first_month'])}만원 — 임계점은 분담과 무관", "R6", "가족 분담액 (사람 확인 후 status 변경)"),
        (f"매년 1월 ({M.fmt(care_start + 2)}부터)", "장기요양 수가·월 한도·본인부담률 고시 개정, 돌봄비 상승률",
         f"원문 미확인 제도값 {len(ltc['reanalyze_inputs'])}개 재확인. 순돌봄비가 임계점({m2['36개월']['value']}만원, 36개월)에 "
         "가까워지는지", "R6·R4", "돌봄비 구성(수가·비급여)"),
        (f"{tu[0]['month']} (첫 등록금)", "등록금 납부월 유동성",
         f"등록금 {_w(float(tu[0]['tuition_due']))}만원 납부 후에도 현금 ≥ 최소 유동성. 누나 분담이 이 달부터 끊기면(S5) "
         f"{r4['cause'].split('(')[0].replace('고객 순부담 ', '순부담 ').strip()}", "R2·R4·R5", "; ".join(r5["reanalyze_inputs"])),
        (f"{m2['36개월']['first_violation_month_at_value_plus_1']}", "36개월 임계점이 정해지는 달의 유동성",
         f"순돌봄비가 임계점 {m2['36개월']['value']}만원을 넘으면 이 달 유동성부터 깨짐", "R1", "월 순돌봄비, 비필수 지출"),
        (f"{M.fmt(care_end)} (기본 돌봄기간 {s1['care_duration_months']}개월 끝)", "돌봄 지속 여부와 기간",
         f"계속되면 60·120개월 임계점 {m2['60개월']['value']}·{m2['120개월']['value']}만원, 무기한 {m2['무기한']['value']}만원 기준으로 재판정",
         "R6", "돌봄기간, 돌봄 방식"),
        (f"{q['value']}", "부인 퇴직 시점 임계점", f"이 달 이후 퇴직이면 S8 돌봄비 구조에서도 목표 충족 (부인 만 {q['age_at_value']}세)",
         "R7", "퇴직 시점"),
        (f"{m2['60개월']['first_violation_month_at_value_plus_1']}", "60·120개월 임계점이 정해지는 달의 유동성",
         "돌봄이 길어진 경우의 유동성 최저 구간", "R1", "월 순돌봄비, 일회성 지출 시점"),
        (f"{tu[-1]['month']} (마지막 등록금)", "교육자금 소진·마지막 납부",
         f"등록금 {_w(float(tu[-1]['tuition_due']))}만원, 교육목표 충족 확인", "R2", "교육자금 적립액, 등록금"),
        (f"{m1['debt_burden']['debt_free_month']}", "주택담보대출 완납", f"월 상환 {_w(m1['debt_burden']['monthly_debt_payment'])}만원 종료 → 저축 여력 재배분",
         "-", "저축 배분"),
        (f"{head_db_month} (가구주 은퇴)", "근로소득 종료·DB 퇴직금 수령",
         f"퇴직금(세전) {_w(db[head_db_month])}만원, 국민연금 개시({ret['nps_start']['head']}) 전 소득공백 구간 유동성", "R3·R1",
         "은퇴 시점, 은퇴 후 생활비"),
        (f"{sp_db_month} (배우자 은퇴)", "부부 모두 은퇴 — 노후생활비 기준 전환", f"퇴직금(세전) {_w(db[sp_db_month])}만원", "R3",
         "은퇴 후 생활비"),
        (f"{ret['nps_start']['head']} / {ret['nps_start']['spouse']}", "국민연금 개시 (가구주 / 배우자)",
         "개시 전 연금 유입 0 확인, 개시 후 물가연동", "R3", "국민연금 수령액"),
        (f"{ret['due']}", "은퇴목표 판정", f"2041-12 은퇴자산 S0 {_w(sc['S0']['retirement_assets_2041_12'])}·S1 "
         f"{_w(s1['retirement_assets_2041_12'])}만원 ≥ 목표 {_w(s1['retirement_target_2041_12'])}만원, 배우자 90·95세 장기 여유",
         "R3", "수익률·물가·기대수명 가정"),
        ("연 1회 정기 점검", "가정(물가·임금·수익률)과 실제 비교",
         "민감도: 임금 동결이면 임계점 " + str(next(r for r in load_json("sensitivity.json") if r["key"] == "wage_freeze")
                                         ["threshold_base_duration"]) + "만원", "-", "물가·임금·수익률 가정"),
    ]
    md = ["# 6단계 모니터링 계획표 (실행 내용·고객 상황 모니터링)", "",
          "근거: 재무설계개론 101~102쪽 6단계 모니터링. 점검 시점·금액은 엔진 출력(`outputs/*.json`, `m1_baseline_cashflow.csv`), "
          "판정 기준은 엔진 조기경보 규칙(R1~R7, `kcascade/alerts.py`). 단위 만원.", "",
          "| 시점 | 점검 내용 | 판정 기준 (엔진 값) | 경보 | 기준 벗어나면 다시 분석할 입력·대안 |", "|---|---|---|---|---|"]
    md += [f"| {a} | {b} | {c} | {d} | {e} |" for a, b, c, d, e in plan]
    md += ["", "경보 규칙: R1 최소 유동성 미달, R2 등록금 납부월 부족, R3 은퇴 후 현금흐름·은퇴자금 부족, R4 돌봄비 급증·임계점 초과, "
           "R5 가족 분담 중단, R6 중요 조건 변경·미확정, R7 가족 근로자의 돌봄 사유 퇴직·휴직 검토.",
           "긴급도는 예상 시점까지 남은 시간 기준(12개월 이내 high)이며 중요도가 아니다. 기준을 벗어나면 엔진으로 재계산하고, "
           "최종 판단은 재무설계사와 고객이 한다.", ""]
    return "\n".join(md)


# ---------- 4차 1-2 유동성 비교 노트 ----------

def liquidity_note() -> str:
    """최소 유동성 판정 기준(하나)과 2026-11 검산표, 교재 비상예비자금지표(65쪽)와의 차이. 숫자는 m1 진단 출력."""
    dg = load_json("m1_baseline_diagnosis.json")["diagnosis"]
    ef, liq, plan = dg["emergency_fund"]["afpk"], dg["min_liquidity"], dg["execution_plan"][0]
    items = ", ".join(f"{i['name']} {_w(i['monthly'])}" for i in liq["essential_items"])
    md = ["# 최소 유동성 — 판정 기준과 검산", "",
          f"기준월 {liq['month']}. 숫자는 엔진 출력(`outputs/m1_baseline_diagnosis.json`). 단위 만원.", "",
          "## 판정 기준 (하나)", "", f"**{liq['rule']}.**", "",
          f"- 최소 유동성 = {liq['formula']}",
          f"- 필수 생활비 항목: {items}. 비필수(사교육·여가·경조사·어머니 용돈)는 빼고, 주담대는 원리금 전체를 넣는다.", "",
          f"## {liq['month']} 검산표", "", "| 단계 | 금액 |", "|---|---:|",
          f"| 기초 현금(CMA) | {_w2(liq['cash_opening'])} |",
          f"| + {liq['month']} 순현금유입 (이자 포함, 이체 전) | {_w2(liq['net_inflow'])} |",
          f"| = 이체 전 월말 현금 | {_w2(liq['cash_before_refill'])} |",
          f"| + 보충 이체 (투자자산 → CMA, 월말) | {_w2(liq['moved_from_investments'])} |",
          f"| **= 월말 현금** | **{_w2(liq['cash_end'])}** |",
          f"| 최소 유동성 | {_w2(liq['required'])} |", "",
          f"- 이체 전 부족액(기초 현금 기준) {_w2(liq['shortfall_vs_opening_cash'])} = 순유입 {_w2(liq['net_inflow'])} + 이체 "
          f"{_w2(liq['moved_from_investments'])}.",
          f"- **실행안 1번**: {plan['text']}.", "",
          "## 교재 비상예비자금지표와의 차이", "",
          "| 구분 | 교재 비상예비자금지표 (재무설계개론 65쪽) | 프로젝트 최소 유동성 (자체 가정) |", "|---|---|---|",
          f"| 산식 | 현금성자산 ÷ 월 총지출 | 월말 CMA(보충 이체 후) ≥ {liq['months']} × (필수 생활비 + 주담대 원리금) |",
          f"| 분모·기준 지출 | 월 총지출 {_w(ef['monthly_total_spending'])} (고정+변동, 대출이자 포함·원금 제외) | "
          f"필수 생활비 {_w(liq['essential_living'])} + 주담대 원리금 {_w(liq['debt_payment'])} |",
          f"| 판정 대상 | 현금성자산 {_w(ef['cash_equivalents'])} (그 시점 잔액) | 월말 CMA — 부족하면 같은 달 투자자산 보충 이체 후 |",
          f"| 값 | {ef['months']:.2f}개월 → {ef['band']} (가이드라인 3~6개월) | 필요 {_w(liq['required'])} |",
          "| 쓰임 | 진단 지표(참고 자료, 교재 64쪽) | 시뮬레이션 전 기간 모든 월의 제약 — 보충할 투자자산이 없을 때 위반 |", "",
          "- 두 기준은 분모와 판정 시점이 달라 숫자를 직접 비교하지 않는다. 교재 지표가 '적정'이어도 프로젝트 목표는 이체가 필요할 수 있다.", ""]
    fm_path = REPORT / "first_month_s0_s1.json"
    if fm_path.exists():
        fm = json.loads(fm_path.read_text(encoding="utf-8"))
        s1, st = fm["first_month"]["S1"]["min_liquidity"], fm["strong_target"]
        fails = [j["id"] for j in st["judgements"] if not j["strong_ok"]]
        md += ["## 실제 고객 상황(S1 재가돌봄 개시) 기준 실행안 — 팀원 B 검산 반영", "",
               f"- 위 검산표는 돌봄 미발생 기준선(S0)이다. 실제 고객 상황 S1은 돌봄비 순부담 때문에 {liq['month']} 순유입이 "
               f"{_w2(s1['net_inflow'])}로 줄어, **실행안 1번 보충 이체 = {_w2(s1['moved_from_investments'])}** "
               f"(기초 {_w2(s1['cash_opening'])} + 순유입 {_w2(s1['net_inflow'])} + 이체 = {_w2(s1['cash_end'])}).",
               f"- 목표 명칭: **가구의 기본 필수지출 {liq['months']}개월분** (돌봄비 미포함). 모델 판정 기준.",
               f"- 강화 목표 민감도(돌봄비 순부담 포함): {_w2(st['s1_first_month_min_liquidity']['required'])} → 보충 이체 "
               f"{_w2(st['s1_first_month_min_liquidity']['moved_from_investments'])}. 판정이 바뀌는 시나리오 없음 "
               f"(미충족은 기본 목표에서도 미충족인 {', '.join(fails) or '없음'}뿐). S1 금액 임계점 {st['threshold_base']} → "
               f"{st['threshold_strong']}. 상세 `outputs/report/first_month_s0_s1.md`.", ""]
    return "\n".join(md)


# ---------- 4차 3-3 분담 정보 타임라인 ----------

CONTRIB_FIELDS = {"sibling_contribution": "누나", "mother_contribution": "어머니(연금 중 돌봄비)"}
BOUND_KO = {"upper": "상한", "lower": "하한", "approx": "추정", "exact": "정확"}
AGREE_KO = {"agreed": "합의", "not_agreed": "미동의", "unknown": "합의 불명"}


def timeline_rows() -> list[dict]:
    """상담 차수 순서로 누나·어머니 분담 정보 (정답 초안 기준, 시점은 상담일 기준 코드 환산)."""
    from .extraction.corpus import consult_month, consultation_ids, load_answer, load_consultation
    from .extraction.schema import normalized_times, with_defaults
    rows = []
    for cid in consultation_ids():
        date = re.search(r"일시:\s*(\d{4}-\d{2}-\d{2})", load_consultation(cid)).group(1)
        for it in (with_defaults(x) for x in load_answer(cid)["items"]):
            if it["field"] not in CONTRIB_FIELDS:
                continue
            n = normalized_times(it, consult_month(cid))
            amount = (f"{({'monthly': '월', 'annual': '연'}).get(it['period'], '')} {it['value']}"
                      f"{'만원' if it['unit'] == '만원' else ''}").strip() if it["value"] else "금액 미정"
            parts = [amount]
            if it["bound"] and it["bound"] != "exact":
                parts.append(BOUND_KO[it["bound"]])
            if it["agreement"]:
                parts.append(AGREE_KO[it["agreement"]])
            if it["effective_start"]:
                parts.append(f"시작 '{it['effective_start']}' → {n['normalized_effective_start']}")
            if it["potential_change_from"]:
                parts.append(f"'{it['potential_change_from']}'({n['normalized_potential_change_from']})부터 "
                             f"{it['change_type'] or '변화'} 가능성")
            rows.append({"consultation": cid, "date": date, "who": CONTRIB_FIELDS[it["field"]], "status": it["status"],
                         "summary": " · ".join(parts), "evidence_verified": it["evidence_verified"],
                         "input_approved": it["input_approved"]})
    return rows


def contribution_timeline() -> str:
    rows = timeline_rows()
    sc = load_json("m3_results.json")["scenarios"]
    s5 = sc["S5"]["contribution_stops"][0]
    verified = any(r["evidence_verified"] for r in rows)
    approved = any(r["input_approved"] for r in rows)
    md = ["# 누나·어머니 분담 정보 타임라인 (상담 차수 순)", "",
          "정답 초안(draft, 사람 검토 전) 기준. 시점 표현은 상담일 기준 결정론적 코드 환산. 금액은 원문 표기 그대로, 단위 만원.", "",
          "| 상담 | 일시 | 누구 | 내용 | status |", "|---|---|---|---|---|"]
    md += [f"| {r['consultation']} | {r['date']} | {r['who']} | {r['summary']} | {r['status']} |" for r in rows]
    md += [f"| 실행 확인 | - | 누나·어머니 | 증빙 확인 {'완료' if verified else '미완료'} (evidence_verified="
           f"{str(verified).lower()}), 계산 입력 승인 {'완료' if approved else '미완료'} (input_approved={str(approved).lower()}) | - |",
           "", "## 시나리오 연결 (엔진 값)", "",
           "| 분담 정보 상태 | 시나리오 | 첫 달 순돌봄비 | 판정 |", "|---|---|---:|---|",
           f"| 입력 미승인 (현재) | S1 | {_w(sc['S1']['net_burden_first_month'])} | {_ok(sc['S1']['goals_met'])} |",
           f"| 승인 가정 (누나 40 + 어머니 30) | S3 | {_w(sc['S3']['net_burden_first_month'])} | {_ok(sc['S3']['goals_met'])} |",
           f"| 2028 변화 (누나 분담 {s5['first_month_without']}부터 중단) | S5 | {_w(s5['net_before'])} → {_w(s5['net_after'])} "
           f"(2026 가격 {_w(s5['net_before_2026_price'])} → {_w(s5['net_after_2026_price'])}) | {_ok(sc['S5']['goals_met'])} |",
           "", "- confirmed = 상담에서 명확히 진술됨. 증빙 확인(evidence_verified)과 계산 입력 승인(input_approved)은 사람이 따로 한다.",
           "- 엔진은 input_approved=true 인 분담액만 반영한다 — 지금은 미승인이라 기본 판정은 S1(분담 0)이다.", ""]
    return "\n".join(md)


# ---------- 5차 4 임계점 정의 ----------

def facility_average_days_value() -> dict:
    """비교용: S2 첫 달 순부담을 월평균 일수 방식으로 엔진이 다시 계산."""
    from .care import breakdown
    from .model import load_household
    from .scenarios import build_scenarios
    hh = load_household()
    sc = build_scenarios(hh)["S2"].care.with_(days_basis="average")
    return {"days": sc.days_per_month, "net": breakdown(hh, sc, sc.start)["net"]}


def threshold_note() -> str:
    """금액 임계점의 결속 제약(기간별), 무기한·censored 정의, 시설 일수 기준. 숫자는 outputs/m2·m3 출력."""
    m2 = load_json("m2_stress_results.json")
    sc = load_json("m3_results.json")["scenarios"]
    dm = m2["scenarios"]["home"]["max_affordable_care_months"]
    avg = facility_average_days_value()
    md = ["# 임계점 정의와 결속 제약", "", "숫자는 엔진 출력(`outputs/m2_stress_results.json`, `m3_results.json`). 단위 만원.", "",
          "## 기간별 금액 임계점과 결속 제약", "",
          "| 돌봄기간 | 금액 임계점 | 돌봄 종료월 | 임계점+1에서 처음 깨지는 달 | 깨지는 목표 | 종료 전에 깨짐 |", "|---|---:|---|---|---|---|"]
    for r in m2["threshold_table"]:
        md.append(f"| {r['label']} | {r['threshold']} | {r['care_end_month']} | {r['binding_month_at_plus_1'] or '-'} | "
                  f"{', '.join(r['binding_goals']) or '-'} | {'예' if r['binding_before_care_end'] else '아니오'} |")
    md += [""] + [f"- **같은 이유**: {r['same_as_previous_reason']}" for r in m2["threshold_table"] if r.get("same_as_previous_reason")]
    md += ["", "## 무기한의 정의", "", f"- {m2['unlimited_definition']}.", "",
           "## 기간 임계점 (재가 S1 구조, 돌봄 기간을 늘려 가며)", "",
           f"- {dm.get('label') or str(dm['value']) + '개월'} — {dm.get('note', '')}.",
           f"- {dm.get('long_term_reference_note', '')}.", "",
           "## 시설 월 비용 일수", "",
           f"- 기본: **달력상 실제 일수**(28·29·30·31) — 장기요양 시설급여는 일 단위 수가. 2026-11(30일) S2 순부담 "
           f"{_w(sc['S2']['net_burden_first_month'])} (산식: {sc['S2']['care_formula_first_month']}).",
           f"- 비교용 월평균 {avg['days']:g}일 방식은 같은 달 {_w(avg['net'])} — 실제 일수 방식은 달마다 다르고 "
           "연간 합계가 365(윤년 366)일 기준과 일치한다.", ""]
    return "\n".join(md)

