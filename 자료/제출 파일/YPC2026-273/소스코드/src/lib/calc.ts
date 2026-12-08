/**
 * 계산 함수 (재무시뮬레이터.xlsx '소득분포'·'세금'·'진로비교' 시트 수식을 그대로 옮김)
 *
 * - 금액 단위: 만 원. 반올림하지 않는다(화면에서 표시할 때만 반올림).
 * - 제도 값은 src/rules/rules2026.ts에서만 불러온다.
 * - 각 함수 주석의 [시트!셀]은 대응하는 엑셀 위치다.
 */
import {
  fixed,
  taxBrackets,
  wageDeduction,
  wageTaxCredit,
  yearRates,
  type RuleYear,
} from '../rules/rules2026.ts'

/** 분석 기준(제도 값 아님): 하위 20% */
export const LOW_PERCENTILE = 0.2
/** 1년 = 12개월(제도 값 아님) */
const MONTHS = 12

/* ════════════════ 공통 ════════════════ */

/** 엑셀 PERCENTILE(=PERCENTILE.INC): 선형 보간 */
export function percentileInc(values: number[], p: number): number {
  if (values.length === 0) throw new Error('값이 없습니다')
  const s = [...values].sort((a, b) => a - b)
  const rank = p * (s.length - 1)
  const lo = Math.floor(rank)
  const hi = Math.ceil(rank)
  return s[lo] + (rank - lo) * (s[hi] - s[lo])
}

export function median(values: number[]): number {
  return percentileInc(values, 0.5)
}

/**
 * 산출세액. 엑셀: IF(과표<=0, 0, 과표*VLOOKUP(과표,BRK,2,TRUE) - VLOOKUP(과표,BRK,3,TRUE))
 */
export function progressiveTax(taxBase: number): number {
  if (taxBase <= 0) return 0
  const row = findRow(taxBrackets.rows, taxBase)
  return taxBase * row.rate - row.deduction
}

/** VLOOKUP(…, TRUE): from <= x 인 마지막 행 */
function findRow<T extends { from: number }>(rows: readonly T[], x: number): T {
  let found = rows[0]
  for (const r of rows) if (r.from <= x) found = r
  return found
}

/** 지방소득세 포함 금액 = 소득세 × (1 + LOCAL) */
export function withLocalTax(incomeTax: number): number {
  return incomeTax * (1 + fixed.localTaxRate.value)
}

/* ════════════════ ① 소득분포 (M1) ════════════════ */

export interface IncomeStats {
  sum: number
  mean: number
  median: number
  p20: number
  min: number
  max: number
  /** 하위 20% 미만인 달 수. [소득분포!D11] COUNTIF(B5:B16,"<"&D8) */
  monthsBelowP20: number
}

/** [소득분포!D5:D11] */
export function incomeStats(incomes: number[]): IncomeStats {
  const sum = incomes.reduce((a, b) => a + b, 0)
  const p20 = percentileInc(incomes, LOW_PERCENTILE)
  return {
    sum,
    mean: sum / incomes.length,
    median: median(incomes),
    p20,
    min: Math.min(...incomes),
    max: Math.max(...incomes),
    monthsBelowP20: incomes.filter((x) => x < p20).length,
  }
}

export interface ReliableRow {
  income: number
  /** 세금·보험 적립(음수) */
  setAside: number
  /** 고정 경비(음수) */
  fixedCost: number
  /** 믿고 쓸 수 있는 돈 */
  reliable: number
  /** 생활비 대비(+ 여유, − 부족) */
  vsLiving: number
}

/** [소득분포!B18:F19] 믿고 쓸 수 있는 돈 = 월 수입 − 수입×적립률 − 고정 경비 */
export function reliableMoney(
  income: number,
  saveRate: number,
  fixedCost: number,
  livingCost: number,
): ReliableRow {
  const setAside = -income * saveRate
  const cost = -fixedCost
  const reliable = income + setAside + cost
  return { income, setAside, fixedCost: cost, reliable, vsLiving: reliable - livingCost }
}

export interface RealSalaryInput {
  incomes: number[]
  saveRate: number
  fixedCost: number
  livingCost: number
}

