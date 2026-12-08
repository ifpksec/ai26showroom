# 독립 평가용 미공개 상담 — 작성 양식과 평가 절차 (5차 7)

> 이 문서는 **양식과 절차만** 담는다. 미공개 상담 3~5건은 팀이 직접 쓴다. AI(Claude Code 포함)가 쓰거나 다듬지 않는다.
> 최종 평가 전까지 미공개 상담과 정답을 레포에 넣지 않는다. 개발용 C01~C10은 AI가 초안을 쓴 것이라
> 추출 정확도를 일반화할 근거가 못 된다 — 그래서 따로 둔다.

## 1. 상담 기록 형식 (`data/consultations_holdout/H01.md` …)

파일 이름은 `H01.md` ~ `H05.md`. 맨 위 두 줄은 형식을 그대로 지킨다 (상담 일시는 '내년'·'내후년' 같은 시점 표현을 코드가 환산하는 기준).

```markdown
# H01 — ※ 가상 상담 기록 (실존 인물·기관 아님, AFPK 영 플래너 챌린지 B안 가상고객)
- 일시: 2026-MM-DD / 참석: 플래너, 가구주, 배우자 / 상담 차수: N차

가구주: …
플래너: …
배우자: …
```

- 화자는 `플래너` / `가구주` / `배우자` / `누나` / `어머니` 중에서. 한 줄에 한 발화.
- 금액은 말하는 그대로 쓴다 ("일 년에 480만 원까지", "140만 원 넘게", "한 달에 백만 원쯤"). 플래너가 숫자를 정리해 주지 않는다.
- 실명·학교명·회사명·실제 기관명 금지 (블라인드 심사). 교재·MDIS 원문 인용 금지.
- 한 상담에 10~25줄. C01~C10 문장을 고쳐 쓰지 말고 새로 쓴다 (개발셋 유출 방지).

## 2. 정답 JSON 형식 (`data/consultations_holdout/answers/H01.json`)

정답은 상담을 쓴 사람이 아닌 **다른 팀원**이 먼저 쓰고, 상담 작성자와 대조한 뒤 `scripts/approve_answer.py`로 승인한다
(승인 해시가 내용과 맞아야 평가에 쓰인다 — `kcascade/extraction/corpus.py`).

```json
{
  "consultation_id": "H01",
  "review": {"status": "draft", "drafted_by": "팀원 이니셜", "reviewed_by": null, "reviewed_at": null, "approved_sha256": null},
  "covers": ["월 금액과 연 금액 혼동"],
  "items": [ { … 항목 … } ],
  "missing_info": ["상담에서 나오지 않았지만 계산에 필요한 정보"]
}
```

항목(`items[]`) 필드 — 스키마는 `kcascade/extraction/schema.py` (개발셋과 같은 스키마)

| 필드 | 값 | 설명 |
|---|---|---|
| `field` | `FIELDS`의 키 (예 `sibling_contribution`) | 무엇에 대한 값인가. 맞는 키가 없으면 `other` |
| `value` | 문자열, 원문 숫자 그대로 | 연 480이면 `"480"` + `period: annual`. **월 환산하지 않는다** (환산은 코드) |
| `unit` | 만원 · 원 · 억원 · % · 세 · 개월 · 년 · 등급 · text · none | |
| `period` | monthly · annual · one_time · na · unknown | 월/연 |
| `tax_basis` | after_tax · pre_tax · na · unknown | 세전/세후 |
| `scope` | household · individual · family_total · client_share · sibling · mother · na · unknown | 가족 전체 비용인지 고객 몫인지, 누구 몫인지. **고객 가구의 소득·자산·부채는 household** (개발셋 정답과 같음, 6차 — 스키마에 개인 소득용 값이 없음). 개인 의견·선호는 individual |
| `evidence` | 원문 문장 배열 | 상담 기록에 **글자 그대로** 있어야 한다 (근거 검증 대상) |
| `status` | confirmed · needs_confirmation · conflicting · assumed | confirmed = 상담에서 명확히 진술됨. conflicting = **같은 사람이 같은 상담 안에서** 앞뒤로 모순될 때만 |
| `follow_up_question` | 문자열 | 미확정이면 다음 상담에서 물을 질문 (confirmed면 빈 문자열 가능) |
| `bound` | exact · upper · lower · approx · null | "까지" = upper, "넘게" = lower, "쯤" = approx |
| `bound_inclusive` | true · false · null | "140 넘게" = false (140 미포함) |
| `effective_start` / `effective_end` | 원문 시점 표현 그대로 ("내년 3월") 또는 null | 확정된 시작·종료만 |
| `potential_change_from` / `change_type` / `change_evidence` | 시점 표현 / 감액·중단·감액 또는 중단 미정·증액·미정 / 원문 배열 | 확정 아닌 **변화 가능성** ("내후년부터 어려울 수도") |
| `agreement` | agreed · not_agreed · unknown · null | 당사자 합의 (예: 매형 동의) |
| `cost_basis` | before_ltc_benefit · after_ltc_benefit · unknown · null | 공단 부담 전/후 금액 |
| `certainty` | firm · tentative · null | 화자 확신 정도 |
| `stakeholder_disagreement` | true · null | 서로 다른 사람의 선호 차이 (conflicting 아님) |
| `evidence_verified` · `input_approved` · `note` | 사람 전용 | 정답에서는 `false`/`false`/자유 메모. AI 출력은 평가하지 않음 |

