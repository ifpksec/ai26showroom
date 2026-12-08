/**
 * 김하늘 씨 예시 데이터 (재무시뮬레이터.xlsx 파란 글씨 입력값 그대로).
 * 앱을 처음 열 때 이 값이 들어간다. 단위: 만 원.
 */
import type { CareerInput, PastYearTaxInput, RealSalaryInput, ThisYearTaxInput } from '../lib/calc.ts'
import type { RuleYear } from '../rules/rules2026.ts'

/** [소득분포!A5:B16] 2025.11 ~ 2026.10 */
export const exampleMonths = [
  '2025.11', '2025.12', '2026.01', '2026.02', '2026.03', '2026.04',
  '2026.05', '2026.06', '2026.07', '2026.08', '2026.09', '2026.10',
]

/** [소득분포!B5:B16, D13:D15] */
export const exampleRealSalary: RealSalaryInput = {
  incomes: [240, 300, 480, 590, 350, 120, 200, 250, 430, 280, 160, 600],
  saveRate: 0.16,
  fixedCost: 73,
  livingCost: 140,
}

/** [세금!B5, B6, B13] 2025년 귀속 */
export const examplePastYearTax: PastYearTaxInput = {
  prevYearRevenue: 630,
  revenue: 4510,
  prepaidTax: 69,
}

/** [세금!B6, B19, B20] 2026년 귀속 */
export const exampleThisYearTax: ThisYearTaxInput = {
  prevYearRevenue: 4510,
  revenue: 4300,
  actualExpense: 880,
}

/** [세금!B29:B31] 지역가입자 보험료에 쓰는 연도(엑셀 수식에 직접 쓴 2026) */
export const exampleInsuranceYear: RuleYear = 2026

/** [진로비교!C4:C8, G12:I12], [소득분포!D5], [진로비교!C60의 4300] */
export const exampleCareer: CareerInput = {
  year: 2027,
  salary: 3800,
  sideRevenue: 2000,
  sideExpense: 600,
  fullExpense: 880,
  scenarios: { keep: 4000, down: 2400, up: 5500 },
  recent12Sum: 4000,
  bestRevenue: 4300,
}
