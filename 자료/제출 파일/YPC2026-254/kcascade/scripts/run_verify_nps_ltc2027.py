"""팀원 B 2026-11-10 요청: ① 국민연금 예상액 계산 원장 ② 2027 장기요양 개정값 반영 S1 민감도.
기존 결과(outputs/m2·m3, 3% 가정)는 덮어쓰지 않고 별도 파일로 저장한다.
    python scripts/run_verify_nps_ltc2027.py  → outputs/report/nps_ledger.md, outputs/report/ltc_2027_sensitivity.md (+ .json)
"""
import json
import sys
from collections import OrderedDict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade import months as M  # noqa: E402
from kcascade.care import breakdown, net_path  # noqa: E402
from kcascade.model import CUSTOMER_PATH, household_from_raw, load_policy  # noqa: E402
from kcascade.nps import alpha, basic_monthly_2026  # noqa: E402
from kcascade.scenarios import build_scenarios  # noqa: E402
from kcascade.stress import evaluate  # noqa: E402

OUT = ROOT / "outputs" / "report"
WHO = {"head": "가구주", "spouse": "배우자"}


def load():
    return household_from_raw(json.loads(CUSTOMER_PATH.read_text(encoding="utf-8")), load_policy())


# ---------- ① 국민연금 원장 ----------

