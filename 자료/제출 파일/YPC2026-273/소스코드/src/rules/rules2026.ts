/**
 * 제도 값 (재무시뮬레이터.xlsx '제도값' 시트를 그대로 옮김)
 *
 * - 금액 단위: 만 원. 비율은 소수(9.5% → 0.095).
 * - 계산 코드(src/lib/calc.ts)는 숫자를 직접 쓰지 않고 이 파일만 불러 쓴다.
 * - 모든 값에 근거(basis)와 확인일(checkedAt)을 붙인다.
 * - 엑셀 '제도값' 표에 칸이 없고 수식 안에만 있던 숫자는 note에 그 사실을 적었다.
 */

export const CHECKED_AT = '2026-11-13'

export const RULE_YEARS = [2026, 2027] as const
export type RuleYear = (typeof RULE_YEARS)[number]

export interface Rule {
  label: string
  value: number
  unit: '비율' | '만 원' | '배'
  basis: string
  checkedAt: string
  note?: string
}

export interface YearlyRule {
  label: string
  values: Record<RuleYear, number>
  unit: '비율'
  basis: string
  checkedAt: string
  note?: string
}

/* ───────── 연도별 값 (제도값 A4:F7) ───────── */

export const yearly = {
  pension: {
    label: '국민연금 보험료율',
    values: { 2026: 0.095, 2027: 0.1 },
    unit: '비율',
    basis: '국민연금법(2026년부터 매년 0.5%p 인상, 2033년 13%)',
    checkedAt: CHECKED_AT,
  },
  health: {
    label: '건강보험료율',
    values: { 2026: 0.0719, 2027: 0.0719 },
    unit: '비율',
    basis: '건강보험정책심의위원회 2026.9.8. 의결(2027년 동결)',
    checkedAt: CHECKED_AT,
  },
  longTermCare: {
    label: '장기요양보험료율(소득 대비)',
    values: { 2026: 0.009448, 2027: 0.009994 },
    unit: '비율',
    basis: '장기요양위원회 2025.11.4.(2026년), 2026.10.30.(2027년) 의결',
    checkedAt: CHECKED_AT,
  },
  employment: {
    label: '고용보험료율(근로자 부담)',
    values: { 2026: 0.009, 2027: 0.01 },
    unit: '비율',
    basis: '2026년 현행 0.9%, 2027년 정부 개편안 1.0%(법령 개정 진행 중)',
    checkedAt: CHECKED_AT,
    note: '2027년 값은 정부안(확정 전)',
  },
} as const satisfies Record<string, YearlyRule>

/* ───────── 연도 무관 값 (제도값 A10:F22) ───────── */

export const fixed = {
  basicDeduction: {
    label: '본인 기본공제',
    value: 150,
    unit: '만 원',
    basis: '소득세법 제50조',
    checkedAt: CHECKED_AT,
  },
  standardCreditBiz: {
    label: '표준세액공제(근로소득 없는 종합소득자)',
    value: 7,
    unit: '만 원',
    basis: '소득세법 제59조의4 제9항',
    checkedAt: CHECKED_AT,
  },
  standardCreditWage: {
    label: '표준세액공제(근로소득자, 특별공제 미신청 시)',
    value: 13,
    unit: '만 원',
    basis: '소득세법 제59조의4 제9항',
    checkedAt: CHECKED_AT,
  },
  simpleRateBase: {
    label: '940306 단순경비율 기본율',
    value: 0.641,
    unit: '비율',
    basis: '국세청 고시 제2026-14호(2025년 귀속)',
    checkedAt: CHECKED_AT,
  },
  simpleRateOver: {
    label: '940306 단순경비율 초과율',
    value: 0.497,
    unit: '비율',
    basis: '국세청 고시 제2026-14호 제4조(4천만 원 초과분)',
    checkedAt: CHECKED_AT,
  },
  standardRate: {
    label: '940306 기준경비율',
    value: 0.121,
    unit: '비율',
    basis: '국세청 고시 제2026-14호',
    checkedAt: CHECKED_AT,
  },
  overRateThreshold: {
    label: '초과율 적용 기준 수입금액',
    value: 4000,
    unit: '만 원',
    basis: '국세청 고시 제2026-14호 제4조',
    checkedAt: CHECKED_AT,
  },
  simpleRateLimit: {
    label: '단순경비율 적용 기준(직전연도 수입금액)',
    value: 3600,
    unit: '만 원',
    basis: '국세청 1인 미디어 창작자 세무 안내',
    checkedAt: CHECKED_AT,
    note: '기획서 4장 표에는 근거가 "소득세법 시행령 제143조"로 적혀 있음. 엑셀 표기를 따름. 2,400만 원이 아님.',
  },
  bookkeepingMultiplier: {
    label: '단순경비율 배율(간편장부대상자)',
    value: 2.8,
    unit: '배',
    basis: '소득세법 시행령 제143조',
    checkedAt: CHECKED_AT,
  },
  localTaxRate: {
    label: '지방소득세(소득세 대비)',
    value: 0.1,
    unit: '비율',
    basis: '지방세법',
    checkedAt: CHECKED_AT,
  },
  dependentIncomeLimit: {
    label: '피부양자 소득요건(사업자 미등록)',
    value: 500,
    unit: '만 원',
    basis: '국민건강보험법 시행규칙 별표 1의2',
    checkedAt: CHECKED_AT,
  },
  extraIncomeLimit: {
    label: '직장가입자 보수 외 소득 부과 기준',
    value: 2000,
    unit: '만 원',
    basis: '국민건강보험법 제71조',
    checkedAt: CHECKED_AT,
  },
  noranDeductionLimit: {
    label: '노란우산공제 소득공제 한도(소득금액 4천만 원 이하)',
    value: 600,
    unit: '만 원',
    basis: '조세특례제한법 제86조의3',
    checkedAt: CHECKED_AT,
  },
  employeeShare: {
    label: '근로자 본인 부담 비율(국민연금·건강·장기요양)',
    value: 0.5,
    unit: '비율',
    basis: '엑셀 진로비교 C16·C17 수식(보험료율 ÷ 2)',
    checkedAt: CHECKED_AT,
    note: "엑셀 '제도값' 표에 칸이 없고 수식 안에만 있던 값",
  },
} as const satisfies Record<string, Rule>