export function realSalary(input: RealSalaryInput) {
  const stats = incomeStats(input.incomes)
  return {
    stats,
    mean: reliableMoney(stats.mean, input.saveRate, input.fixedCost, input.livingCost),
    p20: reliableMoney(stats.p20, input.saveRate, input.fixedCost, input.livingCost),
  }
}

/**
 * 적자 나는 달 수: 그 달 수입으로 계산한 믿고 쓸 수 있는 돈이 생활비보다 적은 달.
 * 엑셀에는 수식이 없다. 기획서 3장 화면 ①의 결과 항목("적자 나는 달 수")을 위해 추가.
 * reliableMoney(엑셀 소득분포 E·F열 수식)를 달마다 적용한다.
 */
export function deficitMonths(input: RealSalaryInput): boolean[] {
  return input.incomes.map(
    (x) => reliableMoney(x, input.saveRate, input.fixedCost, input.livingCost).vsLiving < 0,
  )
}

/* ════════════════ ② 세금 (M2) ════════════════ */

/** [세금!B7] 직전연도 수입금액 < 3,600만 원이면 단순경비율 대상 */
export function canUseSimpleRate(prevYearRevenue: number): boolean {
  return prevYearRevenue < fixed.simpleRateLimit.value
}

/** [세금!B8] MIN(수입,4000)×기본율 + MAX(수입−4000,0)×초과율 */
export function simpleRateExpense(revenue: number): number {
  const t = fixed.overRateThreshold.value
  return (
    Math.min(revenue, t) * fixed.simpleRateBase.value +
    Math.max(revenue - t, 0) * fixed.simpleRateOver.value
  )
}

/** 단순경비율 소득금액 = 수입 − 단순경비율 경비 */
export function simpleRateIncome(revenue: number): number {
  return revenue - simpleRateExpense(revenue)
}

/**
 * [세금!B25] 기준경비율 소득금액(주요경비 0 가정)
 * = MIN(수입 − 수입×기준경비율, 단순경비율 소득금액 × 배율)
 */
export function standardRateIncome(revenue: number): number {
  return Math.min(
    revenue - revenue * fixed.standardRate.value,
    simpleRateIncome(revenue) * fixed.bookkeepingMultiplier.value,
  )
}

export interface BizTaxResult {
  /** 소득금액 */
  income: number
  /** 과세표준(기본공제 차감) */
  taxBase: number
  /** 산출세액 */
  calculatedTax: number
  /** 결정세액(표준세액공제 7만 원 차감) */
  determinedTax: number
  /** 지방세 포함 */
  withLocal: number
}

/** [세금!B24:F26 한 행] 사업소득만 있는 사람의 세금 */
export function bizTax(income: number): BizTaxResult {
  const taxBase = income - fixed.basicDeduction.value
  const calculatedTax = progressiveTax(taxBase)
  const determinedTax = Math.max(calculatedTax - fixed.standardCreditBiz.value, 0)
  return { income, taxBase, calculatedTax, determinedTax, withLocal: withLocalTax(determinedTax) }
}

export interface PastYearTaxInput {
  /** 직전연도 수입금액 [세금!B5] */
  prevYearRevenue: number
  /** 해당연도 수입금액(현물 포함) [세금!B6] */
  revenue: number
  /** 기납부 소득세 [세금!B13] */
  prepaidTax: number
}

/** [세금!B7:B15] ① 단순경비율로 신고한 연도 세금 */
export function pastYearSimpleTax(input: PastYearTaxInput) {
  const expense = simpleRateExpense(input.revenue)
  const t = bizTax(input.revenue - expense)
  const additional = t.determinedTax - input.prepaidTax
  return {
    eligible: canUseSimpleRate(input.prevYearRevenue),
    expense,
    ...t,
    additionalTax: additional,
    additionalWithLocal: withLocalTax(additional),
  }
}

export interface ThisYearTaxInput {
  /** 직전연도 수입금액 [세금!B6] */
  prevYearRevenue: number
  /** 올해 예상 수입금액 [세금!B19] */
  revenue: number
  /** 실제 경비(간편장부 기장 시) [세금!B20] */
  actualExpense: number
}

