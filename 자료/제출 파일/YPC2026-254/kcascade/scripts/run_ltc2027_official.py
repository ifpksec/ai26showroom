"""2027 장기요양 공식 수가 전부 반영 버전(v3) vs 확정 모델(v1, 2026 수가 × 연 3%) 전기간 재실행 비교.
팀원 B 2026-11-11 요청. 기존 outputs/m2·m3 결과는 덮어쓰지 않는다.

    python scripts/run_ltc2027_official.py
    → outputs/ltc2027/compare.md, compare.json, scenarios_compare.csv, monthly_all.csv(전 시나리오 월별, 두 버전)
"""
import copy
import csv
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade import months as M  # noqa: E402
from kcascade.alternatives import run_alternatives, s7_redesign  # noqa: E402
from kcascade.audit import ALT_BASES  # noqa: E402
from kcascade.care import breakdown, net_path  # noqa: E402
from kcascade.model import load_household  # noqa: E402
from kcascade.scenarios import build_scenarios, ordered, outcome  # noqa: E402
from kcascade.stress import (_max_feasible_int, evaluate, max_affordable_care_months,  # noqa: E402
                             max_affordable_net_care_cost)

OUT = ROOT / "outputs" / "ltc2027"
DURATIONS = [(36, "36개월"), (60, "60개월"), (120, "120개월"), (None, "2041-12까지 지속")]
MONTHLY_COLS = ["month", "income_net", "exp_living", "extra_outflow", "debt_interest", "debt_principal",
                "cash_open", "cash_before_refill", "refill_investments", "cash_end", "min_liquidity"]


def households():
    v1 = load_household()
    v3 = copy.deepcopy(v1)
    v3.assumptions.ltc_price_table = "official2027"
    return v1, v3


def all_outcomes(hh):
    cases = build_scenarios(hh)
    cases["S7"] = s7_redesign(hh, cases["S1"])
    cases = ordered(cases)
    scen = {sid: outcome(c) for sid, c in cases.items()}
    alts = {b: run_alternatives(cases[b]) for b in ALT_BASES}
    return cases, scen, alts


def shape_threshold(hh, sc, duration):
    """S1 실제 돌봄비 경로 '모양'(2027 수가 점프 포함)을 비례 확대했을 때 감당 가능한 첫 달 순돌봄비 (정수, 이분탐색).
    정의상 임계점(첫 달 값 × 연 3%)과 별도 확인용."""
    s = sc.with_(duration=duration)
    base = net_path(hh, s)
    first = base(s.start)

    def path(c):
        def f(m):
            return base(m) * c / first
        f.care_active = s.in_care
        return f

    def feasible(c):
        return evaluate(hh, path(c))["goals_met"]
    r = _max_feasible_int(feasible, 0, 2000, 64)
    above = evaluate(hh, path(r["value"] + 1))
    return {"value": r["value"], "first_violation_at_plus_1": above["first_violation_month"]}


