"""M5 독립 검증기 + 조기경보 + AI 설명(템플릿 우선) 실행: outputs/m5_* 저장 후 요약 출력.

    python scripts/run_m5.py          # 템플릿 설명
    python scripts/run_m5.py --llm    # ANTHROPIC_API_KEY 있으면 LLM 설명 시도 (금액 불일치면 템플릿으로 대체), 없으면 cache/ 재생
"""
import argparse
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.audit import run_audit  # noqa: E402
from kcascade.model import load_household  # noqa: E402

SOURCE_LABEL = {"template": "템플릿 설명", "cache": "저장된 결과 재생", "live": "실시간 AI 설명"}


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--llm", action="store_true")
    args = ap.parse_args()
    rep = run_audit(load_household(), use_llm=args.llm)
    out = ROOT / "outputs"
    out.mkdir(exist_ok=True)
    (out / "m5_audit.json").write_text(json.dumps(rep, ensure_ascii=False, indent=2, default=str), encoding="utf-8")

    s = rep["summary"]
    md = ["# M5 독립 검증 · 조기경보 · 설명 리포트", "",
          f"- 대상: 시나리오·대안 {s['n_cases']}건, 검증 {s['n_checks']}건 — **실패 {s['n_failed']}건**",
          f"- 조기경보 {s['n_alerts']}건, 설명 금액 일치: {'전부 일치' if s['explanations_ok'] else '불일치 있음'}", ""]
    md += ["## 검증 체크리스트 (설계서 Ⅶ-1)", "| ID | 항목 | 통과 | 대상 |", "|---|---|---|---|"]
    by_id: dict[str, list] = {}
    for k in rep["household_checks"]:
        by_id.setdefault(k["id"], []).append(("가구", k))
    for cid, c in rep["cases"].items():
        for k in c["checks"]:
            by_id.setdefault(k["id"], []).append((cid, k))
    for kid in sorted(by_id):
        items = by_id[kid]
        n_ok = sum(k["passed"] for _, k in items)
        md.append(f"| {kid} | {items[0][1]['name'].split(' (')[0]} | {n_ok}/{len(items)} | "
                  f"{', '.join(c for c, k in items if not k['passed']) or '전체 통과'} |")
    if s["failed"]:
        md += ["", "### 실패 상세"]
        for cid, c in rep["cases"].items():
            for k in c["checks"]:
                if not k["passed"]:
                    md.append(f"- {cid} {k['id']}: {k['failures']}")
    md += ["", "## 조기경보 (시나리오 S0~S8)", "| 시나리오 | 규칙 | 긴급도 | 예상 시점 | 내용 | 다시 분석할 입력값 |",
           "|---|---|---|---|---|---|"]
    for cid, c in rep["cases"].items():
        if "-" in cid:
            continue
        for a in c["alerts"]:
            md.append(f"| {cid} | {a['rule']} {a['title']} | {a['urgency']} | {a['month'] or '-'} | {a['cause']} | "
                      f"{', '.join(a['reanalyze_inputs'])} |")
    md += ["", "> 긴급도는 예상 시점까지 남은 시간 기준(12개월 이내 high). 중요도가 아니다. AFPK 6단계 모니터링 계획과 연결.", "",
           "## 설명 (시나리오 S0~S8)"]
    for cid, c in rep["cases"].items():
        if "-" in cid:
            continue
        e = c["explanation"]
        md += [f"### {cid} — {SOURCE_LABEL[e['source']]} / 금액 일치 {'OK' if e['check']['ok'] else 'NG'}", "",
               e["text"], ""]
        for n in e.get("notes", []):
            md.append(f"> {n}")
    (out / "m5_audit.md").write_text("\n".join(md) + "\n", encoding="utf-8")
    print(f"검증 {s['n_checks']}건 중 실패 {s['n_failed']}건 / 경보 {s['n_alerts']}건 / 설명 금액 일치 {s['explanations_ok']}")
    print(f"출력: {out / 'm5_audit.md'}, {out / 'm5_audit.json'}")


if __name__ == "__main__":
    main()
