"""최종 버전 고정용 매니페스트: 코드·입력·프롬프트 해시, 테스트 결과, 결과 파일 해시 → outputs/release_manifest.json
    python scripts/release_manifest.py
"""
import datetime as dt
import hashlib
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
from kcascade.extraction.holdout import check_freeze  # noqa: E402


def sha(p: Path) -> str:
    return hashlib.sha256(p.read_bytes()).hexdigest()


def tree(glob: str) -> tuple[str, int]:
    files = sorted(p for p in ROOT.glob(glob) if p.is_file() and "__pycache__" not in p.parts)
    h = hashlib.sha256()
    for p in files:
        h.update(str(p.relative_to(ROOT)).encode())
        h.update(sha(p).encode())
    return h.hexdigest(), len(files)


def main():
    code, n_code = tree("kcascade/**/*.py")
    app, _ = tree("app/*.py")
    tests, n_tests_files = tree("tests/**/*.py")
    r = subprocess.run([sys.executable, "-m", "pytest", "-q"], cwd=ROOT, capture_output=True, text=True)
    last = r.stdout.strip().splitlines()[-1]
    fr = check_freeze()
    head = subprocess.run(["git", "rev-parse", "HEAD"], cwd=ROOT, capture_output=True, text=True).stdout.strip()
    outs = ["outputs/m1_baseline_cashflow.csv", "outputs/m2_stress_results.json", "outputs/m3_results.json",
            "outputs/m3_scenarios.csv", "outputs/m3_alternatives.csv", "outputs/m4_extraction_report.json",
            "outputs/m5_audit.json", "outputs/holdout/run_record.json", "outputs/ltc2027/compare.json",
            "outputs/ltc2027/monthly_all.csv"]
    man = {
        "generated_at": dt.datetime.now().isoformat(timespec="seconds"),
        "parent_commit_at_generation": head,
        "commit_relationship": ("이 매니페스트는 parent_commit_at_generation 커밋의 작업 트리에서 테스트를 돌려 만들고, "
                                "바로 다음 커밋(매니페스트·테스트 기록만 추가)에 함께 커밋한다. 따라서 코드·입력·결과 파일은 "
                                "parent 커밋과 같고, 해시로 확인할 수 있다."),
        "model_versions": {
            "v1_growth3": "확정 모델 — 2026 장기요양 수가·한도 × 연 3% (Assumptions.ltc_price_table='growth3', 기본). 보고서 본문 기준",
            "v3_official2027": "2027 공식 수가·한도 반영 검증 버전 (ltc_price_table='official2027'). 결과 outputs/ltc2027/",
        },
        "code_sha256": {"kcascade": code, "kcascade_files": n_code, "app": app, "tests": tests, "test_files": n_tests_files},
        "inputs_sha256": {p: sha(ROOT / p) for p in ("data/customer_example.json", "data/policy_2026.json")},
        "extraction_freeze": {"ok": fr["ok"], "combined_sha256": fr["combined_sha256"]},
        "pytest": last,
        "outputs_sha256": {p: sha(ROOT / p) for p in outs if (ROOT / p).exists()},
    }
    # 이전 매니페스트는 덮어쓰지 않고 보존: outputs/release_manifests/<생성시각>_<당시 부모 커밋>.json
    cur = ROOT / "outputs" / "release_manifest.json"
    if cur.exists():
        old = json.loads(cur.read_text(encoding="utf-8"))
        arch = ROOT / "outputs" / "release_manifests"
        arch.mkdir(exist_ok=True)
        tag = old.get("generated_at", "unknown").replace(":", "")[:15] + "_" + old.get("parent_commit_at_generation", "")[:7]
        (arch / f"{tag}.json").write_text(cur.read_text(encoding="utf-8"), encoding="utf-8")
        man["previous_manifests"] = sorted(str(q.relative_to(ROOT)) for q in arch.glob("*.json"))
    (ROOT / "outputs" / "release_manifest.json").write_text(json.dumps(man, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps(man, ensure_ascii=False, indent=2))
    return 0 if r.returncode == 0 and fr["ok"] else 1


if __name__ == "__main__":
    sys.exit(main())
