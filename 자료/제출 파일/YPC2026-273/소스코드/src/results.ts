/**
 * 화면 상태 → calc.ts 결과. 여러 화면(특히 ④ AI 답 검산)이 같은 결과를 쓰도록 한곳에서 만든다.
 */
import {
  careerCompare,
  deficitMonths,
  pastYearSimpleTax,
  realSalary,
  regionalInsurance,
  thisYearTaxOptions,
} from './lib/calc.ts'
import type { AppState } from './state.ts'

export function computeAll(s: AppState) {
  const salary = realSalary(s.realSalary)
  const deficits = deficitMonths(s.realSalary)
  const past = pastYearSimpleTax({
    prevYearRevenue: s.tax.revenue2024,
    revenue: s.tax.revenue2025,
    prepaidTax: s.tax.prepaid2025,
  })
  const thisYear = thisYearTaxOptions({
    prevYearRevenue: s.tax.revenue2025,
    revenue: s.tax.revenue2026,
    actualExpense: s.tax.actualExpense2026,
  })
  const insurance = regionalInsurance(past.income, s.tax.insuranceYear)
  const career = careerCompare({ ...s.career, recent12Sum: salary.stats.sum })
  return { salary, deficits, past, thisYear, insurance, career }
}

export type Results = ReturnType<typeof computeAll>
