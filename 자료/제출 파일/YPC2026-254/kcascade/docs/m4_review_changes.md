# 정답지 수정 전후 비교 (v2 → v3 → v4) (팀원 B 검토 반영, 4차 3-2)

팀원 B가 최종 확인할 수 있도록 바뀐 항목만 모았다. 정답 review.status는 모두 **draft** 그대로 (승인은 사람이 `scripts/approve_answer.py`로).
속성 기본값(null/false)만 추가된 항목은 생략. 시점 원문 → 환산은 상담일 기준 코드 계산.

- V09 정정: 정답지 v2 첫 장의 "C01 돌봄 시작 '이번 달→다음 달'"은 오기 — 그 변경은 C10에만 있다. C01 원문에는 그런 발언이 없다.

| 상담 | 항목 | 수정 전 | 수정 후 | 팀원 B 지적 요지 |
|---|---|---|---|---|
| C01 | 주택담보대출 잔여기간 (`mortgage_remaining_term`) | (없음) | 7년 반 text, confirmed, scope=household | 잔여기간 '7년 반' 누락 — 월 상환액 계산에 필요. C01에 '다음 달' 발언은 없음(V09) |
| C02 | 재가 돌봄 비용 (`care_cost_home`) | 150 만원, needs_confirmation, scope=unknown | 150 만원, needs_confirmation, scope=unknown, bound=approx, cost_basis=unknown | '150 정도'는 추정(approx). 전체 비용인지 본인부담인지 미정 — 별도 속성으로 |
| C02 | 자녀 대학 입학 연도 (`child_university_entry_year`) | 2028 년, confirmed, scope=household | (빈 값) 년, needs_confirmation, scope=household | 입학 계획(2028, 진술)과 실제 입학 시점(재수 가능성)을 나눌 것 |
| C02 | 자녀 대학 입학 계획 연도 (진술) (`child_university_planned_entry_year`) | (없음) | 2028 년, confirmed, scope=household | 입학 계획 연도 2028은 confirmed 진술 |
| C03 | 누나 분담액 (`sibling_contribution`) | 480 만원, needs_confirmation, scope=sibling | 480 만원, needs_confirmation, scope=sibling, bound=upper | '480만 원까지' = 상한(upper) |
| C04 | 재무목표 우선순위 (`goal_priority`) | (빈 값) text, conflicting, scope=household | (빈 값) text, conflicting, scope=household, agreement=not_agreed | 가구 통합 우선순위는 미합의(conflicting, household) |
| C04 | 가구주 개인의 재무목표 우선순위 (`goal_priority_head`) | (없음) | 등록금 text, confirmed, scope=individual | 가구주 개인 우선순위(교육)는 individual, confirmed |
| C04 | 배우자 개인의 재무목표 우선순위 (`goal_priority_spouse`) | (없음) | 노후 text, confirmed, scope=individual | 배우자 개인 우선순위(노후)는 individual, confirmed |
| C05 | 가구주 은퇴 희망 연령 (`retirement_age_head`) | (빈 값) 세, conflicting, scope=household | 60 세, confirmed, scope=household | 60세 은퇴는 confirmed (재고용은 별도 조건부 대안) |
| C05 | 누나 분담액 (`sibling_contribution`) | 40 만원, needs_confirmation, scope=sibling | 40 만원, needs_confirmation, scope=sibling, agreement=not_agreed | 매형 동의 없음(not_agreed). 연 480과 월 40은 충돌하지 않음 |
| C05 | 가구주 정년 후 62세까지 재고용 가능성 (조건부 대안) (`reemployment_until_62`) | (없음) | 62 세, needs_confirmation, scope=household | 62세 재고용은 조건부 대안으로 분리, needs_confirmation |
| C07 | 누나 분담액 (`sibling_contribution`) | 40 만원, confirmed, scope=sibling | 40 만원, confirmed, scope=sibling, effective_start=다음 달, agreement=agreed | 누나 월 40 진술·합의(agreed), 시작 '다음 달' → 2026-11 |
| C07 | 어머니 연금 중 돌봄비 사용액 (`mother_contribution`) | 30 만원, confirmed, scope=mother | 30 만원, confirmed, scope=mother, agreement=agreed | 어머니 연금 52 중 30 사용 진술·합의 |
| C08 | 누나 분담액 (`sibling_contribution`) | 40 만원, confirmed, scope=sibling | 40 만원, confirmed, scope=sibling, potential_change_from=내후년, change_type=감액 또는 중단 미정 | 현재 월 40 유지는 confirmed. 0으로 바꾸지 않음. '내후년'은 변화 가능성(→2028) |
| C08 | 누나 분담 종료 시점 (`sibling_contribution_end`) | 내후년 text, needs_confirmation, scope=sibling | (없음) | '내후년'을 종료 시점으로 쓰지 말 것 → 변화 가능성 속성으로 이동 |
| C09 | 시설 돌봄 비용 (`care_cost_facility`) | 102 만원, confirmed, scope=family_total | 102 만원, confirmed, scope=family_total, cost_basis=after_ltc_benefit | 공단 부담 제외 본인부담이라는 고객 진술(confirmed), 증빙 미확인 |
| C09 | 재가 돌봄 비용 (`care_cost_home`) | 140 만원, needs_confirmation, scope=family_total | 140 만원, needs_confirmation, scope=family_total, bound=lower, cost_basis=unknown | '140만 원 넘게' = 하한(lower), 고객 추정 — 140을 정확한 값으로 쓰지 않음 |
| C10 | 돌봄 방식(재가/시설) (`care_mode`) | (빈 값) text, conflicting, scope=household | (빈 값) text, needs_confirmation, scope=household | 최종 돌봄 방식은 미정(needs_confirmation) |
| C10 | 돌봄 시작 시점 (`care_start`) | 다음 달 text, confirmed, scope=mother | 다음 달 text, confirmed, scope=mother, effective_start=다음 달 | 시작 '다음 달' → 2026-11, confirmed |
| C10 | 어머니의 돌봄 방식 선호 (`care_mode_preference_mother`) | (없음) | 집에서 지내고 싶다 text, confirmed, scope=individual | 어머니 재가 희망 — individual, confirmed |
| C10 | 가구주의 돌봄 방식 선호 (`care_mode_preference_head`) | (없음) | 요양원이 나을 것 같은데 text, confirmed, scope=individual | 가구주 시설 경제성 — individual, confirmed |
| C10 | 배우자의 돌봄 방식 선호 (`care_mode_preference_spouse`) | (없음) | 안전 text, confirmed, scope=individual | 배우자 안전 우려 — individual, confirmed |

