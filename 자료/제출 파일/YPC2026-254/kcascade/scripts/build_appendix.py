"""docs/appendix_materials.md 의 자동 구간(검증기 결과, 적대적 테스트, 테스트 수·손계산 케이스)을 다시 만든다.

먼저 `python scripts/run_m5.py` 로 outputs/m5_audit.json 을 최신으로 만든 뒤 실행한다.

    python scripts/build_appendix.py
"""
import ast
import json
import re
import subprocess
import sys
from collections import defaultdict
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = ROOT / "docs" / "appendix_materials.md"
sys.path.insert(0, str(ROOT))


def _doc_first_line(fn: ast.FunctionDef) -> str:
    d = ast.get_docstring(fn) or ""
    return d.strip().splitlines()[0] if d.strip() else ""


def test_functions(path: Path) -> list[ast.FunctionDef]:
    tree = ast.parse(path.read_text(encoding="utf-8"))
    return [f for f in tree.body if isinstance(f, ast.FunctionDef) and f.name.startswith("test_")]


def verifier_section() -> str:
    from kcascade import verify  # noqa: F401  (체크 이름은 audit 결과에 들어 있음)
    audit = json.loads((ROOT / "outputs" / "m5_audit.json").read_text(encoding="utf-8"))
    name, n, ok = {}, defaultdict(int), defaultdict(int)
    for k in audit["household_checks"] + [k for c in audit["cases"].values() for k in c["checks"]]:
        name.setdefault(k["id"], re.sub(r"\s*\(S\d[^)]*\)$", "", k["name"]))  # 케이스 이름 꼬리 제거
        n[k["id"]] += 1
        ok[k["id"]] += bool(k["passed"])
    s = audit["summary"]
    lines = [f"시나리오·대안 {s['n_cases']}개 케이스, 검사 {s['n_checks']}건 중 실패 {s['n_failed']}건.", "",
             "| 검사 | 내용 | 적용 케이스 | 통과 |", "|---|---|---:|---:|"]
    lines += [f"| {k} | {name[k]} | {n[k]} | {ok[k]} |" for k in sorted(name)]
    lines += ["", "K14는 돌봄 없는 S0에는 해당 없음, K15는 간병퇴직 가구(S8과 S8 대안 A1~A5)에만 적용."]
    return "\n".join(lines)


def adversarial_section() -> str:
    files = sorted((ROOT / "tests" / "adversarial").glob("test_*.py"))
    r = subprocess.run([sys.executable, "-m", "pytest", "-q", "-rA", "--tb=no", "-p", "no:cacheprovider",
                        *[str(f) for f in files]], cwd=ROOT, capture_output=True, text=True)
    status = {}
    for line in r.stdout.splitlines():
        m = re.match(r"(PASSED|FAILED|ERROR) (\S+?)::(\S+)", line)
        if m:
            status[(Path(m.group(2)).name, m.group(3).split("[")[0])] = m.group(1)
    lines = ["| 파일 | 테스트 | 망가뜨린 내용 | 결과 |", "|---|---|---|---|"]
    n = n_ok = 0
    for f in files:
        for fn in test_functions(f):
            st = status.get((f.name, fn.name), "미실행")
            n += 1
            n_ok += st == "PASSED"
            lines.append(f"| {f.name} | `{fn.name}` | {_doc_first_line(fn) or '-'} | "
                         f"{'통과(오류 잡음)' if st == 'PASSED' else st} |")
    return "\n".join([f"적대적 테스트 {n}개 중 통과 {n_ok}개.", ""] + lines)


def tests_section() -> str:
    r = subprocess.run([sys.executable, "-m", "pytest", "--collect-only", "-q", "-p", "no:cacheprovider"],
                       cwd=ROOT, capture_output=True, text=True)
    m = re.search(r"(\d+) tests? collected", r.stdout)
    total = int(m.group(1)) if m else None
    hand = []
    for f in sorted((ROOT / "tests").rglob("test_*.py")):
        for fn in test_functions(f):
            d = ast.get_docstring(fn) or ""
            if "hand_calc" in fn.name or "손계산" in d:
                hand.append((f.relative_to(ROOT / "tests").as_posix(), fn.name, " ".join(d.split())))
    lines = [f"pytest 수집 테스트 **{total}개** (매개변수 케이스 포함). 손계산 검산 케이스 {len(hand)}개:", "",
             "| 파일 | 테스트 | 손계산 내용 (값 포함, 독스트링) |", "|---|---|---|"]
    lines += [f"| {p} | `{n}` | {d or '-'} |" for p, n, d in hand]
    return "\n".join(lines)


