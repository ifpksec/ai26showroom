"""M4 불일치 검토표 → docs/m4_mismatch_review.md, outputs/m4_adjusted_metrics.json

원래 지표(outputs/m4_extraction_report.*)와 정답 JSON은 읽기만 한다.

    python scripts/build_mismatch_review.py
"""
import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from kcascade.extraction.mismatch import (A, B, C, HUMAN_APPROVER, HUMAN_REVIEWER, adjusted_metrics,  # noqa: E402
                                         extra_rows, final_classification, review_rows, unsupported_numbers)
from kcascade.extraction.stages import stages  # noqa: E402

STAGE_START, STAGE_END = "<!-- stages:6차 -->", "<!-- /stages:6차 -->"


def stage_note(st: dict) -> list[str]:
    b4, b5 = st["attribute_counts_v4"]["bound"], st["adjusted_n"]
    return [f"- 평가기: {st['evaluator']}. 경계(bound) 분모: ① {b4}항목(정답에 bound가 적힌 것만) / "
            f"② {b5['v4']['bound']} / ③ {b5['v5']['bound']} (②③은 '정답 bound 빈 값 + 숫자 값 → exact' 보정 후). "
            "1차 평가기 기록(위 원래 리포트, ① bound 11.1%·대상 27)은 정답 null 속성까지 채점한 값이다."]


def stage_table(st: dict) -> list[str]:
    lines = ["| 지표 | ① 원래 (정답 v4, 보정 없는 채점) | ② 보정 (채점 기준 보정) | "
             f"③ 최종 (정답 v5 + 보정 채점, {st['final_status']}) |", "|---|---:|---:|---:|"]
    for r in st["rows"]:
        lines.append(f"| {r['label']} | {pct(r['original'])} | {pct(r['adjusted'])}{'' if r['adjusted_applied'] else ' (보정 없음)'} "
                     f"| {pct(r['final'])} |")
    return lines


def class_table(fin: list[dict]) -> list[str]:
    c1, c2 = Counter(r["category"] for r in fin), Counter(r["final"] for r in fin)
    lines = ["| 분류 | AI 1차 | 사람 최종 | 변화 |", "|---|---:|---:|---:|"]
    lines += [f"| {k} | {c1[k]} | {c2[k]} | {c2[k] - c1[k]:+d} |" for k in (A, B, C)]
    lines.append(f"| 합계 | {sum(c1.values())} | {sum(c2.values())} | |")
    return lines

DIM_KO = {"missing": "항목 누락", "value": "값", "status": "status", "period": "월/연", "tax_basis": "세전/세후",
          "scope": "scope"}


def pct(x):
    return "-" if x is None else f"{x:.1%}"


def cell(s):
    return str(s).replace("|", "\\|").replace("\n", " ")