/* ───────── 오답 값 (정답 아님) ───────── */

/**
 * 보고서 검증에서 사람과 AI가 실제로 틀렸던 값. 계산에는 절대 쓰지 않는다.
 * ④ AI 답 검산에서 "AI가 이 값으로 계산했을 수 있다"고 원인을 추정할 때만 쓴다.
 */
export const wrongValues = {
  simpleRateLimit: {
    label: '단순경비율 적용 기준(오답)',
    value: 2400,
    unit: '만 원',
    basis: '보고서 검증 로그에서 실제로 나온 오답(CLAUDE.md "2,400만 원이 아니다")',
    checkedAt: CHECKED_AT,
    note: '정답은 fixed.simpleRateLimit(940306 인적용역 3,600만 원). 이 값은 오답 원인 추정에만 쓴다.',
  },
} as const satisfies Record<string, Rule>

/* ───────── 종합소득세 기본세율 (제도값 A25:C34, 이름 BRK) ───────── */

export interface TaxBracket {
  /** 과세표준 하한(만 원) */
  from: number
  rate: number
  /** 누진공제(만 원) */
  deduction: number
}

export const taxBrackets = {
  label: '종합소득세 기본세율',
  basis: '소득세법 제55조',
  checkedAt: CHECKED_AT,
  rows: [
    { from: 0, rate: 0.06, deduction: 0 },
    { from: 1400, rate: 0.15, deduction: 126 },
    { from: 5000, rate: 0.24, deduction: 576 },
    { from: 8800, rate: 0.35, deduction: 1544 },
    { from: 15000, rate: 0.38, deduction: 1994 },
    { from: 30000, rate: 0.4, deduction: 2594 },
    { from: 50000, rate: 0.42, deduction: 3594 },
    { from: 100000, rate: 0.45, deduction: 6594 },
  ] satisfies TaxBracket[],
}

/* ───────── 근로소득공제 (제도값 A36:C42, 이름 WDT) ───────── */

export interface WageDeductionRow {
  /** 총급여 하한(만 원) */
  from: number
  /** 기본 공제(만 원) */
  base: number
  /** 초과분 공제율 */
  rate: number
}

export const wageDeduction = {
  label: '근로소득공제',
  basis: '소득세법 제47조',
  checkedAt: CHECKED_AT,
  /** 공제 한도(만 원). 엑셀에서는 A36 제목 글과 진로비교 C13 수식 안에만 있음 */
  cap: 2000,
  rows: [
    { from: 0, base: 0, rate: 0.7 },
    { from: 500, base: 350, rate: 0.4 },
    { from: 1500, base: 750, rate: 0.15 },
    { from: 4500, base: 1200, rate: 0.05 },
    { from: 10000, base: 1475, rate: 0.02 },
  ] satisfies WageDeductionRow[],
}

/* ───────── 근로소득세액공제 (제도값 A44 설명 + 진로비교 C22 수식) ───────── */

export interface WageCreditLimitTier {
  /** 이 구간에 해당하는 총급여 상한(만 원, 이하). 마지막 구간은 Infinity */
  upTo: number
  /** 한도 계산 시작값(만 원) */
  base: number
  /** 차감 기준 총급여(만 원) */
  over: number
  /** (총급여 - over) × reduceRate 만큼 차감 */
  reduceRate: number
  /** 한도 최저값(만 원) */
  floor: number
}

export const wageTaxCredit = {
  label: '근로소득세액공제',
  basis: '소득세법 제59조',
  checkedAt: CHECKED_AT,
  note: "엑셀 '제도값' 표에 칸이 없고 A44 설명 글과 진로비교 C22 수식 안에만 있던 값. 총급여 1.2억 원 초과 구간(50만 원에서 차감, 최저 20만 원)은 A44 설명에는 없고 수식에만 있음.",
  /** 산출세액 이 금액 이하분 lowRate, 초과분 highRate */
  threshold: 130,
  lowRate: 0.55,
  highRate: 0.3,
  /** threshold 초과 시 기본 공제액(엑셀 수식의 71.5) */
  baseAboveThreshold: 71.5,
  limits: [
    { upTo: 3300, base: 74, over: 0, reduceRate: 0, floor: 74 },
    { upTo: 7000, base: 74, over: 3300, reduceRate: 0.008, floor: 66 },
    { upTo: 12000, base: 66, over: 7000, reduceRate: 0.5, floor: 50 },
    { upTo: Infinity, base: 50, over: 12000, reduceRate: 0.5, floor: 20 },
  ] satisfies WageCreditLimitTier[],
}

/** 연도별 값을 고른다. 엑셀의 INDEX(…, MATCH(연도, YEARS, 0))와 같다. */
export function yearRates(year: RuleYear) {
  if (!RULE_YEARS.includes(year)) {
    throw new Error(`제도 값이 없는 연도입니다: ${year}`)
  }
  return {
    pension: yearly.pension.values[year],
    health: yearly.health.values[year],
    longTermCare: yearly.longTermCare.values[year],
    employment: yearly.employment.values[year],
  }
}
