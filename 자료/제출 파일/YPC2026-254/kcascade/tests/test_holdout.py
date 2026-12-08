"""5차 7: 미공개 평가 — 동결 해시 기록·확인, 1회 실행 점검 (임시 폴더에서)."""
import pytest

from kcascade.extraction import holdout as H


@pytest.fixture
def env(tmp_path):
    (tmp_path / "a.py").write_text("PROMPT = 'v1'\n")
    (tmp_path / "b.py").write_text("x = 1\r\n")
    ho = tmp_path / "holdout"
    ho.mkdir()
    return {"root": tmp_path, "freeze": tmp_path / "freeze.json", "ho": ho, "run": tmp_path / "out" / "run.json",
            "files": ["a.py", "b.py"]}


def test_record_then_check_detects_change(env):
    rec = H.record_freeze(env["root"], env["freeze"], env["ho"], env["files"], by="T")
    assert len(rec["combined_sha256"]) == 64 and set(rec["files"]) == {"a.py", "b.py"}
    assert H.check_freeze(env["root"], env["freeze"])["ok"]
    (env["root"] / "a.py").write_text("PROMPT = 'v2'\n")
    chk = H.check_freeze(env["root"], env["freeze"])
    assert not chk["ok"] and chk["changed"] == ["a.py"]


def test_crlf_does_not_change_hash(env):
    h = H.file_sha256(env["root"] / "b.py")
    (env["root"] / "b.py").write_text("x = 1\n")
    assert H.file_sha256(env["root"] / "b.py") == h


def test_freeze_refused_after_holdout_added(env):
    (env["ho"] / "H01.md").write_text("# H01\n")
    with pytest.raises(H.HoldoutError, match="동결은 상담 추가 전"):
        H.record_freeze(env["root"], env["freeze"], env["ho"], env["files"])


def test_preflight_order_and_run_once(env):
    args = (env["root"], env["freeze"], env["ho"], env["run"])
    with pytest.raises(H.HoldoutError, match="동결 기록 없음"):
        H.preflight(*args)
    H.record_freeze(env["root"], env["freeze"], env["ho"], env["files"])
    with pytest.raises(H.HoldoutError, match="미공개 상담 없음"):
        H.preflight(*args)
    (env["ho"] / "H01.md").write_text("# H01\n")
    assert H.preflight(*args)["ids"] == ["H01"]
    H.write_run_record({"ok": 1}, env["run"])
    with pytest.raises(H.HoldoutError, match="이미 한 번 실행"):
        H.preflight(*args)


def test_preflight_rejects_changed_code(env):
    H.record_freeze(env["root"], env["freeze"], env["ho"], env["files"])
    (env["ho"] / "H01.md").write_text("# H01\n")
    (env["root"] / "b.py").write_text("x = 2\n")
    with pytest.raises(H.HoldoutError, match="바뀜"):
        H.preflight(env["root"], env["freeze"], env["ho"], env["run"])


def test_real_frozen_files_exist_and_holdout_only_after_freeze():
    """미공개 상담은 동결(7차 재동결) 뒤에만 레포에 들어온다 — 들어와 있으면 동결 기록과 현재 코드가 일치해야 한다."""
    assert len(H.current_hashes()) == len(H.FROZEN_FILES)
    if H.holdout_ids():
        assert H.check_freeze()["ok"]
        assert H.holdout_ids() == ["H01", "H02", "H03", "H04", "H05", "H06"]


def test_refreeze_keeps_prompt_and_schema_hashes():
    """7차 재동결: 1차 동결(c6a9afb) 이후 평가기만 바뀌고 llm.py·schema.py 해시는 1차와 같으며 현재 파일과도 같다."""
    import json
    rec = json.loads(H.FREEZE_PATH.read_text(encoding="utf-8"))
    first = rec["history"][-1]
    assert first["commit"] == "c6a9afb"
    assert first["combined_sha256"] == "8c12e91ab5a831c15f7a8e21a37fbd9dc4e2ce36f2a4d04e7f96e70346e6ccdc"
    now = H.current_hashes()
    for f in ("kcascade/extraction/llm.py", "kcascade/extraction/schema.py"):
        assert rec["files"][f] == first["files"][f] == now[f], f
    assert "kcascade/extraction/llm.py" not in rec["changed_since_previous"]
    assert "kcascade/extraction/schema.py" not in rec["changed_since_previous"]
    assert "평가기만 변경" in rec["note"]
    assert H.check_freeze()["ok"]


def test_record_keeps_history(env):
    H.record_freeze(env["root"], env["freeze"], env["ho"], env["files"], by="T")
    (env["root"] / "b.py").write_text("x = 3\n")
    rec = H.record_freeze(env["root"], env["freeze"], env["ho"], env["files"], by="T", note="n", previous_commit="abc")
    assert rec["changed_since_previous"] == ["b.py"] and rec["unchanged_since_previous"] == ["a.py"]
    assert rec["history"][0]["commit"] == "abc" and rec["note"] == "n"


def test_holdout_report_dimensions():
    keys = [k for k, _ in H.HOLDOUT_DIMENSIONS]
    assert keys == ["field_recall", "value_accuracy", "period_accuracy", "status_accuracy", "false_confirmation_rate",
                    "evidence_valid_rate"]
    assert H.NOT_EVALUATED_NOTE == "세전/세후·scope·속성은 정답 미기재로 미평가"