바뀐 항목 22개 (추가 8, 삭제 1, 수정 13).
- C02 교육 적금 1,500, C04 60세 은퇴 희망·6개월 비상금: 팀원 B 확인 — 변경 없음 (항목 승인 의견. 정답 파일 승인은 아님)

## v3 → v4 (5차 1, 팀원 B 최종 검토 — C03·C04·C10 수정, C01·C09 표시 보강. 나머지는 팀원 B 승인 의견)

conflicting 정의: 같은 사람·같은 상담 안에서 진술이 앞뒤로 모순될 때만. 서로 다른 사람의 선호 차이는 needs_confirmation + agreement=not_agreed + stakeholder_disagreement=true.

| 상담 | 항목 | v3 | v4 | 팀원 B 지적 요지 |
|---|---|---|---|---|
| C01 | 주택담보대출 잔여기간 (`mortgage_remaining_term`) | 7년 반 text, confirmed | 7년 반 text, confirmed | '7년 반'을 코드가 90개월로 환산 — 고객 데이터와 일치 테스트 |
| C03 | 누나 분담액 (`sibling_contribution`) | 480 만원, needs_confirmation, bound=upper | 480 만원, needs_confirmation, bound=upper | 연 480 상한은 월 분담액이 아님 (annual_upper_limit) — 매핑 테스트 |
| C04 | 재무목표 우선순위 (`goal_priority`) | (빈 값) text, conflicting, agreement=not_agreed | (빈 값) text, needs_confirmation, agreement=not_agreed, stakeholder_disagreement=True | 서로 다른 사람의 선호 차이는 conflicting이 아님 → needs_confirmation + not_agreed + stakeholder_disagreement |
| C09 | 시설 돌봄 비용 (`care_cost_facility`) | 102 만원, confirmed, cost_basis=after_ltc_benefit, evidence_verified=False | 102 만원, confirmed, cost_basis=after_ltc_benefit, evidence_verified=False | 고객 진술, 견적서 미확인 (evidence_verified=false) |
| C09 | 재가 돌봄 비용 (`care_cost_home`) | 140 만원, needs_confirmation, bound=lower, cost_basis=unknown | 140 만원, needs_confirmation, bound=lower, cost_basis=unknown | '>140'은 경계 미포함(초과) → bound_inclusive=false |
| C10 | 가구주의 돌봄 방식 선호 (`care_mode_preference_head`) | 요양원이 나을 것 같은데 text, confirmed | 요양원이 나을 것 같은데 text, confirmed, certainty=tentative | '요양원이 나을 것 같은데'는 잠정 판단 → certainty=tentative |
| C10 | care_mode_preference_spouse (`care_mode_preference_spouse`) | 안전 text, confirmed | (없음) | '안전'은 돌봄 방식 선호가 아님 → 안전 우려 필드로 |
| C10 | 돌봄 방식(재가/시설) (`care_mode`) | (빈 값) text, needs_confirmation | (빈 값) text, needs_confirmation, agreement=not_agreed, stakeholder_disagreement=True | 같은 기준 적용 — 이해관계자 의견 차이 표시 |
| C10 | 배우자의 돌봄 안전 우려 (돌봄 방식 선호 아님) (`care_safety_concern_spouse`) | (없음) | 안전도 걱정 text, confirmed | 배우자 안전 우려(야간 낙상) confirmed |

