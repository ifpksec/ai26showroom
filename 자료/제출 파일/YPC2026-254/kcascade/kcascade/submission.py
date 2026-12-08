"""제출용 zip 만들기와 자동 검사 (docs/tasks_2026-10-30.md T6, 실제 제출은 11/5).

포함: git이 추적하는 파일만 (.git·__pycache__·.env 등 무시 파일은 자연히 빠짐) − 비밀·금칙어 목록 파일.
검사: API 키 패턴, 이메일 주소, PDF, MDIS 원자료로 보이는 대용량 표 파일, 금칙어(scripts/blocklist.txt — 팀이 로컬에서 채움).
"""
from __future__ import annotations

import fnmatch
import re
import subprocess
import zipfile
from pathlib import Path

from .model import ROOT

BLOCKLIST = ROOT / "scripts" / "blocklist.txt"
EXCLUDE = (".git/*", "*/__pycache__/*", "*.pyc", ".env", ".env.*", "*.pem", "*.key", "*secret*", "*credential*",
           "scripts/blocklist.txt", "dist/*", "outputs/ui_edit_history.jsonl")
KEY_PATTERNS = {
    "Anthropic API 키": re.compile(r"sk-ant-[A-Za-z0-9_\-]{20,}"),
    "API 키 대입": re.compile(r"ANTHROPIC_API_KEY\s*[=:]\s*[\"']?[A-Za-z0-9]{8,}"),
    "AWS 키": re.compile(r"AKIA[0-9A-Z]{16}"),
    "GitHub 토큰": re.compile(r"gh[pousr]_[A-Za-z0-9]{30,}"),
    "개인키": re.compile(r"-----BEGIN [A-Z ]*PRIVATE KEY-----"),
}
EMAIL = re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)*\.[A-Za-z]{2,}")
TABLE_EXT = (".csv", ".xlsx", ".xls", ".sav", ".dta", ".sas7bdat", ".parquet")
LARGE_TABLE_BYTES = 1_000_000
TEXT_EXT = (".py", ".md", ".txt", ".json", ".csv", ".toml", ".cfg", ".ini", ".yml", ".yaml", ".jsonl", ".html", ".sh",
            ".gitignore")


SKIP_DIRS = {".git", "__pycache__", ".pytest_cache", "venv", ".venv", "dist"}


def tracked_files(root: Path = ROOT) -> list[str]:
    """git 저장소면 추적 파일, 아니면(제출 zip을 푼 폴더 등) 폴더를 훑되 캐시·가상환경·dist 제외."""
    if (root / ".git").exists():
        out = subprocess.run(["git", "ls-files"], cwd=root, capture_output=True, text=True, check=True).stdout
        paths = out.splitlines()
    else:
        paths = [p.relative_to(root).as_posix() for p in root.rglob("*")
                 if p.is_file() and not SKIP_DIRS & set(p.relative_to(root).parts)]
    return [p for p in paths if p and not any(fnmatch.fnmatch(p, pat) for pat in EXCLUDE) and (root / p).is_file()]


def build_zip(dest: Path, files: list[str] | None = None, root: Path = ROOT, prefix: str = "kcascade") -> Path:
    files = tracked_files(root) if files is None else files
    dest.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for p in sorted(files):
            z.write(root / p, f"{prefix}/{p}")
    return dest


def load_blocklist(path: Path = BLOCKLIST) -> list[str]:
    if not path.exists():
        return []
    return [w.strip() for w in path.read_text(encoding="utf-8").splitlines() if w.strip() and not w.lstrip().startswith("#")]


def check_zip(path: Path, blocklist: list[str] | None = None) -> dict:
    """zip 안 파일을 검사. 반환 {"ok", "n_files", "bytes", "violations": [{rule, file, detail}]}."""
    blocklist = load_blocklist() if blocklist is None else blocklist
    v = []
    with zipfile.ZipFile(path) as z:
        infos = [i for i in z.infolist() if not i.is_dir()]
        for i in infos:
            name, low = i.filename, i.filename.lower()
            data = z.read(i)
            if low.endswith(".pdf") or data[:5] == b"%PDF-":
                v.append({"rule": "PDF 파일", "file": name, "detail": "교재·원문 PDF 제출 금지"})
            if low.endswith(TABLE_EXT) and (i.file_size > LARGE_TABLE_BYTES or "mdis" in low):
                v.append({"rule": "MDIS 원자료 의심 표 파일", "file": name,
                          "detail": f"{i.file_size:,} bytes" + (" · 이름에 mdis" if "mdis" in low else "")})
            if any(fnmatch.fnmatch(name.split("/", 1)[-1], pat) for pat in EXCLUDE):
                v.append({"rule": "제외 대상 파일 포함", "file": name, "detail": "비밀·캐시·금칙어 목록 파일"})
            for w in blocklist:
                if w.lower() in low:
                    v.append({"rule": "금칙어(파일 이름)", "file": name, "detail": "blocklist 단어 포함"})
            if not low.endswith(TEXT_EXT):
                continue
            text = data.decode("utf-8", errors="ignore")
            for rule, pat in KEY_PATTERNS.items():
                for m in pat.finditer(text):
                    v.append({"rule": rule, "file": name, "detail": m.group(0)[:12] + "…"})
            for m in EMAIL.finditer(text):
                v.append({"rule": "이메일 주소", "file": name, "detail": m.group(0)})
            tl = text.lower()
            for w in blocklist:
                if w.lower() in tl:
                    v.append({"rule": "금칙어(내용)", "file": name, "detail": "blocklist 단어 포함 (단어는 표시 안 함)"})
        n, size = len(infos), sum(i.compress_size for i in infos)
    return {"ok": not v, "n_files": n, "bytes": path.stat().st_size, "compressed_bytes": size,
            "blocklist_words": len(blocklist), "violations": v}