/** [세금!B21:F26] ② 신고 방식 3가지 비교 */
export function thisYearTaxOptions(input: ThisYearTaxInput) {
  return {
    simpleRateEligible: canUseSimpleRate(input.prevYearRevenue),
    /** (참고) 단순경비율 — 대상이 아니면 화면에서 '적용 불가' 표시 */
    simple: bizTax(simpleRateIncome(input.revenue)),
    /** 기준경비율(장부 미기장) */
    standard: bizTax(standardRateIncome(input.revenue)),
    /** 간편장부(실제 경비) */
    bookkeeping: bizTax(input.revenue - input.actualExpense),
  }
}

/**
 * [세금!B29:B31] ③ 지역가입자 보험료(월)와 피부양자 유지 여부.
 * 엑셀은 연도를 2026으로 수식에 직접 썼다. 여기서는 인자로 받는다.
 */
export function regionalInsurance(bizIncome: number, year: RuleYear) {
  const r = yearRates(year)
  return {
    healthMonthly: (bizIncome * (r.health + r.longTermCare)) / MONTHS,
    pensionMonthly: (bizIncome * r.pension) / MONTHS,
    keepsDependent: bizIncome <= fixed.dependentIncomeLimit.value,
  }
}

/* ════════════════ ③ 진로비교 (M3·M4) ════════════════ */

/** [진로비교!C13] 근로소득금액 = 총급여 − MIN(한도, 근로소득공제) */
export function wageIncome(grossSalary: number): number {
  const row = findRow(wageDeduction.rows, grossSalary)
  const deduction = row.base + (grossSalary - row.from) * row.rate
  return grossSalary - Math.min(wageDeduction.cap, deduction)
}

/**
 * [진로비교!C22] 근로소득세액공제
 * 근로소득분 산출세액 = 산출세액 × 근로소득금액 / 종합소득금액
 */
export function wageTaxCreditAmount(
  calculatedTax: number,
  wageIncomeAmount: number,
  totalIncome: number,
  grossSalary: number,
): number {
  const c = wageTaxCredit
  const wageTax = (calculatedTax * wageIncomeAmount) / totalIncome
  const credit =
    wageTax <= c.threshold
      ? wageTax * c.lowRate
      : c.baseAboveThreshold + (wageTax - c.threshold) * c.highRate
  const tier = c.limits.find((t) => grossSalary <= t.upTo) ?? c.limits[c.limits.length - 1]
  const limit = Math.max(tier.base - (grossSalary - tier.over) * tier.reduceRate, tier.floor)
  return Math.min(credit, limit)
}

export interface EmployeeInput {
  year: RuleYear
  grossSalary: number
  /** 부업 사업소득금액(수입 − 경비). 없으면 0 */
  sideIncome: number
}

/** [진로비교!C12:C30] 근로자(+부업) 세금·보험 */
export function employeeCase(input: EmployeeInput) {
  const r = yearRates(input.year)
  const share = fixed.employeeShare.value
  const gross = input.grossSalary
  const wage = wageIncome(gross)
  const total = wage + input.sideIncome

  const pension = gross * r.pension * share
  const health = gross * (r.health + r.longTermCare) * share
  const employment = gross * r.employment
  const insuranceTotal = pension + health + employment

  // [가] 특별소득공제 적용
  const baseA = total - fixed.basicDeduction.value - pension - health - employment
  const calcA = progressiveTax(baseA)
  const creditA = wageTaxCreditAmount(calcA, wage, total, gross)
  const taxA = Math.max(calcA - creditA, 0)

  // [나] 표준세액공제 13만 원 적용
  const baseB = total - fixed.basicDeduction.value - pension
  const calcB = progressiveTax(baseB)
  const creditB = wageTaxCreditAmount(calcB, wage, total, gross)
  const taxB = Math.max(calcB - creditB - fixed.standardCreditWage.value, 0)

  return {
    grossSalary: gross,
    wageIncome: wage,
    sideIncome: input.sideIncome,
    totalIncome: total,
    pension,
    health,
    employment,
    insuranceTotal,
    special: { taxBase: baseA, calculatedTax: calcA, wageCredit: creditA, determinedTax: taxA },
    standard: { taxBase: baseB, calculatedTax: calcB, wageCredit: creditB, determinedTax: taxB },
    /** [C28] 유리한 쪽, 지방세 포함 */
    taxWithLocal: withLocalTax(Math.min(taxA, taxB)),
    /** [C29] */
    method: taxA <= taxB ? ('특별소득공제' as const) : ('표준세액공제' as const),
    /** [C30] 부업 소득이 보수 외 소득 기준 초과 시 추가 건강보험료 발생 */
    extraHealthPremium: input.sideIncome > fixed.extraIncomeLimit.value,
  }
}