def holdout_lines() -> list[str]:
    """부록 ②-2: 개발셋 vs 미공개 (outputs/holdout_comparison.json, run_record.json은 읽기만)."""
    import json
    from collections import Counter

    from kcascade.extraction.holdout_review import review_rows
    p = ROOT / "outputs" / "holdout_comparison.json"
    if not p.exists():
        return []
    cmp_ = json.loads(p.read_text(encoding="utf-8"))
    ho = cmp_["holdout"]
    rows = review_rows()
    cnt = Counter(r["category"] for r in rows)
    dims = Counter((r["category"], r["dim"]) for r in rows)
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    out = ["", "#### 개발셋 vs 미공개 (독립 평가, 1회)", "",
           f"추출 프롬프트·코드를 동결(`{ho['freeze_combined_sha256'][:12]}…`)한 뒤 팀원이 직접 쓴 미공개 상담 "
           f"{ho['n_consultations']}건({', '.join(ho['ids'])}, 정답 {ho['n_items']}항목·미확정 {ho['n_unconfirmed']})을 "
           f"한 번만 실행했다(모델 `{ho['model']}`, {ho['mode']}). 점수는 `outputs/holdout/holdout_report.md` 그대로이며 "
           f"개발셋과 합산하지 않는다. {cmp_['not_evaluated']}.", "",
           "| 지표 | 개발셋 ① 원래 | 개발셋 ③ 최종 | 미공개 |", "|---|---:|---:|---:|"]
    out += [f"| {d['label']} | {pct(d['dev_original'])} | {pct(d['dev_final'])} | {pct(d['holdout'])} |"
            for d in cmp_["dimensions"]]
    out += ["", f"미공개 불일치 {len(rows)}건 AI 1차 분류 (`docs/holdout_mismatch_review.md`, **최종 분류는 사람 검토 대기**, "
            "점수에는 반영하지 않음):", "",
            "| AI 1차 분류 | 건수 | 차원별 |", "|---|---:|---|"]
    from kcascade.extraction.holdout_review import DIM_KO
    from kcascade.extraction.mismatch import A, B, C
    for k in (A, B, C):
        det = ", ".join(f"{DIM_KO[d]} {n}" for (c, d), n in sorted(dims.items()) if c == k)
        out.append(f"| {k} | {cnt[k]} | {det} |")
    out += ["",
            f"- 미공개 잘못된 확정률 {pct(next(d['holdout'] for d in cmp_['dimensions'] if d['key'] == 'false_confirmation_rate'))}"
            f"는 미확정 {ho['n_unconfirmed']}항목 중 {ho['n_false_confirm']}항목(H01 가구주 희망 공사비 상한 150)이다. 개발셋 기준(개인 희망 "
            "진술은 confirmed)과 정답(needs_confirmation)이 갈려 AI 1차 분류는 (다) 정답 의심 — 사람 판단 필요.",
            "- field 회수율·status가 개발셋보다 낮다. 누락 6건은 모두 AI가 같은 정보를 다른 항목·속성에 담은 경우로 1차 분류는 "
            "(나) 항목 분할 기준 차이이고, status 불일치는 개발셋과 같은 'AI가 확정 진술을 미확정으로 낮춤' 유형이 대부분이다.",
            "- 이 분류는 결과를 본 뒤 작성했다. 이것으로 프롬프트·평가기·정답을 고치면 그 뒤 결과는 독립 평가가 아니다."]
    return out


