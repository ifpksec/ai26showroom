# cache/ — 저장된 AI 결과 (시연 모드 재생용)

- `cache/extractions/<상담ID>.json`: `scripts/run_m4.py --live` 가 **실제 Claude API 호출**로 받은 추출 결과만 저장한다.
- 각 파일 `meta`에 `live_api_call: true`, 요청 모델·실제 응답 모델, 상담 원문 해시(`text_sha256`), 생성 시각이 있다.
  `live_api_call` 이 없거나 원문 해시가 지금 상담 원문과 다르면 재생하지 않는다.
- 사람이나 AI가 손으로 쓴 결과를 여기에 넣지 않는다 (저장된 출력을 실시간 AI 추론처럼 보이게 하지 않기 위함, 설계서 Ⅹ).
- 재생 시 화면·리포트에 "저장된 결과 재생"으로 표시된다. API 키는 저장하지 않는다.
- `cache/explanations/<시나리오ID>.json`: `scripts/run_m5.py --llm` 의 실제 LLM 설명. 엔진 facts 해시가 바뀌면 재생하지 않고, 재생할 때도 금액 일치 검사를 다시 통과해야 쓴다.