/** [진로비교!G12:G19] 전업(지역가입자) 한 시나리오 */
export function freelanceCase(revenue: number, expense: number, year: RuleYear) {
  const r = yearRates(year)
  const income = revenue - expense
  const pension = income * r.pension
  const health = income * (r.health + r.longTermCare)
  const taxBase = income - health - pension - fixed.basicDeduction.value
  const calculatedTax = progressiveTax(taxBase)
  const tax = withLocalTax(Math.max(calculatedTax - fixed.standardCreditBiz.value, 0))
  return {
    revenue,
    expense,
    bizIncome: income,
    pension,
    health,
    insuranceTotal: pension + health,
    taxBase,
    calculatedTax,
    taxWithLocal: tax,
  }
}

export interface SummaryRow {
  revenue: number
  expense: number
  insurance: number
  tax: number
  disposable: number
  severance: number
  /** 실질 합계 */
  realTotal: number
}

function summaryRow(revenue: number, expense: number, insurance: number, tax: number, severance: number): SummaryRow {
  const disposable = revenue - expense - insurance - tax
  return { revenue, expense, insurance, tax, disposable, severance, realTotal: disposable + severance }
}

/**
 * [진로비교!A44:C58] 전업 손익분기: 대안 A 실질 합계와 같아지는 전업 수입.
 * 세율 구간마다 역산하고, 과세표준이 그 구간 안에 드는 값을 고른다(엑셀 SUMPRODUCT와 같게 합산).
 */
export function breakEvenRevenue(target: number, fullExpense: number, year: RuleYear) {
  const r = yearRates(year)
  const k = 1 - r.pension - r.health - r.longTermCare
  const L = 1 + fixed.localTaxRate.value
  const basic = fixed.basicDeduction.value
  const std = fixed.standardCreditBiz.value
  const rows = taxBrackets.rows.map((b, i) => {
    const upper = taxBrackets.rows[i + 1]?.from ?? Infinity
    const incomeK = (target - L * (basic * b.rate + b.deduction + std)) / (1 - L * b.rate)
    const taxBase = incomeK - basic
    const inRange = taxBase >= b.from && taxBase < upper
    return { from: b.from, upper, rate: b.rate, incomeK, taxBase, inRange, revenue: fullExpense + incomeK / k }
  })
  const revenue = rows.reduce((s, x) => s + (x.inRange ? x.revenue : 0), 0)
  return { k, rows, revenue }
}

export interface CareerInput {
  /** 적용 연도 [진로비교!C4] */
  year: RuleYear
  /** 연봉 [C5] */
  salary: number
  /** 부업 수입 [C6] */
  sideRevenue: number
  /** 부업 제작비 [C7] */
  sideExpense: number
  /** 전업 제작비 [C8] */
  fullExpense: number
  /** 전업 수입 시나리오 [G12:I12] */
  scenarios: { keep: number; down: number; up: number }
  /** 최근 12개월 수입 합계 [소득분포!D5] */
  recent12Sum: number
  /** 최고 실적 [C60에 직접 쓴 4300] */
  bestRevenue: number
}

