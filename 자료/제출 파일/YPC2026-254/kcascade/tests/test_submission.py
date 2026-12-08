"""제출 zip 검사기 (T6): 일부러 넣은 키·이메일·PDF·대용량 표·금칙어를 잡는지, 실제 저장소 파일은 통과하는지."""
import zipfile

from kcascade.submission import build_zip, check_zip, load_blocklist, tracked_files

# 테스트용 가짜 값 — 이 파일 자체가 제출 검사에 걸리지 않게 실행 중에 조립한다
FAKE_KEY = "sk-ant-" + "api03-" + "A" * 40
FAKE_ASSIGN = "ANTHROPIC_API_KEY" + "=" + "abcd1234efgh5678"
FAKE_EMAIL = "someone" + "@" + "example.com"


def _zip(tmp_path, files: dict[str, bytes]):
    p = tmp_path / "t.zip"
    with zipfile.ZipFile(p, "w") as z:
        for name, data in files.items():
            z.writestr(f"kcascade/{name}", data)
    return p


def test_detects_each_violation(tmp_path):
    p = _zip(tmp_path, {
        "a.py": f'KEY = "{FAKE_KEY}"\n'.encode(),
        "b.md": f"연락처 {FAKE_EMAIL}\n".encode(),
        "c.txt": f"{FAKE_ASSIGN}\n".encode(),
        "docs/textbook.pdf": b"%PDF-1.7 ...",
        "data/raw.bin": b"%PDF-1.4 renamed",
        "data/mdis_household.csv": b"a,b\n1,2\n",
        "data/big.csv": b"x," * 600_000,
        "d.md": "담당: 홍길동 (가상학교)\n".encode(),
        ".env": b"X=1",
    })
    rep = check_zip(p, blocklist=["홍길동", "가상학교"])
    rules = {(v["rule"], v["file"].split("/", 1)[1]) for v in rep["violations"]}
    assert ("Anthropic API 키", "a.py") in rules and ("API 키 대입", "c.txt") in rules
    assert ("이메일 주소", "b.md") in rules
    assert ("PDF 파일", "docs/textbook.pdf") in rules and ("PDF 파일", "data/raw.bin") in rules  # 확장자 바꿔도 내용으로
    assert ("MDIS 원자료 의심 표 파일", "data/mdis_household.csv") in rules
    assert ("MDIS 원자료 의심 표 파일", "data/big.csv") in rules
    assert ("금칙어(내용)", "d.md") in rules and ("제외 대상 파일 포함", ".env") in rules
    assert not rep["ok"]
    assert all(FAKE_KEY not in v["detail"] for v in rep["violations"])  # 보고서에 키 전체를 다시 찍지 않음


def test_key_prefix_mention_is_not_a_key(tmp_path):
    """문서에 'sk-ant-' 접두어만 적힌 경우(검사 규칙 설명)나 README의 'export ANTHROPIC_API_KEY=...'는 키가 아님."""
    rep = check_zip(_zip(tmp_path, {"t.md": "API 키 패턴(`sk-ant-` 등)\nexport ANTHROPIC_API_KEY=...\n".encode()}), [])
    assert rep["ok"], rep


def test_blocklist_template_is_empty_and_excluded():
    assert load_blocklist() == []  # 커밋되는 것은 빈 템플릿
    assert "scripts/blocklist.txt" not in tracked_files()


def test_repository_zip_passes(tmp_path):
    p = build_zip(tmp_path / "s.zip")
    rep = check_zip(p, blocklist=[])
    assert rep["ok"], rep["violations"]
    with zipfile.ZipFile(p) as z:
        names = z.namelist()
    assert "kcascade/app/streamlit_app.py" in names and "kcascade/README.md" in names
    assert not any("__pycache__" in n or n.startswith("kcascade/.git/") for n in names)