def nps_ledger(hh) -> tuple[list[str], dict]:
    A = hh.policy["nps_A_value_2026"].value
    md = ["# 국민연금 예상수령액 계산 원장 (독립 검산용)", "",
          "단위 만원/월, 2026년 가치. 엔진 `kcascade/nps.py` 산식을 그대로 펼친 것. 모든 입력은 가상 설정(status=assumed).", "",
          "## 산식", "",
          "월 기본연금액 = Σ_구간 α_i × (A + B) × (P_i / P) × (1 + 0.05 × n / 12) / 12",
          "",
          f"- A = 2026 A값 {A:.4f} (3,193,511원, 공단 공시, status=needs_confirmation)",
          "- B = 본인 생애 평균 **재평가** 기준소득월액. **모델은 B를 'A의 배수'로 직접 가정**한다 (가구주 1.7A, 배우자 1.2A).",
          "- P = 총 가입월수, P_i = 같은 α가 적용되는 가입월수, n = 240개월(20년) 초과 가입월수",
          "- α(가입 연도별): 1999~2007 1.8 · 2008 1.5 · 2009~2025 1.5 − 0.015×(연도−2008) · **2026년 이후 1.29 (소득대체율 43%)**", ""]
    data = {}
    for p in hh.pensions:
        if p.join_month is None:
            continue
        last = hh.persons[p.owner].last_work_month
        f = basic_monthly_2026(A, p.b_ratio, p.join_month, last)
        groups: "OrderedDict[str, list]" = OrderedDict()
        for m in range(p.join_month, last + 1):
            y = M.year_of(m)
            a = alpha(y)
            key = "2000~2007" if y <= 2007 else ("2008" if y == 2008 else (str(y) if y <= 2025 else f"2026~{M.year_of(last)}"))
            g = groups.setdefault(key, [a, 0])
            g[1] += 1
        P = f["months"]
        rows = [(k, a, n, a * n) for k, (a, n) in groups.items()]
        sum_an = sum(r[3] for r in rows)
        months_43 = sum(r[2] for r in rows if r[0].startswith("2026"))
        b = p.b_ratio * A
        step_ab = A + b
        bonus = 1 + 0.05 * f["over_20y_months"] / 12
        monthly = sum_an / P * step_ab * bonus / 12
        md += [f"## {WHO[p.owner]}", "",
               "| 항목 | 값 |", "|---|---:|",
               f"| 가입 시작 ~ 마지막 납부월 | {M.fmt(p.join_month)} ~ {M.fmt(last)} (60세 퇴직월, 60~64세 미가입) |",
               f"| 총 가입월수 P | {P} |",
               f"| 20년 초과 가입월수 n | {f['over_20y_months']} |",
               f"| B = {p.b_ratio:g} × A | {b:.4f} |",
               f"| A + B | {step_ab:.4f} |",
               f"| 가중평균 α = Σ(α_i × P_i) / P | {sum_an:.4f} / {P} = {sum_an / P:.6f} |",
               f"| 가입기간 가산 (1 + 0.05 × n / 12) | {bonus:.6f} |",
               f"| **월 기본연금액 (2026년 가치)** | **{monthly:.2f}** |",
               f"| 엔진 출력 (`basic_monthly_2026`) | {f['monthly_2026']:.2f} |",
               f"| 2026년 이후(α 1.29, 43%) 적용 월수 | {months_43} / {P} |",
               f"| 수급 개시월 (65세 다음 달) | {M.fmt(p.start_month)} |",
               f"| 개시월 명목액 = 2026 가치 × 1.02^(개시연도−2026) | {p.monthly_at_start:.2f} |", "",
               "<details><summary>α 구간별 가입월수</summary>", "",
               "| 가입 연도 | α | 가입월수 P_i | α × P_i |", "|---|---:|---:|---:|"]
        md += [f"| {k} | {a:.3f} | {n} | {an:.3f} |" for k, a, n, an in rows]
        md += [f"| 합계 | | {P} | {sum_an:.3f} |", "", "</details>", ""]
        assert abs(monthly - f["monthly_2026"]) < 1e-6
        data[p.owner] = {"monthly_2026": f["monthly_2026"], "months": P, "n": f["over_20y_months"], "b_ratio": p.b_ratio,
                         "alpha_weighted": sum_an / P, "months_alpha_129": months_43, "start": M.fmt(p.start_month),
                         "monthly_at_start": p.monthly_at_start}
    md += ["## 공단 산식 대비 반영·단순화 정리", "",
           "| 항목 | 공단 산식 | 모델 | 판정 |", "|---|---|---|---|",
           "| 기간별 소득대체율(α) | 가입 연도별 α, 2026년 이후 43%(α 1.29) | 연도별 α 그대로 적용, 2026년 이후 1.29 | **반영** |",
           "| 20년 초과 가산 | (1 + 0.05n/12) | 동일 | 반영 |",
           "| A값 | 수급 직전 3년 평균(연금 개시 시점) | 2026 A값으로 2026년 가치 계산 → 물가 2%로 개시월까지 증액 | 단순화 |",
           "| B값 | 연도별 기준소득월액 × 재평가율의 평균 | **B = 1.7A / 1.2A 로 직접 가정** (연도별 소득·재평가율 없음) | 단순화 — 연도별 원장 없음 |",
           "| 기준소득월액 상·하한 | 연도별 상·하한 | 미적용 (B=1.7A ≈ 543만 원, 2026 상한 이내로 가정) | 단순화 |",
           "| 크레딧·추납·연기·조기 | 개별 | 미반영 (무급 휴직은 납부예외로 가입월 제외) | 미반영 |", "",
           "- **연도별 기준소득월액·재평가율 원장은 모델에 없다.** 가상고객이라 가입이력을 연도별로 만들지 않고, 생애 평균 재평가소득을 A의 배수로 둔 것이다."
           " 연도별 표를 지금 만들면 B=1.7A·1.2A에 맞춰 역산한 숫자가 되어 독립 검산이 아니다.",
           "- 보고서 표현 권고: \"국민연금 예상액은 공단 산식의 가입 연도별 소득대체율(2026년 이후 43%)을 반영하되, 생애 평균소득(B값)은 A값의 1.7배(가구주)·1.2배(배우자)로 가정한 추정치\".", ""]
    return md, data


# ---------- ② 2027 장기요양 ----------

