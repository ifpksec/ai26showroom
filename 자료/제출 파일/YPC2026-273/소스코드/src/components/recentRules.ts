/**
 * 'AI가 모를 수 있는 값' 목록(표시용). 값과 근거는 모두 rules2026.ts에서 읽고 새 값을 만들지 않는다.
 * 고르는 기준: 근거가 최근 의결·고시이거나, 연도마다 값이 달라 예전 값으로 답하기 쉬운 것.
 */
import { fixed, RULE_YEARS, yearly, type YearlyRule } from '../rules/rules2026.ts'
import { pct } from './format.ts'

export interface RecentRuleRow {
  label: string
  /** 값 표시(연도별이면 '2026년 9.5% → 2027년 10%') */
  value: string
  /** 짧은 꼬리표 */
  tag: string
  /** 꼬리표 색: 확정 전 값은 주의 */
  caution?: boolean
  basis: string
  checkedAt: string
  note?: string
}

function yearlyValue(key: keyof typeof yearly): string {
  const r = yearly[key]
  const [a, b] = RULE_YEARS
  const same = r.values[a] === r.values[b]
  return `${a}년 ${pct(r.values[a], 4)} → ${b}년 ${pct(r.values[b], 4)}${same ? '(동결)' : ''}`
}

export function recentRuleRows(): RecentRuleRow[] {
  const y = (key: keyof typeof yearly, tag: string, caution = false): RecentRuleRow => {
    const r: YearlyRule = yearly[key]
    return { label: r.label, value: yearlyValue(key), tag, caution, basis: r.basis, checkedAt: r.checkedAt, note: r.note }
  }
  const f = (key: keyof typeof fixed, tag: string): RecentRuleRow => ({
    label: fixed[key].label,
    value: pct(fixed[key].value, 1),
    tag,
    basis: fixed[key].basis,
    checkedAt: fixed[key].checkedAt,
  })
  return [
    y('pension', '해마다 인상'),
    y('longTermCare', '최근 의결'),
    y('health', '최근 의결'),
    y('employment', '정부안', true),
    f('simpleRateBase', '국세청 고시'),
    f('standardRate', '국세청 고시'),
  ]
}

/** 근거 목록에서 '최근 값' 표시를 붙일 제도 값 이름 */
export const RECENT_RULE_LABELS: ReadonlySet<string> = new Set(recentRuleRows().map((r) => r.label))