v3 → v4 바뀐 항목 9개. 정답 review.status는 모두 draft (승인은 사람이).

## v4 → v5 (6차 결정 — 불일치 89건 사람 최종 분류 후 (다) 항목만 수정)

최종 분류가 (다) 정답 자체 문제인 14건 중 원문만으로 방향이 정해지는 11건을 고쳤다. 번호는 `docs/m4_mismatch_review.md`의 #. 고친 상담(C01·C03·C04·C05·C07·C09)은 승인이 풀렸다(해시 불일치) — 사람이 다시 승인한다.

| 번호 | 상담 | 항목 | v4 | v5 | 근거 원문 |
|---:|---|---|---|---|---|
| #12 | C01 | `mother_pension` period | monthly | unknown | 국민연금이 조금 나오시는데, 정확히 얼마인지는 제가 잘 몰라요. 몇십만 원 정도일 거예요. — C01 원문에 '월' 없음 ('국민연금이 조금 나오시는데 … 몇십만 원 정도') |
| #27 | C03 | `sibling_contribution` agreement | null | not_agreed | 일 년에 480만 원까지는 보탤 수 있대요 / 그건 아직 안 정했어요. 명절이나 연말에 한꺼번에 줄 수도 있고요. 매형이랑도 상의해 봐야 한대요. — '매형이랑도 상의해 봐야 한대요' — C05(매형 동의 전)와 같은 기준 |
| #30 | C03 | `mother_contribution` period | monthly | unknown | 어머니는 용돈이랑 병원비도 써야 하니까 다는 못 쓰신대요. 얼마를 쓰실지는 아직이에요. — '얼마를 쓰실지는 아직이에요' — 금액·주기 모두 없음 |
| #38 | C04 | `retirement_age_head` scope | household | individual | 은퇴는 60세에 하고 싶어요 — 개인 희망 은퇴 연령 — 의견·선호는 individual |
| #41 | C04 | `retirement_age_spouse` scope | household | individual | 저도 60까지는 다니려고요 — 개인 희망 — 의견·선호는 individual |
| #43 | C04 | `min_liquidity_preference` scope | household | individual | 생활비 6개월치는 항상 통장에 있었으면 좋겠어요 — 배우자 개인 희망 — 의견·선호는 individual |
| #46 | C05 | `retirement_age_head` scope | household | individual | 지난번에 60세에 은퇴한다고 했는데 — 개인 희망 은퇴 연령 — 의견·선호는 individual |
| #51 | C05 | `reemployment_until_62` bound | null | upper | 회사에서 62세까지 재고용이 될 수도 있다고 하네요. / 아직 확정은 아니고 내년에 공지가 나온대요. — '62세까지' — C03 '480만 원까지'(upper)와 같은 기준 |
| #70 | C07 | `mother_pension` period | monthly | unknown | 어머니도 연금 52만 원 중에 30만 원은 요양비로 쓰시겠다고 하셨어요. — C07 원문에 '월' 없음 ('연금 52만 원 중에') |
| #75 | C07 | `mother_contribution` period | monthly | unknown | 어머니도 연금 52만 원 중에 30만 원은 요양비로 쓰시겠다고 하셨어요. — C07 원문에 '월' 없음 ('30만 원은 요양비로') |
| #81 | C09 | `care_cost_client_share` cost_basis | null | after_ltc_benefit | 누나네랑 어머니 연금에서 나오는 걸 빼면 저희 몫은 그것보다 적겠죠 — 102가 공단 부담 뺀 금액 → 고객 몫도 공단 부담 후 |

