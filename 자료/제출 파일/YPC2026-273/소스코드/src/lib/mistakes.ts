/**
 * ④ AI 답 검산 — 오답 원인 추정.
 *
 * AI가 흔히 하는 계산 실수를 하나씩 가정해 다시 계산한다. AI가 말한 값이 그 결과와 같으면
 * "AI가 이렇게 계산했을 수 있다"고 보여 준다.
 *
 * - 새 제도 값을 만들지 않는다. 정답 값(rules2026.ts의 fixed·yearly)과 calc.ts 함수를 그대로 쓰고,
 *   실수 하나만 바꿔 계산한다. 유일한 예외인 오답 값(2,400만 원)도 rules2026.ts의 wrongValues에서 읽는다.
 * - 계산 결과를 화면에 보여 주는 용도이며, 앱의 정답 계산에는 쓰지 않는다.
 */
import {
  bizTax,
  breakEvenRevenue,
  canUseSimpleRate,
  careerCompare,
  judgeAiAnswer,
  marginalRate,
  progressiveTax,
  reliableMoney,
  withLocalTax,
} from './calc.ts'
import { fixed, RULE_YEARS, taxBrackets, wrongValues, yearRates } from '../rules/rules2026.ts'
import type { AppState } from '../state.ts'
import type { Results } from '../results.ts'

export interface MistakeGuess {
  id: string
  /** 실수 이름(짧게) */
  title: string
  /** 어떻게 계산했는지 한 줄 */
  how: string
  /** 그 실수로 계산한 값 */
  value: number | string
}

const MONTHS = 12

/** 1,234 형식(표시용 문구에만 사용) */
const n = (v: number) => v.toLocaleString('ko-KR', { maximumFractionDigits: 1 })
const pctText = (rate: number) => `${n(rate * 100)}%`

