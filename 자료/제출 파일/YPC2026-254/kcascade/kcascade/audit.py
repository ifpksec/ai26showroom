"""M5 실행 묶음: 시나리오·대안마다 독립 검증(K01~K15) + 조기경보 + 설명(템플릿/LLM)과 금액 일치 검사."""
from __future__ import annotations

from .alerts import alerts_for
from .alternatives import alternative_cases, s7_redesign
from .balance_sheet import balance_sheet
from .care import breakdown, net_path
from .cashflow import simulate
from .explain import check_amounts, facts_from, llm_explanation, template_explanation
from .model import Household
from .scenarios import Case, build_scenarios, ordered, outcome
from . import verify as V

ALT_BASES = ("S1", "S2", "S6", "S8")


def audit_case(case: Case, reported: dict) -> list[dict]:
    hh, sc = case.hh, case.care
    sim = simulate(hh, net_path(hh, sc) if sc else None)
    rows, s = sim.rows, sim.summary
    checks = [V.k02_cash_identity(rows), V.k03_units_timing(hh, rows), V.k04_mortgage(hh, rows),
              V.k05_conservation(hh, rows), V.k06_nps(hh, rows), V.k07_tuition(hh, rows),
              V.k08_contributions(hh, sc, breakdown, rows), V.k09_eligibility(hh, sc), V.k10_liquidity(hh, rows, s),
              V.k11_goals(hh, rows, reported, case.id), V.k13_house(hh, rows, s)]
    k15 = V.k15_caregiver_quit(hh, rows)
    if k15:
        checks.append(k15)
    if sc:
        checks.append(V.k14_threshold(hh, simulate, sc.start, sc.duration, sc.growth,
                                      reported["threshold_same_condition"]))
    return checks, rows


def run_audit(hh: Household, use_llm: bool = False, client=None) -> dict:
    cases = build_scenarios(hh)
    cases["S7"] = s7_redesign(hh, cases["S1"])
    cases = ordered(cases)
    outs = {sid: outcome(c) for sid, c in cases.items()}
    alts = {b: [(c, outcome(c)) for c in alternative_cases(cases[b])] for b in ALT_BASES}

    report = {"household_checks": [V.k01_balance_sheet(hh, balance_sheet(hh))], "cases": {}}
    for sid, c in cases.items():
        report["cases"][sid] = _audit_one(c, outs[sid], [o for _, o in alts.get(sid, [])], use_llm, client)
    for b, pairs in alts.items():
        for c, o in pairs:
            report["cases"][o["id"]] = _audit_one(c, o, None, use_llm, client)
    all_checks = report["household_checks"] + [k for v in report["cases"].values() for k in v["checks"]]
    report["summary"] = {
        "n_cases": len(report["cases"]),
        "n_checks": len(all_checks),
        "n_failed": sum(not k["passed"] for k in all_checks),
        "failed": [(k["id"], k["name"]) for k in all_checks if not k["passed"]],
        "n_alerts": sum(len(v["alerts"]) for v in report["cases"].values()),
        "explanations_ok": all(v["explanation"]["check"]["ok"] for v in report["cases"].values()),
    }
    return report


def _audit_one(case: Case, out: dict, alternatives: list[dict] | None, use_llm: bool, client) -> dict:
    checks, rows = audit_case(case, out)
    facts = facts_from(out, alternatives)
    tmpl = template_explanation(out, alternatives)
    if use_llm:
        exp = llm_explanation(out["id"], facts, tmpl, client=client)
    else:
        exp = {"text": tmpl, "source": "template", "check": check_amounts(tmpl, facts), "notes": []}
    k12 = V._check("K12", "AI 설명과 계산 결과의 금액 일치", exp["check"]["ok"],
                   f"{exp['source']}: 숫자 {exp['check']['n_numbers']}개·연월 {exp['check']['n_months']}개 대조",
                   exp["check"]["unmatched_numbers"] + exp["check"]["unmatched_months"])
    return {"name": out["name"], "goals_met": out["goals_met"], "checks": checks + [k12],
            "alerts": alerts_for(case.hh, case.care, out, rows), "explanation": exp, "facts": facts}