**사람 결정 필요** (원문만으로 방향이 정해지지 않아 고치지 않음):

| 번호 | 상담 | 항목 | v4 | 후보 | 근거 원문 | 이유 |
|---:|---|---|---|---|---|---|
| #13 | C01 | `mother_pension` tax_basis | na | na → unknown | 국민연금이 조금 나오시는데, 정확히 얼마인지는 제가 잘 몰라요. 몇십만 원 정도일 거예요. | 연금은 과세 대상이라 na(해당 없음)는 어색하지만, 원문에 세전·세후 언급이 없어 unknown인지 정할 수 없음 |
| #28 | C03 | `mother_pension` tax_basis | na | na → after_tax 또는 unknown | 어머니 연금은 통장 보니까 월 52만 원 들어오더라고요. | '통장 보니까 … 들어오더라고요' — 입금액(세후)으로 볼지 세전·세후 미상으로 볼지 원문만으로 정해지지 않음 |
| #71 | C07 | `mother_pension` tax_basis | na | na → unknown | 어머니도 연금 52만 원 중에 30만 원은 요양비로 쓰시겠다고 하셨어요. | C01과 같음 — 원문에 세전·세후 언급 없음 |

**사람 결정 (2026-11-01, 팀원 A 승인):** #13 C01 `mother_pension` tax_basis na → unknown (원문에 세전·세후 언급 없음) / #28 C03 na → after_tax ('통장 보니까 … 들어오더라고요' = 입금액, 월급 '통장에 들어오는 게'를 세후로 본 기준과 일치) / #71 C07 na → unknown (원문에 세전·세후 언급 없음).

v4 → v5 고친 항목 11개, 사람 결정 필요 3개. → 사람 결정 3개 반영으로 v5 총 14개 수정. 정답 v4 사본은 `data/consultations/answers_v4/`(원래 지표 ① 재현용).

**사람 결정 결과** (main 0ad7bc3): #13 C01 `mother_pension` tax_basis na → unknown, #28 C03 na → after_tax('통장에 들어오는' 입금액), #71 C07 na → unknown.
이후 정답 v5를 사람이 다시 승인했다 (main 3716cd3 — C01·C03·C04·C05·C07·C09, 검토자 팀원 B). v4 → v5 바뀐 항목은 모두 14개.