def path_2027(hh, sc):
    """2026년은 기존 그대로, 2027년부터 2027 수가·한도를 기준으로 매년 sc.growth 상승. 비급여는 기존 가정(2026 × 1.03^t) 유지."""
    pol = hh.policy
    g = str(sc.grade)
    # 2026-11-10 부분개정 버전 재현용: 주야간보호 2027 수가는 당시 미확인이라 2026 × 1.03으로 고정.
    # 공식 수가 전부 반영은 엔진 옵션 ltc_price_table="official2027" (scripts/run_ltc2027_official.py).
    dn27 = pol["ltc_day_night_care_daily_2026"].value[g] * (1 + sc.growth)
    hv27 = pol["ltc_home_visit_180min_2027"].value
    lim27 = pol["ltc_home_monthly_limit_2027"].value[g]
    items = {it["policy_key"]: it["count_per_month"] for it in hh.care["home_service_plan"]["items"]}
    usage27 = dn27 * items["ltc_day_night_care_daily_2026"] + hv27 * items["ltc_home_visit_180min_2026"]
    rate = pol["ltc_copay_rate"].value["home"] * (1 - sc.copay_reduction)
    base = net_path(hh, sc)

    def detail(m):
        y = M.year_of(m)
        k = (1 + sc.growth) ** (y - 2027)
        usage, limit = usage27 * k, lim27 * k
        covered = min(usage, limit)
        unc = sc.home_uncovered * (1 + sc.growth) ** (y - sc.price_base_year)
        return {"usage": usage, "limit": limit, "copay": covered * rate, "over": usage - covered, "uncovered": unc,
                "net": covered * rate + usage - covered + unc}

    def f(m):
        if not sc.in_care(m):
            return 0.0
        if M.year_of(m) < 2027:
            return base(m)
        return detail(m)["net"]
    f.care_active = sc.in_care
    return f, detail, {"dn27": dn27, "hv27": hv27, "lim27": lim27, "usage27": usage27}


