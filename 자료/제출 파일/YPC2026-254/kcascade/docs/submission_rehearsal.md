# 제출 zip 리허설 기록 (2026-10-30, 실제 제출 11/5)

## 방법
1. `python scripts/build_submission.py` → `dist/kcascade_submission.zip` (git 추적 파일만, `.git`·`__pycache__`·`.env`·`dist/`·`scripts/blocklist.txt` 제외) + 자동 검사.
2. zip을 빈 폴더에 풀고, 새 가상환경(Python 3.13)에서 README "1. 빠른 실행"을 그대로 따라 함. `ANTHROPIC_API_KEY` 없음.
3. 같은 폴더에서 README "5. 배치 스크립트"를 순서대로 실행하고, 다시 만든 `outputs/`를 저장소 것과 비교.

## 결과
| 항목 | 결과 |
|---|---|
| zip | 파일 142개, 약 1.1 MB |
| 자동 검사 (API 키 패턴·이메일·PDF·MDIS 의심 대용량 표·금칙어) | 통과. 금칙어 목록은 빈 템플릿 상태 — 팀이 채운 뒤 다시 실행 필요 |
| `pip install -r requirements.txt` | 성공 (약 1분, 가상환경 약 600 MB) |
| `python -m pytest -q` (풀린 폴더) | 처음 2건 실패 → 수정 후 전부 통과 (아래 1) |
| `streamlit run app/streamlit_app.py` (키 없음) | 서버 정상(health ok). 브라우저(Chromium)로 열어 화면 ①에 "시연 모드 (저장된 결과 재생)" 표시, 오류 0건 확인 |
| 배치 스크립트 12개 (run_m1~m5, run_edu_paths, run_sensitivity, run_s8, build_review_md, build_report, build_appendix, build_submission) | 전부 종료 코드 0. 그림·표 자동 대조 34건 불일치 0건 |
| 재현성 | 풀린 폴더에서 다시 만든 `outputs/` 전체(그림 PNG 포함)가 저장소 것과 바이트 단위로 같음 |

## 막힌 곳과 조치
1. **git이 없는 폴더에서 테스트 2건 실패** — 제출 검사 테스트가 `git ls-files`에 의존. → git 저장소가 아니면 폴더를 훑는 방식으로 바꿈(같은 제외 규칙). 수정 후 통과.
2. **시연용 AI 결과 캐시가 비어 있음** — 키 없이 실행하면 화면 ①의 AI 추출 결과가 "추출 결과 없음"으로 나온다(정직한 표시, 오류는 아님). 설명은 템플릿으로 나온다.
   → 11/5 동결 전에 키가 있는 셸에서 `python scripts/run_m4.py --live`, `python scripts/run_m5.py --llm`을 실행해 `cache/`를 채우고 커밋해야 시연에서 "저장된 결과 재생"이 실제 AI 결과를 보여준다.
3. **보고서 그림 다시 그리기에는 한글 폰트 필요** — 깨끗한 PC에 한글 폰트가 없으면 `build_report.py`가 경고하고 라벨이 깨질 수 있다. 제출 zip에는 그림이 이미 들어 있으므로 보기만 할 때는 필요 없다.
4. **확인하지 못한 것** — Python 3.10~3.12(이 환경에는 3.13만 있음), Windows·macOS, 대화형 터미널에서 Streamlit 첫 실행 시 나오는 이메일 입력 안내(나오면 Enter로 건너뜀).
5. **금칙어 목록** — `scripts/blocklist.txt`는 빈 템플릿. 팀이 실명·학교명을 로컬에서 채우고 `git update-index --skip-worktree scripts/blocklist.txt`로 커밋을 막은 뒤 `build_submission.py`를 다시 실행한다. 이 파일은 zip에 들어가지 않는다.
