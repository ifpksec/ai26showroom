/**
 * 오답 원인 추정 테스트. 예시 데이터(김하늘 씨)로 "이런 실수를 하면 이 값이 나온다"를 확인한다.
 * 기대값은 calc.ts 정답 값에서 실수 하나만 바꿔 손으로 계산한 값이다(허용 오차 ±1만 원).
 */
import { describe, expect, it } from 'vitest'
import { computeAll } from '../results.ts'
import { exampleState } from '../state.ts'
import { diagnose, mistakeGuesses } from './mistakes.ts'

const s = exampleState()
const r = computeAll(s)
const guess = (item: string, id: string) => mistakeGuesses(item, s, r).find((g) => g.id === id)!

function near(actual: number | string, expected: number) {
  expect(typeof actual).toBe('number')
  expect(Math.abs((actual as number) - expected), `${actual} vs ${expected}`).toBeLessThanOrEqual(1)
}

describe('흔한 실수로 다시 계산한 값', () => {
  it('하위 20% 대신 평균 → 월 207', () => near(guess('p20', 'mean').value, 207))
  it('적립 안 함 → 208 − 73 = 135', () => near(guess('p20', 'noSave').value, 135))
  it('추가 납부에서 지방세 빼먹음 → 98.4 − 69 = 29.4', () => near(guess('extra2025', 'noLocal').value, 29.4))
  it('간편장부 세액에서 지방세 빼먹음 → 393 ÷ 1.1 ≈ 357', () => near(guess('book2026', 'noLocal').value, 357.5))
  it('장기요양 빼먹은 건보료 → 1,693 × 7.19% ÷ 12 ≈ 10.1', () => near(guess('health', 'noLtc').value, 10.1))
  it('노란우산 한도를 절세액으로 봄 → 600', () => near(guess('noranSave', 'fullLimit').value, 600))
})

describe('오답 원인 추정', () => {
  it('AI가 하위 20% 월급을 207이라 하면 "평균으로 계산"', () => {
    const d = diagnose(mistakeGuesses('p20', s, r), r.salary.p20.reliable, 207)
    expect(d.matched.map((g) => g.id)).toEqual(['mean'])
  })

  it('작년 수입 3,000만 원에 AI가 "아니오"라 하면 "기준을 2,400만 원으로 봄"', () => {
    const s2 = exampleState()
    s2.tax.revenue2025 = 3000
    const r2 = computeAll(s2)
    expect(r2.thisYear.simpleRateEligible).toBe(true)
    const d = diagnose(mistakeGuesses('simpleOk', s2, r2), '예', '아니오')
    expect(d.matched.map((g) => g.id)).toContain('limit2400')
  })

  it('예시 데이터에서는 2,400과 3,600 기준 결과가 같아 후보에서 빠진다', () => {
    const d = diagnose(mistakeGuesses('simpleOk', s, r), '아니오', '예')
    expect(d.candidates.map((g) => g.id)).not.toContain('limit2400')
  })

  it('피부양자를 2,000만 원 기준으로 보면 "유지"로 틀린다', () => {
    const d = diagnose(mistakeGuesses('dependent', s, r), '상실', '유지')
    expect(d.matched.map((g) => g.id)).toContain('confuse2000')
  })

  it('앱 값과 같은 AI 답에는 원인 추정이 없다', () => {
    const d = diagnose(mistakeGuesses('p20', s, r), r.salary.p20.reliable, r.salary.p20.reliable)
    expect(d.matched).toEqual([])
  })

  it('정리한 패턴과 맞지 않는 답은 matched가 비어 있다', () => {
    const d = diagnose(mistakeGuesses('health', s, r), r.insurance.healthMonthly, 40)
    expect(d.matched).toEqual([])
  })
})