def ltc_2027(hh) -> tuple[list[str], dict]:
    case = build_scenarios(hh)["S1"]
    sc = case.care
    f_old = net_path(case.hh, sc)
    f_new, detail, k = path_2027(case.hh, sc)
    ev_old, ev_new = evaluate(case.hh, f_old), evaluate(case.hh, f_new)
    jan27 = M.parse("2027-01")
    b_old = breakdown(case.hh, sc, jan27)
    d_new = detail(jan27)
    in_care = [m for m in range(hh.start, hh.end + 1) if sc.in_care(m)]
    tot_old = sum(f_old(m) for m in in_care)
    tot_new = sum(f_new(m) for m in in_care)

    s_old, s_new = ev_old["summary"], ev_new["summary"]
    ok = lambda v: "충족" if v else "미충족"  # noqa: E731
    thr = json.loads((ROOT / "outputs" / "m2_stress_results.json").read_text(encoding="utf-8"))
    md = ["# [v2 부분개정, 2026-11-10] 2027 장기요양 개정값 반영 — S1 재가돌봄 민감도 (대체됨 → ltc_2027_official.md)", "",
          "단위 만원. 기존 결과(돌봄비 연 3% 가정, `outputs/m2_stress_results.json`·`m3_results.json`)는 **그대로 보존**하고 이 파일에 별도 저장.", "",
          "## 2027 입력값", "",
          "| 항목 | 2026 (기존) | 기존 모델의 2027 (3% 가정) | 2027 개정값 | 출처·status |", "|---|---:|---:|---:|---|",
          f"| 2등급 재가 월 한도 | 233.12 | {233.12 * 1.03:.2f} | **{k['lim27']:.2f}** | 2026-10-30 장기요양위원회 의결(언론), needs_confirmation |",
          f"| 방문요양 180분 수가 | 5.702 | {5.702 * 1.03:.4f} | **{k['hv27']:.3f}** | 언론 1건, needs_confirmation |",
          f"| 주야간보호 2등급 8~10시간 | 6.459 | {6.459 * 1.03:.4f} | {k['dn27']:.4f} | **미공개 → 3% 가정 유지 (assumed, TODO)** |",
          "| 비급여(식비·소모품 16 + 주말 간병 60.75) | 76.75 | 79.05 | 79.05 | 팀 가정, 기존과 동일 |", "",
          "## 2027-01 S1 월 순돌봄비", "",
          "| 항목 | 기존 (3% 가정) | 2027 개정값 |", "|---|---:|---:|",
          f"| 급여 이용액 (주야간 22일 + 방문요양 15회) | {b_old['service_cost']:.2f} | {d_new['usage']:.2f} |",
          f"| 월 한도 | {233.12 * 1.03:.2f} | {d_new['limit']:.2f} |",
          f"| 한도 사용률 | {b_old['service_cost'] / (233.12 * 1.03) * 100:.1f}% | {d_new['usage'] / d_new['limit'] * 100:.1f}% |",
          f"| 본인부담 15% | {b_old['copay']:.2f} | {d_new['copay']:.2f} |",
          f"| 한도 초과 자부담 | {b_old['over_limit']:.2f} | {d_new['over']:.2f} |",
          f"| 비급여 | {b_old['uncovered']:.2f} | {d_new['uncovered']:.2f} |",
          f"| **월 순돌봄비** | **{b_old['net']:.2f}** | **{d_new['net']:.2f}** |", "",
          f"- 36개월 돌봄기간 순돌봄비 합계: 기존 {tot_old:,.2f} → 2027 개정값 {tot_new:,.2f} (차이 {tot_new - tot_old:+.2f}).", "",
          "## 판정·임계점 비교", "",
          "| 항목 | 기존 모델값 (3% 가정) | 2027 개정값 반영 | 변경 이유 | 판정 변화 |", "|---|---|---|---|---|",
          f"| S1 2027-01 순돌봄비 | {b_old['net']:.2f} | {d_new['net']:.2f} | 방문요양 수가 +3.8%(가정 3%보다 높음), 주야간은 미공개라 3% 유지 | — |",
          f"| 2등급 한도 사용률 | {b_old['service_cost'] / (233.12 * 1.03) * 100:.1f}% | {d_new['usage'] / d_new['limit'] * 100:.1f}% | 한도 +15.1% | 서비스 추가 여유 확대 |",
          f"| 교육 목표 | {ok(ev_old['education_ok'])} | {ok(ev_new['education_ok'])} | | 없음 |",
          f"| 은퇴 목표 | {ok(ev_old['retirement_ok'])} | {ok(ev_new['retirement_ok'])} | | 없음 |",
          f"| 최소 유동성 (전 월) | {ok(ev_old['liquidity_ok'])} | {ok(ev_new['liquidity_ok'])} | | 없음 |",
          f"| 2041-12 은퇴 금융자산 | {s_old['retirement_financial_assets']:,.0f} | {s_new['retirement_financial_assets']:,.0f} | 돌봄비 합계 차이 | 없음 |",
          f"| 금액 임계점 36/60/120개월/지속 | {thr_line(thr)} | 동일 | 임계점은 가구가 감당 가능한 순돌봄비 상한 — 비용 구성(수가)과 무관 | 없음 |", "",
          f"- 임계점 대비 여유: 2027-01 순돌봄비 {d_new['net']:.2f}은 36개월 임계점 경로의 2027년 값(306 × 1.03 = {306 * 1.03:.2f})보다 훨씬 낮다.",
          "- 2027 주야간보호 수가가 공개되면 `data/policy_2026.json`의 `ltc_day_night_care_daily_2027`에 넣고 이 스크립트를 다시 돌린다.", ""]
    data = {"inputs": k, "jan2027_old": b_old["net"], "jan2027_new": d_new["net"], "total_old": tot_old, "total_new": tot_new,
            "old": {kk: ev_old[kk] for kk in ("goals_met", "education_ok", "retirement_ok", "liquidity_ok")},
            "new": {kk: ev_new[kk] for kk in ("goals_met", "education_ok", "retirement_ok", "liquidity_ok")},
            "retire_2041_old": s_old["retirement_financial_assets"], "retire_2041_new": s_new["retirement_financial_assets"]}
    return md, data


def thr_line(thr) -> str:
    return " / ".join(str(r["threshold"]) for r in thr["threshold_table"])


def main():
    hh = load()
    md1, d1 = nps_ledger(hh)
    md2, d2 = ltc_2027(hh)
    (OUT / "nps_ledger.md").write_text("\n".join(md1), encoding="utf-8")
    (OUT / "ltc_2027_sensitivity.md").write_text("\n".join(md2), encoding="utf-8")
    json.dump({"nps": d1, "ltc_2027": d2}, open(OUT / "nps_ltc2027.json", "w", encoding="utf-8"),
              ensure_ascii=False, indent=2, default=str)
    print("\n".join(md1 + md2))


if __name__ == "__main__":
    main()