def main() -> None:
    rep = json.loads((ROOT / "outputs" / "m4_extraction_report.json").read_text(encoding="utf-8"))
    rows, extras, adj, unsup = review_rows(rep), extra_rows(rep), adjusted_metrics(rep), unsupported_numbers(rep)
    o = rep["evaluation"]["overall"]
    cnt = Counter(r["category"] for r in rows)
    fin = final_classification(rows)
    st = stages(rep)
    reviewed = [r["no"] for r in fin if r["reviewed"]]
    changed = [r["no"] for r in fin if r["changed"]]
    md = ["# M4 실제 추출 불일치 검토표", "",
          f"> AI 1차 분류 뒤 **사람 최종 분류 완료** (6차 결정, 검토자 {HUMAN_REVIEWER}, 승인 {HUMAN_APPROVER}). "
          "'최종 분류(사람)' 칸: 1차에 동의하면 '동의', 개별 판정한 항목은 최종 분류와 사유.",
          "> 원래 지표·보정 지표·AI 1차 분류는 그대로 둔다. 최종 분류가 (다)인 항목만 정답 v5에서 고쳤다 "
          "(`docs/m4_review_changes.md` v4 → v5). 번호 #1~#89는 정답 v4 기준.", "",
          f"- 출처: `outputs/m4_extraction_report.json` (모델 `{rep['model']}`, 모드 {rep['mode']}), "
          "정답 v4(사람 승인 10건), `cache/extractions/C01~C10.json`",
          f"- 불일치 {len(rows)}건 (정답 항목 × 차원 단위: 누락·값·status·월/연·세전/세후·scope·속성) — "
          f"{A} {cnt[A]}건, {B} {cnt[B]}건, {C} {cnt[C]}건" + (f", 미분류 {cnt['미분류']}건" if cnt["미분류"] else ""),
          f"- 정답에 없는 추출 항목 {len(extras)}건 (지표에 안 들어감, 따로 표)", "",
          "## 0. 사람 최종 분류 집계와 지표 3단계", "",
          *class_table(fin), "",
          f"- 사람이 개별 판정한 {len(reviewed)}건: " + ", ".join(f"#{n}" for n in reviewed) + ". 그중 분류가 바뀐 "
          f"{len(changed)}건: " + ", ".join(f"#{n}" for n in changed) + ". 나머지 "
          f"{len(reviewed) - len(changed)}건(scope)은 팀원 B가 처음 (다)를 제안했다가 스키마 정의 확인 후 (나) 유지. "
          f"그 외 {len(fin) - len(reviewed)}건은 1차 분류에 동의.", "",
          *stage_table(st), "", *stage_note(st),
          "- ③은 정답 v5로 캐시를 다시 채점만 한 값(API 호출 없음). "
          + (f"정답 v5 사람 재승인 전이라 '승인 대기' (재승인 대상: {', '.join(st['pending_approval'])})."
             if st["pending_approval"] else "정답 v5는 10건 모두 사람 승인 완료 — ③이 최종 지표다."), "",
          "## 1. 지표 — 원래 지표와 보정 지표", "",
          "| 지표 | 원래 | 보정 | 보정 규칙 |", "|---|---:|---:|---|",
          f"| value_accuracy | {pct(adj['value_accuracy']['original'])} | {pct(adj['value_accuracy']['adjusted'])} "
          f"({adj['value_accuracy']['adjusted_n']}) | 텍스트 값(양쪽 다 숫자 아님)은 원문 포함관계로 비교 (공백·문장부호 제거) |",
          f"| bound 정확도 | {pct(adj['bound']['original'])} (대상 {adj['bound']['original_n']}) | "
          f"{pct(adj['bound']['adjusted'])} ({adj['bound']['adjusted_n']}) | 정답 bound가 비어 있고 정답 값이 숫자면 exact로 간주. 원래 값은 1차 평가기 기록, 보정 값은 7차 평가기(보정 후에도 정답이 빈 bound는 미채점) |"]
    for k in ("field_recall", "status_accuracy", "period_accuracy", "tax_basis_accuracy", "scope_accuracy",
              "false_confirmation_rate", "false_confirm_share", "evidence_valid_rate"):
        md.append(f"| {k} | {pct(o[k])} | (보정 없음) | |")
    n_num = sum(u["numeric"] for u in unsup)
    md += ["", f"- 근거 없는 숫자 (number_not_in_evidence): **{n_num}건**. 근거 검증 오류 전체 {len(unsup)}건:"]
    md += [f"  - {u['cid']} `{u['field']}`: {u['error']} ({'숫자' if u['numeric'] else '숫자 아님 — 텍스트 값'})" for u in unsup]
    n0, n1 = adj["bound"]["original_n"], int(adj["bound"]["adjusted_n"].split("/")[1])
    if n1 != n0:
        md.append(f"- 보정 bound의 분모가 {n0} → {n1}로 바뀐 것은, 정답·예측이 둘 다 비어 있어 원래 분모에서 빠졌던 숫자 항목 "
                  f"{n1 - n0}건이 보정 후 '정답 exact vs 예측 없음'으로 들어왔기 때문이다.")
    md += ["",
           "## 2. 불일치 항목 (정답 항목 기준)", "",
           "| # | 상담 | 항목(field) | 차원 | 정답 | AI 추출 | AI 1차 분류 | 사유 | 정답 근거 원문 | AI 근거 원문 | 최종 분류(사람) |",
           "|---:|---|---|---|---|---|---|---|---|---|---|"]
    for i, r in enumerate(rows, 1):
        dim = DIM_KO.get(r["dim"], r["dim"].replace("attr:", "속성 "))
        md.append(f"| {i} | {r['cid']} | `{r['field']}` | {dim} | {cell(r['gold'])} | {cell(r['pred'])} | {r['category']} | "
                  f"{cell(r['reason'])} | {cell(r['gold_evidence'])} | {cell(r['pred_evidence'])} | "
                  f"{'동의' if not fin[i - 1]['reviewed'] else cell(fin[i - 1]['final'] + ' — ' + fin[i - 1]['final_note'])} |")
    md += ["", "## 3. 정답에 없는 추출 항목 (지표 미반영)", "",
           "6차 결정의 최종 분류 대상(#1~#89)이 아니다 — 지표에 안 들어가 AI 1차 분류만 둔다.", "",
           "| # | 상담 | 항목(field) | AI 추출 | AI 1차 분류 | 사유 | AI 근거 원문 |", "|---:|---|---|---|---|---|---|"]
    for i, r in enumerate(extras, 1):
        md.append(f"| {i} | {r['cid']} | `{r['field']}` | {cell(r['pred'])} | {r['category']} | {cell(r['reason'])} | "
                  f"{cell(r['pred_evidence'])} |")
    md += ["", "## 4. 분류 기준 (AI 1차)", "",
           f"- {A}: 원문과 팀 기준(정답지 v3·v4 결정)에 비춰 AI 출력이 틀림.",
           f"- {B}: 의미는 같거나 채점 규칙이 정해지지 않아 틀린 것으로 집계됨 (null vs unknown, 텍스트 포함관계, "
           "period 불일치가 값 오답으로 중복 집계, household/individual 정의 모호 등).",
           f"- {C}: 원문만 보면 AI 쪽이 타당하거나 같은 상황에서 정답끼리 기준이 다름 — 정답 재검토 후보. "
           "정답 수정은 사람이 하고 재승인(`scripts/approve_answer.py`)해야 한다.",
           "- 같은 정답 항목에서 여러 차원이 틀리면 차원마다 한 줄씩 적었다.", ""]
    (ROOT / "docs" / "m4_mismatch_review.md").write_text("\n".join(md), encoding="utf-8")
    (ROOT / "outputs" / "m4_adjusted_metrics.json").write_text(
        json.dumps({"adjusted": adj, "unsupported_numbers": unsup, "category_counts": cnt,
                    "final_category_counts": Counter(r["final"] for r in fin), "human_reviewed": reviewed,
                    "human_changed": changed}, ensure_ascii=False, indent=2), encoding="utf-8")
    (ROOT / "outputs" / "m4_stages.json").write_text(json.dumps(st, ensure_ascii=False, indent=2), encoding="utf-8")
    # 원래 리포트(동결된 run_m4.py가 만든 것) 뒤에 3단계 표를 붙인다 — 원래 내용은 그대로
    rp = ROOT / "outputs" / "m4_extraction_report.md"
    body = rp.read_text(encoding="utf-8").split(STAGE_START)[0].rstrip("\n")
    block = [STAGE_START, "", "## 지표 3단계 (6차, 7차 평가기로 재계산) — 원래 / 보정 / 최종", "",
             "`python scripts/build_mismatch_review.py`가 붙인 절. 위의 원래 지표는 바꾸지 않는다.", "",
             *stage_table(st), "", *stage_note(st), "", "불일치 89건 분류 (`docs/m4_mismatch_review.md`):", "", *class_table(fin), "",
             f"- 분류가 바뀐 {len(changed)}건: " + ", ".join(f"#{n}" for n in changed), STAGE_END]
    rp.write_text(body + "\n\n" + "\n".join(block) + "\n", encoding="utf-8")
    print(f"불일치 {len(rows)}건 1차 {dict(cnt)} → 최종 {dict(Counter(r['final'] for r in fin))}, 바뀐 {changed}, "
          f"③ {st['final_status']} {st['pending_approval']}")


if __name__ == "__main__":
    main()
