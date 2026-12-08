"""부록 재료(docs/appendix_materials.md)가 로그·검증 결과와 맞는지."""
import json
import re
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DOC = (ROOT / "docs" / "appendix_materials.md").read_text(encoding="utf-8")


def test_every_log_entry_summarized():
    """logs/ai_verification.md 의 V번호, logs/dev_errors.md 의 E번호가 요약표에 모두 있다 (새 기록이 생기면 요약 추가)."""
    for log, prefix in (("ai_verification.md", "V"), ("dev_errors.md", "E")):
        ids = re.findall(rf"^## ({prefix}\d+)", (ROOT / "logs" / log).read_text(encoding="utf-8"), re.M)
        assert ids
        for i in ids:
            assert f"| {i} |" in DOC, i


def test_verifier_section_matches_audit():
    s = json.loads((ROOT / "outputs" / "m5_audit.json").read_text(encoding="utf-8"))["summary"]
    assert f"검사 {s['n_checks']}건 중 실패 {s['n_failed']}건" in DOC
    for k in range(1, 16):
        assert f"| K{k:02d} |" in DOC


def test_auto_sections_filled():
    for name in ("verifier", "adversarial", "tests"):
        body = re.search(rf"<!-- auto:{name} -->\n(.*?)<!-- /auto:{name} -->", DOC, re.S).group(1)
        assert body.strip(), name
    assert "통과(오류 잡음)" in DOC and "손계산 검산 케이스" in DOC


def test_verification_log_kind_and_v08_detail():
    """5차 5: V08~V11은 '실제 오류' 구분, V08에 수정 전 식·원인·사람 검토·수정 후·재시험이 모두 있다."""
    log = (ROOT / "logs" / "ai_verification.md").read_text(encoding="utf-8")
    for v in ("V08", "V09", "V10", "V11"):
        sec = log.split(f"## {v} ")[1].split("\n## ")[0]
        assert "구분: 실제 오류" in sec, v
    v08 = log.split("## V08 ")[1].split("\n## ")[0]
    for k in ("수정 전 계산식", "오류 원인", "사람 검토", "수정 후 결과", "재시험", "239", "306"):
        assert k in v08, k
    assert "① AI 정답 초안" in DOC and "② 사람 승인 정답" in DOC and "③ 추출·계산 오류" in DOC


def test_logged_test_runner_exists():
    runs = list((ROOT / "logs" / "test_runs").glob("20*.txt"))
    assert runs and "commit:" in runs[-1].read_text(encoding="utf-8")
    assert (ROOT / "logs" / "test_runs" / "hand_checks.md").exists()