/** 항목 id별 흔한 실수 가정 목록 */
export function mistakeGuesses(itemId: string, s: AppState, r: Results): MistakeGuess[] {
  const local = fixed.localTaxRate.value
  const otherInsYear = RULE_YEARS.find((y) => y !== s.tax.insuranceYear)
  const otherCareerYear = RULE_YEARS.find((y) => y !== s.career.year)

  switch (itemId) {
    case 'p20': {
      const { stats } = r.salary
      const { fixedCost, livingCost } = s.realSalary
      return [
        {
          id: 'mean',
          title: '평균 수입으로 계산',
          how: '나쁜 달(하위 20%) 대신 월평균 수입을 기준으로 잡음',
          value: r.salary.mean.reliable,
        },
        {
          id: 'noSave',
          title: '세금·보험 적립을 빼지 않음',
          how: '3.3%만 떼면 끝이라고 보고 적립률만큼 떼지 않음',
          value: reliableMoney(stats.p20, 0, fixedCost, livingCost).reliable,
        },
      ]
    }

    case 'tax2025': {
      const p = r.past
      const rev = s.tax.revenue2025
      return [
        {
          id: 'noOverRate',
          title: '초과율을 적용하지 않음',
          how: `수입 ${n(fixed.overRateThreshold.value)}만 원 초과분에도 기본 경비율(${pctText(fixed.simpleRateBase.value)})을 적용`,
          value: bizTax(rev - rev * fixed.simpleRateBase.value).determinedTax,
        },
        {
          id: 'noStdCredit',
          title: '표준세액공제를 빼지 않음',
          how: `산출세액에서 표준세액공제 ${n(fixed.standardCreditBiz.value)}만 원을 빼지 않음`,
          value: p.calculatedTax,
        },
        {
          id: 'noBasic',
          title: '기본공제를 빼지 않음',
          how: `소득금액에서 본인 기본공제 ${n(fixed.basicDeduction.value)}만 원을 빼지 않음`,
          value: Math.max(progressiveTax(p.income) - fixed.standardCreditBiz.value, 0),
        },
      ]
    }

    case 'extra2025': {
      const p = r.past
      const rev = s.tax.revenue2025
      const noOver = bizTax(rev - rev * fixed.simpleRateBase.value).determinedTax
      return [
        {
          id: 'noLocal',
          title: '지방소득세를 빼먹음',
          how: `소득세만 계산하고 지방소득세(소득세의 ${pctText(local)})를 더하지 않음`,
          value: p.additionalTax,
        },
        {
          id: 'noPrepaid',
          title: '미리 낸 세금을 빼지 않음',
          how: '3.3%로 이미 낸 소득세를 빼지 않고 결정세액 전체를 냄',
          value: p.withLocal,
        },
        {
          id: 'noOverRate',
          title: '초과율을 적용하지 않음',
          how: `수입 ${n(fixed.overRateThreshold.value)}만 원 초과분에도 기본 경비율을 적용`,
          value: withLocalTax(noOver - s.tax.prepaid2025),
        },
      ]
    }

    case 'book2026':
    case 'std2026': {
      const t = r.thisYear
      const target = itemId === 'book2026' ? t.bookkeeping : t.standard
      const guesses: MistakeGuess[] = [
        {
          id: 'noLocal',
          title: '지방소득세를 빼먹음',
          how: `소득세만 계산하고 지방소득세(${pctText(local)})를 더하지 않음`,
          value: target.determinedTax,
        },
        {
          id: 'simple',
          title: '단순경비율로 계산',
          how: t.simpleRateEligible
            ? '이 신고 방식 대신 단순경비율로 계산'
            : `작년 수입이 ${n(fixed.simpleRateLimit.value)}만 원 이상이라 쓸 수 없는 단순경비율로 계산`,
          value: t.simple.withLocal,
        },
      ]
      if (itemId === 'book2026') {
        guesses.push({
          id: 'standard',
          title: '기준경비율로 계산',
          how: '장부를 써서 실제 경비를 인정받는 경우인데 기준경비율로 계산',
          value: t.standard.withLocal,
        })
      }
      return guesses
    }

    case 'simpleOk': {
      const wrong = wrongValues.simpleRateLimit.value
      return [
        {
          id: 'limit2400',
          title: `기준을 ${n(wrong)}만 원으로 봄`,
          how: `940306(인적용역) 기준은 ${n(fixed.simpleRateLimit.value)}만 원인데 ${n(wrong)}만 원으로 판단`,
          value: s.tax.revenue2025 < wrong ? '예' : '아니오',
        },
        {
          id: 'thisYear',
          title: '올해 수입으로 판단',
          how: '직전연도(작년) 수입이 아니라 올해 수입으로 기준과 비교',
          value: canUseSimpleRate(s.tax.revenue2026) ? '예' : '아니오',
        },
      ]
    }

    case 'dependent': {
      const income = r.past.income
      return [
        {
          id: 'confuse2000',
          title: `기준을 ${n(fixed.extraIncomeLimit.value)}만 원으로 봄`,
          how: `피부양자 소득요건(${n(fixed.dependentIncomeLimit.value)}만 원)을 직장가입자 보수 외 소득 기준과 헷갈림`,
          value: income <= fixed.extraIncomeLimit.value ? '유지' : '상실',
        },
        {
          id: 'revenue',
          title: '수입으로 판단',
          how: '경비를 뺀 소득금액이 아니라 수입금액으로 기준과 비교',
          value: s.tax.revenue2025 <= fixed.dependentIncomeLimit.value ? '유지' : '상실',
        },
      ]
    }

    case 'health': {
      const y = yearRates(s.tax.insuranceYear)
      const income = r.past.income
      return [
        {
          id: 'noLtc',
          title: '장기요양보험료를 빼먹음',
          how: '건강보험료만 계산하고 장기요양보험료를 더하지 않음',
          value: (income * y.health) / MONTHS,
        },
        {
          id: 'revenue',
          title: '수입에 요율을 곱함',
          how: '경비를 뺀 소득금액이 아니라 수입금액에 요율을 곱함',
          value: (s.tax.revenue2025 * (y.health + y.longTermCare)) / MONTHS,
        },
        {
          id: 'employeeHalf',
          title: '직장인처럼 절반만 냄',
          how: '지역가입자는 전액 본인 부담인데 회사와 반씩 낸다고 봄',
          value: r.insurance.healthMonthly * fixed.employeeShare.value,
        },
      ]
    }

    case 'pension': {
      const y = yearRates(s.tax.insuranceYear)
      const income = r.past.income
      const guesses: MistakeGuess[] = [
        {
          id: 'revenue',
          title: '수입에 요율을 곱함',
          how: '경비를 뺀 소득금액이 아니라 수입금액에 요율을 곱함',
          value: (s.tax.revenue2025 * y.pension) / MONTHS,
        },
        {
          id: 'employeeHalf',
          title: '직장인처럼 절반만 냄',
          how: '지역가입자는 전액 본인 부담인데 회사와 반씩 낸다고 봄',
          value: r.insurance.pensionMonthly * fixed.employeeShare.value,
        },
      ]
      if (otherInsYear) {
        const other = yearRates(otherInsYear)
        guesses.push({
          id: 'otherYear',
          title: `${otherInsYear}년 요율로 계산`,
          how: `국민연금 요율은 해마다 오르는데 ${otherInsYear}년 요율(${pctText(other.pension)})을 씀`,
          value: (income * other.pension) / MONTHS,
        })
      }
      return guesses
    }

    case 'breakEven': {
      const c = r.career
      const A = c.summary.A
      const guesses: MistakeGuess[] = [
        {
          id: 'noSeverance',
          title: '퇴직금을 빼고 비교',
          how: '취업하면 받는 퇴직금 적립(연봉의 1/12)을 비교에 넣지 않음',
          value: breakEvenRevenue(A.disposable, s.career.fullExpense, s.career.year).revenue,
        },
      ]
      if (otherCareerYear) {
        const alt = careerCompare({ ...s.career, year: otherCareerYear, recent12Sum: r.salary.stats.sum })
        guesses.push({
          id: 'otherYear',
          title: `${otherCareerYear}년 요율로 계산`,
          how: `${s.career.year}년 국민연금·장기요양·고용보험 요율 대신 ${otherCareerYear}년 요율을 씀`,
          value: alt.breakEven.revenue,
        })
      }
      // 근로자가 특별소득공제와 표준세액공제를 함께(중복) 적용하면 A의 세금이 줄고 손익분기가 올라간다.
      const sp = c.employee.special
      const dupTax = withLocalTax(Math.max(sp.calculatedTax - sp.wageCredit - fixed.standardCreditWage.value, 0))
      guesses.push({
        id: 'dupCredit',
        title: '공제를 중복 적용',
        how: `취업(A) 세금에 특별소득공제와 표준세액공제 ${n(fixed.standardCreditWage.value)}만 원을 함께 적용`,
        value: breakEvenRevenue(A.realTotal + A.tax - dupTax, s.career.fullExpense, s.career.year).revenue,
      })
      return guesses
    }

    case 'sideHealth': {
      const side = s.career.sideRevenue
      return [
        {
          id: 'revenue',
          title: '부업 수입으로 판단',
          how: '경비를 뺀 부업 소득금액이 아니라 부업 수입으로 기준과 비교',
          value: side > fixed.extraIncomeLimit.value ? '발생' : '없음',
        },
      ]
    }

    case 'noranSave': {
      const limit = fixed.noranDeductionLimit.value
      const base = r.career.freelance.keep.taxBase
      return [
        {
          id: 'noLocal',
          title: '지방소득세를 빼먹음',
          how: '소득세 절세분만 계산하고 지방소득세 절세분을 더하지 않음',
          value: limit * marginalRate(base),
        },
        {
          id: 'fullLimit',
          title: '공제 한도를 절세액으로 봄',
          how: `소득공제 한도 ${n(limit)}만 원이 그대로 세금에서 빠진다고 봄`,
          value: limit,
        },
        {
          id: 'lowestRate',
          title: '최저 세율로 계산',
          how: `실제 구간 세율(${pctText(marginalRate(base))}) 대신 최저 세율(${pctText(taxBrackets.rows[0].rate)})을 곱함`,
          value: limit * taxBrackets.rows[0].rate * (1 + local),
        },
      ]
    }

    default:
      return []
  }
}

/**
 * 앱 값과 다른 결과가 나오는 실수만 남기고, 그중 AI 답과 같은 것을 고른다.
 * '같다'는 판정 기준(judgeAiAnswer)의 '일치'와 같다.
 */
export function diagnose(guesses: MistakeGuess[], appValue: number | string, aiValue: number | string | null) {
  const candidates = guesses.filter((g) => judgeAiAnswer(appValue, g.value).verdict !== '일치')
  const matched =
    aiValue === null ? [] : candidates.filter((g) => judgeAiAnswer(g.value, aiValue).verdict === '일치')
  return { candidates, matched }
}
