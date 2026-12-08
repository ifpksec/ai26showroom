"""독립 평가용 미공개 상담(holdout) — 추출 프롬프트·코드 동결 해시와 1회 실행 관리 (5차 7).

절차 (docs/holdout_template.md 4절):
  1) 추출 프롬프트·코드를 동결하고 해시를 기록   python scripts/freeze_extraction.py --record
  2) 그 다음 미공개 상담을 data/consultations_holdout/ 에 추가 (사람이 작성, AI 작성 금지)
  3) 한 번만 실행                                   python scripts/run_holdout.py
  4) 결과를 C01~C10과 분리해서 보고                  outputs/holdout/
미공개 상담은 AI가 쓰지 않고, 최종 평가 전까지 레포에 넣지 않는다.
"""
from __future__ import annotations

import hashlib
import json
from datetime import datetime, timezone
from pathlib import Path

from ..model import ROOT

HOLDOUT_DIR = ROOT / "data" / "consultations_holdout"
FREEZE_PATH = ROOT / "data" / "extraction_freeze.json"
RUN_RECORD = ROOT / "outputs" / "holdout" / "run_record.json"
# 추출 결과에 영향을 주는 파일 = 프롬프트(llm.py)·스키마·검증·평가·매핑·실행 스크립트
FROZEN_FILES = [
    "kcascade/extraction/llm.py",
    "kcascade/extraction/schema.py",
    "kcascade/extraction/validate.py",
    "kcascade/extraction/evaluate.py",
    "kcascade/extraction/mapping.py",
    "kcascade/extraction/corpus.py",
    "kcascade/extraction/holdout.py",
    "scripts/run_m4.py",
    "scripts/run_holdout.py",
]


# 미공개 정답은 간단 양식(항목·값·월/연·확정 여부·근거)이라 채점 차원을 줄인다 (7차)
HOLDOUT_DIMENSIONS = [("field_recall", "field 회수율"), ("value_accuracy", "값 정확도"), ("period_accuracy", "월/연 정확도"),
                      ("status_accuracy", "status 정확도"), ("false_confirmation_rate", "잘못된 확정률"),
                      ("evidence_valid_rate", "원문 근거 통과율")]
NOT_EVALUATED_NOTE = "세전/세후·scope·속성은 정답 미기재로 미평가"


class HoldoutError(RuntimeError):
    pass


def file_sha256(path: Path) -> str:
    data = path.read_bytes().replace(b"\r\n", b"\n")  # 줄바꿈 차이로 해시가 바뀌지 않게
    return hashlib.sha256(data).hexdigest()


def current_hashes(root: Path = ROOT, files: list[str] = FROZEN_FILES) -> dict[str, str]:
    missing = [f for f in files if not (root / f).exists()]
    if missing:
        raise HoldoutError(f"동결 대상 파일 없음: {missing}")
    return {f: file_sha256(root / f) for f in files}


def combined(hashes: dict[str, str]) -> str:
    return hashlib.sha256("\n".join(f"{k} {v}" for k, v in sorted(hashes.items())).encode()).hexdigest()


def holdout_ids(directory: Path = HOLDOUT_DIR) -> list[str]:
    return sorted(p.stem for p in directory.glob("H*.md")) if directory.exists() else []


def record_freeze(root: Path = ROOT, freeze_path: Path = FREEZE_PATH, holdout_dir: Path = HOLDOUT_DIR,
                  files: list[str] = FROZEN_FILES, by: str = "", note: str = "", previous_commit: str = "") -> dict:
    """동결 기록. 미공개 상담이 이미 들어와 있으면 거부 — 동결이 먼저다.
    이전 동결 기록이 있으면 history에 남기고, 파일별 해시 변화(changed_since_previous)를 적는다."""
    if holdout_ids(holdout_dir):
        raise HoldoutError(f"미공개 상담이 이미 있음 ({holdout_ids(holdout_dir)}) — 동결은 상담 추가 전에 해야 한다")
    from .llm import MODEL, PROMPT_VERSION
    h = current_hashes(root, files)
    prev = json.loads(freeze_path.read_text(encoding="utf-8")) if freeze_path.exists() else None
    rec = {"frozen_at": datetime.now(timezone.utc).isoformat(timespec="seconds"), "frozen_by": by,
           "prompt_version": PROMPT_VERSION, "model": MODEL, "files": h, "combined_sha256": combined(h)}
    if note:
        rec["note"] = note
    if prev:
        old = {k: v for k, v in prev.items() if k != "history"}
        if previous_commit:
            old["commit"] = previous_commit
        rec["changed_since_previous"] = sorted(f for f in h if prev["files"].get(f) != h[f])
        rec["unchanged_since_previous"] = sorted(f for f in h if prev["files"].get(f) == h[f])
        rec["history"] = [old] + prev.get("history", [])
    freeze_path.parent.mkdir(parents=True, exist_ok=True)
    freeze_path.write_text(json.dumps(rec, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return rec


def check_freeze(root: Path = ROOT, freeze_path: Path = FREEZE_PATH) -> dict:
    """{ok, combined_sha256, changed, missing_record} — changed: 동결 뒤 바뀐 파일."""
    if not freeze_path.exists():
        return {"ok": False, "missing_record": True, "changed": [], "combined_sha256": None}
    rec = json.loads(freeze_path.read_text(encoding="utf-8"))
    now = current_hashes(root, list(rec["files"]))
    changed = [f for f, h in rec["files"].items() if now[f] != h]
    return {"ok": not changed and combined(now) == rec["combined_sha256"], "missing_record": False,
            "changed": changed, "combined_sha256": rec["combined_sha256"], "prompt_version": rec.get("prompt_version")}


def preflight(root: Path = ROOT, freeze_path: Path = FREEZE_PATH, holdout_dir: Path = HOLDOUT_DIR,
              run_record: Path = RUN_RECORD) -> dict:
    """1회 실행 전 점검. 문제가 있으면 HoldoutError."""
    if run_record.exists():
        raise HoldoutError(f"이미 한 번 실행함 ({run_record}) — 미공개 평가는 1회만. 재실행하면 독립 평가가 아니다")
    chk = check_freeze(root, freeze_path)
    if chk["missing_record"]:
        raise HoldoutError("동결 기록 없음 — 먼저 python scripts/freeze_extraction.py --record")
    if not chk["ok"]:
        raise HoldoutError(f"동결 뒤 추출 코드·프롬프트가 바뀜: {chk['changed']}")
    ids = holdout_ids(holdout_dir)
    if not ids:
        raise HoldoutError(f"미공개 상담 없음 ({holdout_dir}/H*.md)")
    return {**chk, "ids": ids}


def write_run_record(rec: dict, run_record: Path = RUN_RECORD) -> None:
    run_record.parent.mkdir(parents=True, exist_ok=True)
    run_record.write_text(json.dumps(rec, ensure_ascii=False, indent=2, default=str) + "\n", encoding="utf-8")
