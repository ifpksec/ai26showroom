/**
 * 화면 입력 상태. 메모리에만 두고 저장하지 않는다(새로고침하면 예시 데이터로 돌아감).
 */
import {
  exampleCareer,
  exampleInsuranceYear,
  examplePastYearTax,
  exampleRealSalary,
  exampleThisYearTax,
} from './data/example.ts'
import type { CareerInput, RealSalaryInput } from './lib/calc.ts'
import type { RuleYear } from './rules/rules2026.ts'

export interface TaxState {
  /** 재작년(2024) 수입 */
  revenue2024: number
  /** 작년(2025) 수입 = 2025년 귀속 수입 = 2026년 귀속의 직전연도 수입 */
  revenue2025: number
  /** 2025년 귀속 기납부 소득세 */
  prepaid2025: number
  /** 올해(2026) 예상 수입 */
  revenue2026: number
  /** 올해 실제 경비(간편장부 기장 시) */
  actualExpense2026: number
  /** 지역 보험료 계산 연도 */
  insuranceYear: RuleYear
}

export type CareerState = Omit<CareerInput, 'recent12Sum'>

export interface AppState {
  realSalary: RealSalaryInput
  tax: TaxState
  career: CareerState
}

export function exampleState(): AppState {
  const { recent12Sum: _ignored, ...career } = exampleCareer
  void _ignored
  return {
    realSalary: { ...exampleRealSalary, incomes: [...exampleRealSalary.incomes] },
    tax: {
      revenue2024: examplePastYearTax.prevYearRevenue,
      revenue2025: examplePastYearTax.revenue,
      prepaid2025: examplePastYearTax.prepaidTax,
      revenue2026: exampleThisYearTax.revenue,
      actualExpense2026: exampleThisYearTax.actualExpense,
      insuranceYear: exampleInsuranceYear,
    },
    career: { ...career, scenarios: { ...career.scenarios } },
  }
}