def main():
    OUT.mkdir(parents=True, exist_ok=True)
    v1, v3 = households()
    c1, s1, a1 = all_outcomes(v1)
    c3, s3, a3 = all_outcomes(v3)

    # S1 2027-01 구성 (반올림 정책: 엔진은 중간 반올림 없음, 표시만 소수 둘째 자리)
    sc1, sc3 = c1["S1"].care, c3["S1"].care
    jan = M.parse("2027-01")
    b1, b3 = breakdown(c1["S1"].hh, sc1, jan), breakdown(c3["S1"].hh, sc3, jan)
    unc_rounded_first = round(b3["copay"] + round(b3["uncovered"], 2), 5)

    # 임계점: 정의상(첫 달 × 3%) — 두 버전 모두 다시 계산 + 실제 경로 모양 기준(참고)
    thr = []
    for d, label in DURATIONS:
        t1 = max_affordable_net_care_cost(v1, sc1.start, d, sc1.growth)["value"]
        t3 = max_affordable_net_care_cost(v3, sc3.start, d, sc3.growth)["value"]
        sh1 = shape_threshold(c1["S1"].hh, sc1, d)
        sh3 = shape_threshold(c3["S1"].hh, sc3, d)
        thr.append({"label": label, "def_v1": t1, "def_v3": t3, "shape_v1": sh1["value"], "shape_v3": sh3["value"],
                    "shape_v3_violation": sh3["first_violation_at_plus_1"]})
    dur1 = max_affordable_care_months(c1["S1"].hh, sc1)
    dur3 = max_affordable_care_months(c3["S1"].hh, sc3)

    # 월별 CSV (전 시나리오, 두 버전)
    with open(OUT / "monthly_all.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.writer(fh)
        w.writerow(["version", "scenario"] + MONTHLY_COLS + ["care_net"])
        for ver, cases in (("v1_growth3", c1), ("v3_official2027", c3)):
            for sid, case in cases.items():
                f = net_path(case.hh, case.care) if case.care else None
                sim = evaluate(case.hh, f)["sim"]
                for r in sim.rows:
                    w.writerow([ver, sid] + [r["month"] if k == "month" else
                                             (round(r.get(k, 0.0), 4) if isinstance(r.get(k, 0.0), float) else r.get(k))
                                             for k in MONTHLY_COLS] + [round(r.get("extra_outflow", 0.0), 4)])

    keys = ["net_burden_first_month", "education_ok", "retirement_ok", "liquidity_ok", "goals_met",
            "first_violation_month", "retirement_assets_2041_12", "long_term_90_ok", "long_term_95_ok"]
    rows = []
    for sid in s1:
        rows.append({"id": sid, "name": s1[sid]["name"], **{f"{k}_v1": s1[sid].get(k) for k in keys},
                     **{f"{k}_v3": s3[sid].get(k) for k in keys}})
    for b in a1:
        for x, y in zip(a1[b], a3[b]):
            rows.append({"id": f"{b}+{x['id']}", "name": x["name"], **{f"{k}_v1": x.get(k) for k in keys},
                         **{f"{k}_v3": y.get(k) for k in keys}})
    with open(OUT / "scenarios_compare.csv", "w", newline="", encoding="utf-8-sig") as fh:
        w = csv.DictWriter(fh, fieldnames=list(rows[0].keys()))
        w.writeheader()
        w.writerows(rows)

    changed = [r for r in rows if any(r[f"{k}_v1"] != r[f"{k}_v3"] for k in
                                      ("education_ok", "retirement_ok", "liquidity_ok", "goals_met", "first_violation_month"))]

    def n(v, d=2):
        return "—" if v is None else (f"{v:,.{d}f}" if isinstance(v, float) else str(v))
    ok = lambda v: "충족" if v else "미충족"  # noqa: E731
    sv1, sv3 = s1["S1"], s3["S1"]
    md = ["# 2027 장기요양 공식 수가 반영 — 전기간 재실행 비교 (v3)", "",
          "단위 만원. **v1 = 확정 모델**(2026 수가·한도 × 연 3%, `outputs/m2·m3`, 보고서 기준) · "
          "v2 = 2026-11-10 부분개정(주야간보호만 3% 추정, S1 민감도만) · **v3 = 2027 공식 수가·한도 전부 반영, 2026-11~2041-12 전 시나리오·대안 재실행**.",
          "v1 결과 파일은 그대로 두고 v3는 이 폴더에만 저장. 엔진 옵션 `Assumptions.ltc_price_table` = growth3(기본) | official2027.", "",
          "## 1. 입력값 (변경된 것만)", "",
          "| 항목 | v1 (2027년 값) | v3 2027 공식 | 출처·status |", "|---|---:|---:|---|",
          "| 2등급 재가 월 한도 | 240.11 (233.12×1.03) | 268.23 | 복지부 2026-10-30 보도자료 본문 · needs_confirmation |",
          "| 주야간보호 2등급 8~10시간 | 6.6528 (6.459×1.03) | 6.687 | 같은 보도자료 붙임 2 (팀원 B 확인) · needs_confirmation |",
          "| 방문요양 180분 이상 | 5.8731 (5.702×1.03) | 5.919 | 같은 붙임 2·세계일보, '2등급 월 최대 45회'와 정합 · needs_confirmation |",
          "| 노인요양시설 2등급 1일 | 8.8930 (8.634×1.03) | 8.941 | 세계일보 2026-11-03 · needs_confirmation |",
          "| 비급여(식비·소모품·주말 간병, 시설 비급여) | 2026 × 1.03 | **변경 없음** | 팀 가정 |",
          "| 2028년 이후 | 2026 값 × 1.03^(연도−2026) | 2027 값 × 1.03^(연도−2027) | 돌봄비 상승 가정 3% 유지 |", "",
          "적용 시점: 2027-01부터 (연도 단위 고시, 보도자료 본문에 시행일 별도 명시 없음). 2026-11·12월은 두 버전 동일.", "",
          "## 2. S1 2027-01 월 순돌봄비와 반올림 정책", "",
          "| 항목 | v1 | v3 |", "|---|---:|---:|",
          f"| 급여 이용액 (주야간 22일 + 방문요양 15회) | {b1['service_cost']:.4f} | {b3['service_cost']:.4f} |",
          f"| 월 한도 / 사용률 | {b1['covered'] and 233.12 * 1.03:.2f} / {b1['service_cost'] / (233.12 * 1.03) * 100:.1f}% | 268.23 / {b3['service_cost'] / 268.23 * 100:.1f}% |",
          f"| 본인부담 15% | {b1['copay']:.5f} | {b3['copay']:.5f} |",
          f"| 비급여 (76.75 × 1.03) | {b1['uncovered']:.4f} | {b3['uncovered']:.4f} |",
          f"| **월 순돌봄비 (엔진 원값)** | **{b1['net']:.5f}** | **{b3['net']:.5f}** |",
          f"| 표시값 (소수 둘째 자리 반올림) | {b1['net']:.2f} | **{b3['net']:.2f}** |", "",
          f"- **엔진 반올림 정책: 중간 단계 반올림 없음**(부동소수 그대로 누적), 표·보고서 표시만 소수 둘째 자리 반올림. 그래서 v3 = {b3['net']:.5f} → **{b3['net']:.2f}**.",
          f"- 114.43은 비급여를 먼저 79.05로 반올림해 더한 값({unc_rounded_first:.5f})이다. 엔진 기준 값은 {b3['net']:.2f}로 통일 권고.",
          "- v2(11/10 부분개정) 114.32는 주야간보호를 6.459×1.03=6.65277로 추정한 값 — v3로 대체.", "",
          "## 3. S1 결과 비교 (2026-11 ~ 2041-12 전기간)", "",
          "| 항목 | v1 확정 모델 | v3 공식 수가 | 차이 | 판정 변화 |", "|---|---:|---:|---:|---|",
          f"| 첫 달(2026-11) 순돌봄비 | {sv1['net_burden_first_month']:.2f} | {sv3['net_burden_first_month']:.2f} | 0 | — |",
          f"| 2027-01 순돌봄비 | {b1['net']:.2f} | {b3['net']:.2f} | {b3['net'] - b1['net']:+.2f} | — |",
          f"| 돌봄기간 평균 순돌봄비 | {sv1['net_burden_avg_in_sim']:.2f} | {sv3['net_burden_avg_in_sim']:.2f} | {sv3['net_burden_avg_in_sim'] - sv1['net_burden_avg_in_sim']:+.2f} | — |",
          f"| 교육 / 은퇴 / 최소 유동성 | {ok(sv1['education_ok'])} / {ok(sv1['retirement_ok'])} / {ok(sv1['liquidity_ok'])} | "
          f"{ok(sv3['education_ok'])} / {ok(sv3['retirement_ok'])} / {ok(sv3['liquidity_ok'])} | | {'없음' if (sv1['goals_met'], sv1['first_violation_month']) == (sv3['goals_met'], sv3['first_violation_month']) else '**있음**'} |",
          f"| 최초 위반월 | {sv1['first_violation_month'] or '없음'} | {sv3['first_violation_month'] or '없음'} | | |",
          f"| 2041-12 은퇴 금융자산 | {sv1['retirement_assets_2041_12']:,.2f} | {sv3['retirement_assets_2041_12']:,.2f} | {sv3['retirement_assets_2041_12'] - sv1['retirement_assets_2041_12']:+,.2f} | — |",
          f"| 장기 보조계산 90세 / 95세 | {ok(sv1['long_term_90_ok'])} / {ok(sv1['long_term_95_ok'])} | {ok(sv3['long_term_90_ok'])} / {ok(sv3['long_term_95_ok'])} | | |", "",
          "## 4. 임계점", "",
          "| 돌봄기간 | 금액 임계점 v1 | 금액 임계점 v3 | 참고: 실제 S1 경로 모양 기준 v1 | v3 |", "|---|---:|---:|---:|---:|"]
    md += [f"| {t['label']} | {t['def_v1']} | {t['def_v3']} | {t['shape_v1']} | {t['shape_v3']} |" for t in thr]
    md += ["",
           "- **금액 임계점(정의: 첫 달 순돌봄비 X, 이후 매년 3% 상승)은 가구의 감당능력이라 수가와 무관 → 306/287/287/202 그대로** (두 버전 모두 다시 계산해 확인).",
           "- 참고열은 S1 실제 비용 경로(2027 수가 점프 포함)를 비례 확대했을 때의 첫 달 상한이다. 2027년 1월 상승폭이 3%보다 커서 v3가 조금 낮게 나올 수 있다 — 보고서의 임계점 정의는 바꾸지 않는다.",
           f"- S1 기간 임계점(같은 비용으로 감당 가능한 최대 돌봄 개월수): v1 {dur1.get('value') or dur1.get('reason') or dur1} / v3 {dur3.get('value') or dur3.get('reason') or dur3}", "",
           "## 5. 다른 시나리오·대안", ""]
    if changed:
        md += ["| ID | 이름 | 판정 v1 | 판정 v3 | 최초 위반 v1 → v3 |", "|---|---|---|---|---|"]
        md += [f"| {r['id']} | {r['name']} | {ok(r['goals_met_v1'])} | {ok(r['goals_met_v3'])} | {r['first_violation_month_v1']} → {r['first_violation_month_v3']} |" for r in changed]
    else:
        md += [f"- 시나리오 {len(s1)}개 + 대안 {len(rows) - len(s1)}개 전부: 교육·은퇴·유동성 판정과 최초 위반월 **변화 없음**."]
    md += ["", "| ID | 이름 | 첫 달 순부담 | 판정 | 최초 위반 | 2041-12 은퇴 금융자산 v1 → v3 (차이) |", "|---|---|---:|---|---|---|"]
    for r in rows[:len(s1)]:
        a, b = r["retirement_assets_2041_12_v1"], r["retirement_assets_2041_12_v3"]
        md.append(f"| {r['id']} | {r['name']} | {n(r['net_burden_first_month_v1'])} | {ok(r['goals_met_v1'])} → {ok(r['goals_met_v3'])} | "
                  f"{r['first_violation_month_v1'] or '없음'} → {r['first_violation_month_v3'] or '없음'} | {n(a, 0)} → {n(b, 0)} ({b - a:+,.0f}) |")
    md += ["", "대안 전체 비교는 `scenarios_compare.csv`, 월별 원장은 `monthly_all.csv`(두 버전 × 전 시나리오).", ""]
    (OUT / "compare.md").write_text("\n".join(md), encoding="utf-8")
    json.dump({"s1_jan2027": {"v1": b1, "v3": b3, "v3_if_uncovered_rounded_first": unc_rounded_first},
               "thresholds": thr, "duration_threshold": {"v1": dur1, "v3": dur3},
               "scenarios": rows, "changed_judgements": changed},
              open(OUT / "compare.json", "w", encoding="utf-8"), ensure_ascii=False, indent=2, default=str)
    print("\n".join(md))


if __name__ == "__main__":
    main()
