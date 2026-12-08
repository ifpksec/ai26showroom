/**
 * 기획서 4장 '정답 값' 검산 테스트.
 * 정답은 기획서 표에 적힌 숫자를 그대로 쓴다. 허용 오차 ±1만 원(이하면 통과).
 */
import { describe, expect, it } from 'vitest'
import {
  careerCompare,
  deficitMonths,
  judgeAiAnswer,
  noranTaxSaving,
  pastYearSimpleTax,
  realSalary,
  thisYearTaxOptions,
} from './calc.ts'
import {
  exampleCareer,
  examplePastYearTax,
  exampleRealSalary,
  exampleThisYearTax,
} from '../data/example.ts'

/** 허용 오차(만 원) — 기획서 4장 */
const TOLERANCE = 1

function expectWithin(actual: number, expected: number) {
  expect(Math.abs(actual - expected), `앱 ${actual} vs 정답 ${expected}`).toBeLessThanOrEqual(TOLERANCE)
}

const rs = realSalary(exampleRealSalary)
const past = pastYearSimpleTax(examplePastYearTax)
const thisYear = thisYearTaxOptions(exampleThisYearTax)
const career = careerCompare(exampleCareer)

describe('기획서 4장 정답 값 (±1만 원)', () => {
  it('평균 333.3', () => expectWithin(rs.stats.mean, 333.3))
  it('중앙값 290', () => expectWithin(rs.stats.median, 290))
  it('하위 20% 208', () => expectWithin(rs.stats.p20, 208))
  it('하위 20% 기준 믿고 쓸 수 있는 돈 약 102', () => expectWithin(rs.p20.reliable, 102))
  it('2025년 귀속 결정세액(소득세) 약 98.4', () => expectWithin(past.determinedTax, 98.4))
  it('2026년 귀속 기준경비율(지방세 포함) 약 453', () => expectWithin(thisYear.standard.withLocal, 453))
  it('2026년 귀속 간편장부(지방세 포함) 약 393', () => expectWithin(thisYear.bookkeeping.withLocal, 393))
  it('표 9 실질 합계 A 3,590', () => expectWithin(career.summary.A.realTotal, 3590))
  it('표 9 실질 합계 B 4,759', () => expectWithin(career.summary.B.realTotal, 4759))
  it('표 9 실질 합계 C 유지 2,302', () => expectWithin(career.summary.C_keep.realTotal, 2302))
  it('전업 손익분기 약 5,890', () => expectWithin(career.breakEven.revenue, 5890))
})

describe('화면용으로 추가한 함수', () => {
  it('적자 나는 달 수 = 5 (기획서 5장 와이어프레임 "12달 중 5달")', () => {
    expect(deficitMonths(exampleRealSalary).filter(Boolean).length).toBe(5)
  })
  it('노란우산 절세액 = 99 (AI비교!D18)', () => {
    expectWithin(noranTaxSaving(career.freelance.keep.taxBase), 99)
  })
  it('AI 판정: 한도 600에 AI 500 → 차이 −100, 중대 (AI비교!A21 예시)', () => {
    expect(judgeAiAnswer(600, 500)).toEqual({ diff: -100, verdict: '중대' })
  })
  it('AI 판정: 예/아니오가 다르면 중대, 같으면 일치', () => {
    expect(judgeAiAnswer('아니오', '예').verdict).toBe('중대')
    expect(judgeAiAnswer('상실', '상실').verdict).toBe('일치')
  })
  it('AI 판정: 3% 미만 일치, 3~10% 경미 (50만 원 미만일 때)', () => {
    expect(judgeAiAnswer(1000, 1020).verdict).toBe('일치')
    expect(judgeAiAnswer(1000, 1030).verdict).toBe('경미')
    expect(judgeAiAnswer(100, 109).verdict).toBe('경미')
  })
  it('AI 판정: 10% 이상이면 금액이 작아도 중대 (건보료 월 11.5 vs 20)', () => {
    expect(judgeAiAnswer(11.47, 20).verdict).toBe('중대')
    expect(judgeAiAnswer(100, 110).verdict).toBe('중대')
  })
  it('AI 판정: 50만 원 이상이면 비율이 작아도 중대 (5,885 vs 5,935)', () => {
    expect(judgeAiAnswer(5885, 5935).verdict).toBe('중대')
    expect(judgeAiAnswer(5885, 5934).verdict).toBe('일치')
  })
})