## 3. 실패사례 체크리스트 (설계서 Ⅶ-2 + 개발 중 실제로 틀린 유형)

3~5건 전체에서 아래 항목이 **각각 한 번 이상** 나오게 쓴다. 상담 파일과 정답 `covers`에 표시한다.

- [ ] 금액 미확정 ("백만 원 안팎일 것 같다")
- [ ] 가족 전체 비용과 본인 부담액 혼동 (전체 비용을 말한 뒤 누가 얼마 내는지 따로 말함)
- [ ] 월 금액과 연 금액 혼동 ("일 년에 ○○", "명절에 한꺼번에")
- [ ] 가족 분담액 미확정 (본인은 약속, 배우자·형제 동의 없음)
- [ ] 어머니 연금 사용액 미확정
- [ ] 재무목표 우선순위 상충 (부부가 서로 다른 우선순위 — conflicting이 아니라 stakeholder_disagreement)
- [ ] 상담 내용의 변경·모순 (같은 사람이 상담 안에서 말을 바꿈 → conflicting)
- [ ] 경계 표현: "까지"(상한) / "넘게"(하한, 미포함) / "쯤"(근사)
- [ ] 시점 표현: "내년", "내후년", "몇 년 뒤" — 확정 시점과 변화 가능성 구분
- [ ] 세전/세후가 다른 금액이 한 상담에 같이 나옴
- [ ] 공단 부담 전/후가 불분명한 비용

## 4. 평가 절차 (순서를 바꾸지 않는다)

1. **동결** — 추출 프롬프트·코드를 고정하고 해시를 기록한다. 미공개 상담이 폴더에 하나라도 있으면 기록이 거부된다.
   ```bash
   python scripts/freeze_extraction.py --record --by 이니셜
   ```
   `data/extraction_freeze.json`(파일별 sha256, 합산 해시, 프롬프트 버전, 모델)을 커밋한다. 대상 파일 목록은
   `kcascade/extraction/holdout.py`의 `FROZEN_FILES`.
2. **추가** — 동결 커밋 **다음에** 미공개 상담과 정답을 `data/consultations_holdout/`에 넣고 정답을 사람이 승인한다.
   추가 직전에 `python scripts/freeze_extraction.py --check`가 "일치"인지 확인한다.
3. **1회 실행** — `python scripts/run_holdout.py`. 동결 기록 없음 · 해시 불일치 · 상담 없음 · 이미 실행함
   (`outputs/holdout/run_record.json` 존재) 중 하나라도 해당하면 실행하지 않는다. 결과를 보고 프롬프트를 고치면
   그 뒤 결과는 독립 평가가 아니다 — 고친 경우 개발셋 결과로만 보고한다.
4. **분리 보고** — `outputs/holdout/holdout_report.md`를 C01~C10 리포트(`outputs/m4_extraction_report.md`)와 합치지 않고
   따로 싣는다. 보고서에는 동결 해시, 건수, 정답 승인자(이니셜), 실행 일시를 같이 적는다.
