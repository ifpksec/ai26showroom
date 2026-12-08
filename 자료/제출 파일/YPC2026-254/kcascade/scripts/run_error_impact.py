"""오류 영향 분석 (5차 6, 부록 ③) → outputs/report/error_impact.md, outputs/error_impact.json

정답 JSON 사본에 대표 추출 오류를 하나씩 넣고, 막는 장치와 엔진 결과 변화를 표로 낸다. LLM 호출 없음.

    python scripts/run_error_impact.py
"""
import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.error_impact import run  # noqa: E402
from kcascade.model import load_household  # noqa: E402


def yn(v):
    return "—" if v is None else ("예" if v else "아니오")


def verdict(r):
    return "충족" if r["goals_met"] else f"미충족 ({r['first_violation']})"


def _verdict_line(rows: list[dict]) -> str:
    changed = [r["id"] for r in rows if r["verdict_changed"]]
    up = [r["id"] for r in rows if r["if_passed"]["retirement_assets"] > r["gold"]["retirement_assets"]]
    down = [r["id"] for r in rows if r["if_passed"]["retirement_assets"] < r["gold"]["retirement_assets"]]
    head = (f"- 판정·권고 대안이 바뀐 오류: {', '.join(changed)}." if changed else
            "- 이 예시 가구는 첫 달 순부담이 임계점보다 크게 낮아, 다섯 오류 모두 판정·권고 대안은 그대로다.")
    return (head + f" 은퇴 시점 금융자산은 순부담을 낮추는 오류({'·'.join(up) or '없음'})에서 과대평가되고, "
            f"높이는 오류({'·'.join(down) or '없음'})에서 과소평가된다.")


def render(rows: list[dict]) -> str:
    out = ["# 오류 영향 분석 (부록 ③)", "",
           "정답 JSON(`data/consultations/answers/`)을 복사해 대표 오류를 하나씩 넣었다. 실제 LLM 호출은 없다.",
           "‘막는 장치’는 오류가 들어간 항목 그대로 검사한 결과이고, ‘통과했다면’은 사람이 오류를 못 보고 "
           "입력 승인까지 했을 때의 엔진 결과다. 단위 만원.", "",
           "## 1. 막는 장치", "",
           "| ID | 주입한 오류 | ① 근거·규칙 검증 | ② 매핑 | ③ 입력 승인 게이트가 막음 | ④ 게이트 우회 시 K08 탐지 | 자동 차단 |",
           "|---|---|---|---|:-:|:-:|:-:|"]
    for r in rows:
        g = r["guards"]
        v = "; ".join(g["validation_errors"] + [f"경고 {w}" for w in g["validation_warnings"]]) or "통과(못 잡음)"
        out.append(f"| {r['id']} | {r['error']} | {v} | {g['mapping']} | {yn(g['gate_blocks'])} | "
                   f"{yn(g['k08_detects_bypass'])} | {yn(r['auto_blocked'])} |")
    out += ["", "## 2. 통과했다면 — 엔진 결과 변화", "",
            "| ID | 첫 달 고객 순부담 (정답 → 오류) | 임계점 (정답 → 오류) | 판정 (정답 → 오류) | 권고 대안 (정답 → 오류) "
            "| 은퇴 시점 금융자산 (정답 → 오류, 차이) | 가정 |",
            "|---|---|---|---|---|---|---|"]
    for r in rows:
        a, b = r["gold"], r["if_passed"]
        d = b["retirement_assets"] - a["retirement_assets"]
        out.append(f"| {r['id']} | {a['net_first_month']:,.2f} → {b['net_first_month']:,.2f} | {a['threshold']} → "
                   f"{b['threshold']} | {verdict(a)} → {verdict(b)} | {a['recommendation']} → {b['recommendation']} | "
                   f"{a['retirement_assets']:,.2f} → {b['retirement_assets']:,.2f} ({d:+,.2f}) | {r['if_passed_note']} |")
    out += ["", "## 3. 읽는 법", "",
            "- 임계점은 고객 가구가 감당 가능한 월 최대 **순**돌봄비라서 분담·비용 오류가 들어가도 바뀌지 않는다 "
            "(설계서 Ⅱ-3). 바뀌는 것은 고객 순부담과 그에 따른 판정·자산이다.",
            _verdict_line(rows),
            "- 분담 오류(E1·E2·E5)는 입력 승인 게이트가 사람 승인 전에는 모두 막는다. 게이트가 고장나 미승인 분담이 "
            "들어가면 독립 검증기 K08이 잡는다. 사람이 승인해 버린 뒤의 오류(예: E5 종료월)는 K08도 못 잡으므로 "
            "승인 화면의 원문 근거 대조가 마지막 장치다.",
            "- 비용 오류(E3·E4)는 상담 속 비용 추정이 엔진 입력이 아니어서 구조적으로 막힌다. 다만 근거·규칙 검증은 "
            "scope·bound 오표기를 잡지 못한다 — 정답 대비 평가(`outputs/m4_*`)에서 잘못된 확정률로만 드러난다.",
            "- E2만 근거 검증이 경고(hedged_confirmed: '아직')를 낸다. 경고는 차단이 아니라 사람 검토 요청이다.", ""]
    return "\n".join(out)


def main() -> None:
    rows = run(load_household())
    (ROOT / "outputs" / "report").mkdir(parents=True, exist_ok=True)
    (ROOT / "outputs" / "error_impact.json").write_text(json.dumps(rows, ensure_ascii=False, indent=2, default=str),
                                                        encoding="utf-8")
    (ROOT / "outputs" / "report" / "error_impact.md").write_text(render(rows), encoding="utf-8")
    print(render(rows))


if __name__ == "__main__":
    main()