def m4_section() -> str:
    """부록 ②: AI가 매긴 점수 → 사람이 불일치 89건을 원인별로 재판정 → 정답 v5 (6차). 숫자는 outputs/m4_*.json에서."""
    from collections import Counter

    from kcascade.extraction.mismatch import A, B, C, final_classification, review_rows
    from kcascade.report import load_json, m4_facts
    f = m4_facts()
    st = load_json("m4_stages.json")
    fin = final_classification(review_rows())
    c1, c2 = Counter(r["category"] for r in fin), Counter(r["final"] for r in fin)
    reviewed = [r for r in fin if r["reviewed"]]
    o = f["overall"]
    pct = lambda x: f"{x:.1%}"  # noqa: E731
    lines = [f"실제 Claude API 추출(모델 `{f['model']}`, {f['mode']}, 저장 결과 `cache/extractions/`) × 사람 승인 정답 "
             f"{f['n_answers']}건 ({o['n_gold_items']}항목, 그중 미확정 {o['n_gold_unconfirmed']}항목).", "",
             "**흐름**: ① AI 추출을 정답 v4로 채점(원래 지표) → ② 채점 기준만 보정(보정 지표) → "
             f"AI가 불일치 {len(fin)}건을 (가)/(나)/(다)로 1차 분류 → 사람(팀원 B 검토, 팀원 A 승인)이 {len(fin)}건을 원인별로 "
             "다시 판정 → 최종 (다) 항목만 고쳐 정답 v5 → ③ 정답 v5 + 보정 채점(최종 지표, 캐시 재채점·API 호출 없음).", "",
             "| 지표 | ① 원래 | ② 보정 | ③ 최종 |", "|---|---:|---:|---:|"]
    for r in st["rows"]:
        lines.append(f"| {r['label']} | {pct(r['original'])} | {pct(r['adjusted'])} | {pct(r['final'])} |")
    lines += [f"| **근거 없는 숫자** (number_not_in_evidence) | **{f['unsupported_numbers']}건** | | |", "",
              f"평가기는 7차 보완판이다({st['evaluator']}). 경계(bound) 분모: ① {st['attribute_counts_v4']['bound']}항목"
              f"(정답에 bound가 적힌 것만) / ② {st['adjusted_n']['v4']['bound']} / ③ {st['adjusted_n']['v5']['bound']}. "
              "1차 평가기는 정답 null 속성도 채점해 ① bound가 11.1%(대상 27)였다 — 나머지 지표는 1차와 같다.", "",
              (f"③은 **승인 대기** — 정답 v5를 사람이 다시 승인해야 확정 (재승인 대상: {', '.join(st['pending_approval'])}). "
               if st["pending_approval"] else "③은 **최종 지표** — 정답 v5 10건 모두 사람 승인 완료. ")
              + "보정 규칙: 정답 bound가 비어 있고 값이 숫자면 "
              "exact로 간주 / 텍스트 값은 원문 포함관계로 비교. 원래 지표·보정 지표·AI 1차 분류는 지우지 않고 둔다.", "",
              f"불일치 {len(fin)}건 분류 (`docs/m4_mismatch_review.md`):", "",
              "| 분류 | AI 1차 | 사람 최종 |", "|---|---:|---:|"]
    lines += [f"| {k} | {c1[k]} | {c2[k]} |" for k in (A, B, C)]
    lines += ["", f"**AI 비판적 검증 사례 — 사람이 개별 판정한 {len(reviewed)}건** (그 외 {len(fin) - len(reviewed)}건은 "
              "AI 1차 분류에 동의):", "",
              "| # | 상담 | 항목 · 차원 | AI 1차 | 사람 최종 | 사람 판단 |", "|---:|---|---|---|---|---|"]
    for r in reviewed:
        lines.append(f"| {r['no']} | {r['cid']} | `{r['field']}` · {r['dim'].replace('attr:', '속성 ')} | {r['category']} | "
                     f"{r['final']} | {r['final_note']} |")
    lines += ["", f"- 분류가 바뀐 것은 {sum(r['changed'] for r in reviewed)}건(AI가 정답 문제나 채점 문제로 돌린 것을 사람이 "
              "AI 오류로 판정). scope 7건은 팀원 B가 처음 (다)를 제안했다가 스키마 정의를 확인하고 (나)로 유지했다.",
              "- **한계 (스키마 공백)**: 추출 지시문에서 individual/household는 의견·선호용으로만 정의돼 있고, 금액 scope"
              "(family_total/client_share/sibling/mother)에는 개인 소득·재고용에 쓸 값이 없다. 개발셋 지표의 scope 오답 일부는 "
              "이 공백 때문이다. 추출 프롬프트는 동결돼 이번에 고치지 않았고, 미공개 상담 정답에는 '고객 가구의 소득·자산·부채는 "
              "household' 규칙을 쓴다 (`docs/holdout_template.md`).",
              "- 정답 v5 수정 내역: 최종 (다) 14항목 중 원문으로 방향이 정해진 11항목은 수정안대로, 원문만으로 정해지지 않은 "
              "어머니 연금 tax_basis 3항목은 사람이 결정(C01·C07 unknown, C03 after_tax) — `docs/m4_review_changes.md` v4 → v5. "
              "이후 사람이 10건 모두 재승인."]
    lines += holdout_lines()
    return "\n".join(lines)


def replace_auto(text: str, name: str, body: str) -> str:
    pat = re.compile(rf"(<!-- auto:{name} -->\n).*?(<!-- /auto:{name} -->)", re.S)
    if not pat.search(text):
        raise SystemExit(f"marker auto:{name} 없음")
    return pat.sub(lambda m: m.group(1) + body + "\n" + m.group(2), text)


def main() -> None:
    text = DOC.read_text(encoding="utf-8")
    for name, fn in (("m4", m4_section), ("verifier", verifier_section), ("adversarial", adversarial_section),
                     ("tests", tests_section)):
        text = replace_auto(text, name, fn())
    DOC.write_text(text, encoding="utf-8")
    print(f"갱신: {DOC.relative_to(ROOT)}")


if __name__ == "__main__":
    main()
