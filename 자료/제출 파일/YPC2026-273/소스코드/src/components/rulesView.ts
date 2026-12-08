/**
 * '적용한 제도 값' 펼침 메뉴에 보여 줄 행을 rules2026.ts에서 만든다(표시용, 값 추가 없음).
 */
import {
  fixed,
  RULE_YEARS,
  taxBrackets,
  wageDeduction,
  wageTaxCredit,
  yearly,
  type Rule,
  type RuleYear,
  type YearlyRule,
} from '../rules/rules2026.ts'
import { pct, won } from './format.ts'

export interface RuleRow {
  label: string
  value: string
  basis: string
  checkedAt: string
  note?: string
}

function ruleValue(r: Rule): string {
  if (r.unit === '비율') return pct(r.value, 3)
  if (r.unit === '배') return `${r.value}배`
  return `${won(r.value)}만 원`
}

export function fixedRow(key: keyof typeof fixed): RuleRow {
  const r: Rule = fixed[key]
  return { label: r.label, value: ruleValue(r), basis: r.basis, checkedAt: r.checkedAt, note: r.note }
}

/** year를 주면 그 해 값만, 안 주면 모든 연도 값을 보여 준다 */
export function yearlyRow(key: keyof typeof yearly, year?: RuleYear): RuleRow {
  const r: YearlyRule = yearly[key]
  const years = year ? [year] : RULE_YEARS
  return {
    label: r.label,
    value: years.map((y) => `${y}년 ${pct(r.values[y], 4)}`).join(' · '),
    basis: r.basis,
    checkedAt: r.checkedAt,
    note: r.note,
  }
}

export function bracketRow(): RuleRow {
  return {
    label: taxBrackets.label,
    value: taxBrackets.rows
      .map((b) => `${won(b.from)}만 원~ ${pct(b.rate, 0)}(누진공제 ${won(b.deduction)})`)
      .join(' / '),
    basis: taxBrackets.basis,
    checkedAt: taxBrackets.checkedAt,
  }
}

export function wageDeductionRow(): RuleRow {
  return {
    label: wageDeduction.label,
    value:
      wageDeduction.rows
        .map((r) => `${won(r.from)}만 원~ ${won(r.base)}만 원+초과분 ${pct(r.rate, 0)}`)
        .join(' / ') + ` (한도 ${won(wageDeduction.cap)}만 원)`,
    basis: wageDeduction.basis,
    checkedAt: wageDeduction.checkedAt,
  }
}

export function wageCreditRow(): RuleRow {
  const c = wageTaxCredit
  return {
    label: c.label,
    value:
      `산출세액 ${won(c.threshold)}만 원 이하 ${pct(c.lowRate, 0)}, 초과분 ${pct(c.highRate, 0)}. 한도: ` +
      c.limits
        .map((t) =>
          t.reduceRate === 0
            ? `총급여 ${won(t.upTo)}만 원 이하 ${won(t.base)}만 원`
            : `${Number.isFinite(t.upTo) ? `${won(t.upTo)}만 원 이하` : '그 초과'} ${won(t.base)}만 원−(총급여−${won(t.over)}만 원)×${pct(t.reduceRate, 1)}(최저 ${won(t.floor)}만 원)`,
        )
        .join(' / '),
    basis: c.basis,
    checkedAt: c.checkedAt,
    note: c.note,
  }
}