/** [진로비교!A33:C62] 표 9 요약과 손익분기 */
export function careerCompare(input: CareerInput) {
  const a = employeeCase({ year: input.year, grossSalary: input.salary, sideIncome: 0 })
  const b = employeeCase({
    year: input.year,
    grossSalary: input.salary,
    sideIncome: input.sideRevenue - input.sideExpense,
  })
  const keep = freelanceCase(input.scenarios.keep, input.fullExpense, input.year)
  const down = freelanceCase(input.scenarios.down, input.fullExpense, input.year)
  const up = freelanceCase(input.scenarios.up, input.fullExpense, input.year)
  const severance = input.salary / MONTHS

  const summary = {
    A: summaryRow(input.salary, 0, a.insuranceTotal, a.taxWithLocal, severance),
    B: summaryRow(input.salary + input.sideRevenue, input.sideExpense, b.insuranceTotal, b.taxWithLocal, severance),
    C_keep: summaryRow(keep.revenue, keep.expense, keep.insuranceTotal, keep.taxWithLocal, 0),
    C_down: summaryRow(down.revenue, down.expense, down.insuranceTotal, down.taxWithLocal, 0),
    C_up: summaryRow(up.revenue, up.expense, up.insuranceTotal, up.taxWithLocal, 0),
  }

  const breakEven = breakEvenRevenue(summary.A.realTotal, input.fullExpense, input.year)

  return {
    employee: a,
    employeeWithSide: b,
    freelance: { keep, down, up },
    summary,
    breakEven,
    /** [C59] 손익분기 ÷ 최근 12개월 수입 */
    breakEvenVsRecent: breakEven.revenue / input.recent12Sum,
    /** [C60] 손익분기 ÷ 최고 실적 − 1 */
    breakEvenOverBest: breakEven.revenue / input.bestRevenue - 1,
    /** [C61] A − C(유지) 실질 합계 차이 */
    gapAvsKeep: summary.A.realTotal - summary.C_keep.realTotal,
    /** [C62] C(하락) 월 가처분소득 */
    downMonthlyDisposable: summary.C_down.disposable / MONTHS,
  }
}

/* ════════════════ ④ AI비교 ════════════════ */

/** 과세표준에 적용되는 한계세율. VLOOKUP(과표, BRK, 2, TRUE) */
export function marginalRate(taxBase: number): number {
  return findRow(taxBrackets.rows, taxBase).rate
}

/**
 * [AI비교!D18] 노란우산공제 절세액(지방세 포함)
 * = 소득공제 한도 × 한계세율(전업 유지 과세표준 기준) × (1 + 지방세율)
 */
export function noranTaxSaving(taxBase: number): number {
  return fixed.noranDeductionLimit.value * marginalRate(taxBase) * (1 + fixed.localTaxRate.value)
}

/** AI 답 판정 기준(제도 값 아님). 기획서 8-3·AI비교 시트 A20 설명 */
export const AI_JUDGE = {
  /** 중대: 차이 ≥ 10% 또는 차이 ≥ 50만 원 */
  majorAmount: 50,
  majorRatio: 0.1,
  /** 경미: 차이 ≥ 3% */
  minorRatio: 0.03,
} as const

export type Verdict = '일치' | '경미' | '중대'

/**
 * [AI비교!F5:G5] AI 답 판정.
 * - 숫자: 차이 ≥ 10% 또는 ≥ 50만 원 → 중대, ≥ 3% → 경미, 그 밖 → 일치
 * - 예/아니오 등 글자: 같으면 일치, 다르면 중대
 * 주의: 엑셀 G5 수식은 MAX(50, 10%)(둘 다 넘어야 중대)였지만, 시트 A20 설명과 기획서 8-3의
 * "10% 또는 50만 원 이상"을 따르라는 사용자 지시(2026-11-15)에 따라 '또는'으로 판정한다.
 */
export function judgeAiAnswer(
  appValue: number | string,
  aiValue: number | string,
): { diff: number | null; verdict: Verdict } {
  if (typeof appValue === 'number' && typeof aiValue === 'number') {
    const diff = aiValue - appValue
    const gap = Math.abs(diff)
    const base = Math.abs(appValue)
    if (gap >= AI_JUDGE.majorAmount || gap >= AI_JUDGE.majorRatio * base) return { diff, verdict: '중대' }
    if (gap >= AI_JUDGE.minorRatio * base) return { diff, verdict: '경미' }
    return { diff, verdict: '일치' }
  }
  return { diff: null, verdict: appValue === aiValue ? '일치' : '중대' }
}
