import type { ReactNode } from 'react'
import { reliableMoney, type BizTaxResult } from '../lib/calc.ts'
import { fixed } from '../rules/rules2026.ts'
import { pct, won } from '../components/format.ts'
import { bracketRow, fixedRow, yearlyRow } from '../components/rulesView.ts'
import { IconBook, IconDoc, IconRuler } from '../components/icons.tsx'
import {
  Badge,
  Band,
  Disclaimer,
  ListRow,
  Notice,
  NumberField,
  Promo,
  RulesFooter,
  Section,
  SelectField,
} from '../components/ui.tsx'
import type { Results } from '../results.ts'
import type { AppState } from '../state.ts'

const INDUSTRIES = [{ value: '940306', label: '1인 미디어 창작자(940306)' }]

function MethodRow({
  icon,
  title,
  result,
  disabled,
  best,
}: {
  icon: ReactNode
  title: string
  result: BizTaxResult
  disabled?: boolean
  best?: boolean
}) {
  return (
    <ListRow
      thumb={icon}
      thumbTone={best ? 'blue' : undefined}
      muted={disabled}
      title={
        <>
          {title}
          {best && <Badge>세금 가장 적음</Badge>}
          {disabled && <Badge tone="gray">적용 불가</Badge>}
        </>
      }
      sub={`소득금액 ${won(result.income)}만\u00a0원 · 결정세액 ${won(result.determinedTax)}만\u00a0원`}
      right={
        <>
          <div className={`kb-t-num-md ${disabled ? 'kb-c-500' : best ? 'kb-c-blue' : ''}`}>
            {won(result.withLocal)}만 원
          </div>
          <div className="kb-t-label kb-c-500 mt-0.5">지방세 포함</div>
        </>
      }
    />
  )
}

export function SetAsideScreen({
  state,
  results,
  update,
}: {
  state: AppState
  results: Results
  update: (fn: (s: AppState) => void) => void
}) {
  const t = state.tax
  const { past, thisYear, insurance } = results
  const eligibleOptions = [
    ...(thisYear.simpleRateEligible ? [thisYear.simple.withLocal] : []),
    thisYear.standard.withLocal,
    thisYear.bookkeeping.withLocal,
  ]
  const lowest = Math.min(...eligibleOptions)
  const per100 = reliableMoney(100, state.realSalary.saveRate, 0, 0)
  const limit = fixed.simpleRateLimit.value

  return (
    <>
      <Section>
        <Promo label="수입이 들어올 때마다" title={`${pct(state.realSalary.saveRate)} 떼기`}>
          100만 원이 들어오면 {won(-per100.setAside)}만 원을 세금·보험 통장으로 옮겨 두세요
        </Promo>
        <Disclaimer />
        <div className="mt-2">
          <NumberField
            label="적립률 (진짜 월급과 같은 값)"
            unit="%"
            step={0.1}
            value={Math.round(state.realSalary.saveRate * 1000) / 10}
            onChange={(n) => update((s) => void (s.realSalary.saveRate = n / 100))}
          />
        </div>
      </Section>

      <Band />

      <Section eyebrow="2026년 귀속 · 내년 5월 신고" title="신고 방식별 예상 세금이에요">
        <div className="kb-card-gray flex items-center justify-between gap-3">
          <div>
            <div className="kb-t-body-st">단순경비율</div>
            <div className="kb-t-caption kb-c-500 mt-0.5">
              작년 수입 {won(t.revenue2025)}만 원 {thisYear.simpleRateEligible ? '<' : '≥'} 기준 {won(limit)}만 원
            </div>
          </div>
          <Badge tone={thisYear.simpleRateEligible ? 'blue' : 'gray'}>
            {thisYear.simpleRateEligible ? '쓸 수 있어요' : '쓸 수 없어요'}
          </Badge>
        </div>

        <div className="mt-2">
          <MethodRow
            icon={<IconBook />}
            title="간편장부(실제 경비)"
            result={thisYear.bookkeeping}
            best={thisYear.bookkeeping.withLocal === lowest}
          />
          <MethodRow
            icon={<IconRuler />}
            title="기준경비율(장부 없이)"
            result={thisYear.standard}
            best={thisYear.standard.withLocal === lowest}
          />
          <MethodRow
            icon={<IconDoc />}
            title="단순경비율"
            result={thisYear.simple}
            disabled={!thisYear.simpleRateEligible}
            best={thisYear.simpleRateEligible && thisYear.simple.withLocal === lowest}
          />
        </div>

        <Notice className="mt-2">
          <p>간편장부: 장부를 쓰면 실제 경비를 인정받아요.</p>
          <p className="mt-1">기준경비율: 주요경비 0 가정, 단순경비율 소득금액 × 배율과 비교해 적은 쪽이에요.</p>
          <p className="mt-1">단순경비율: 참고용. 직전연도 수입이 기준보다 적을 때만 쓸 수 있어요.</p>
        </Notice>
        <Disclaimer />
      </Section>

      <Band />

      <Section eyebrow="입력" title="올해 수입과 경비를 넣어 보세요">
        <NumberField label="작년(2025) 수입" value={t.revenue2025} onChange={(n) => update((s) => void (s.tax.revenue2025 = n))} />
        <NumberField label="올해(2026) 예상 수입" value={t.revenue2026} onChange={(n) => update((s) => void (s.tax.revenue2026 = n))} />
        <SelectField label="업종" value="940306" options={INDUSTRIES} onChange={() => {}} />
        <NumberField
          label="올해 실제 경비"
          value={t.actualExpense2026}
          onChange={(n) => update((s) => void (s.tax.actualExpense2026 = n))}
        />
        <p className="kb-t-caption kb-c-500 mt-2">
          경비율은 확인한 940306 값만 들어 있어요. 다른 업종은 국세청 경비율 조회에서 확인하세요.
        </p>
      </Section>

      <Band />

      <Section eyebrow="2025년 귀속 신고 · 2026년 보험료" title="작년 신고와 올해 보험료예요">
        <div className="kb-card-gray">
          <div className="kb-t-body-st kb-c-700">추가로 낼 세금(지방세 포함)</div>
          <div className={`kb-t-num-xl mt-1 ${past.additionalWithLocal > 0 ? 'kb-c-danger' : 'kb-c-blue'}`}>
            {won(past.additionalWithLocal)}만 원
          </div>
          <div className="kb-t-caption kb-c-500 mt-1">
            결정세액 {won(past.determinedTax)}만 원 − 미리 낸 세금 {won(t.prepaid2025)}만 원 기준, 가산세 제외
          </div>
        </div>

        <dl className="mt-3">
          <div className="kb-kv kb-t-body">
            <dt>단순경비율 적용</dt>
            <dd>{past.eligible ? '가능' : '불가'}</dd>
          </div>
          <div className="kb-kv kb-t-body">
            <dt>소득금액</dt>
            <dd>{won(past.income)}만 원</dd>
          </div>
          <div className="kb-kv kb-t-body">
            <dt>건강+장기요양(월)</dt>
            <dd>{won(insurance.healthMonthly)}만 원</dd>
          </div>
          <div className="kb-kv kb-t-body">
            <dt>국민연금(월)</dt>
            <dd>{won(insurance.pensionMonthly)}만 원</dd>
          </div>
          <div className="kb-kv kb-t-body">
            <dt>건강보험 피부양자</dt>
            <dd>
              <Badge tone={insurance.keepsDependent ? 'blue' : 'danger'}>
                {insurance.keepsDependent ? '유지' : '상실'}
              </Badge>
            </dd>
          </div>
        </dl>
        <p className="kb-t-caption kb-c-500 mt-2">
          보험료는 작년 소득금액에 {t.insuranceYear}년 요율을 적용했어요(지역가입자, 소득분만).
        </p>
        <Disclaimer />

        <div className="mt-5 border-t border-gray-100 pt-2">
          <NumberField label="재작년(2024) 수입" value={t.revenue2024} onChange={(n) => update((s) => void (s.tax.revenue2024 = n))} />
          <NumberField label="작년 미리 낸 소득세" value={t.prepaid2025} onChange={(n) => update((s) => void (s.tax.prepaid2025 = n))} />
        </div>
      </Section>

      <RulesFooter
        rows={[
          fixedRow('simpleRateLimit'),
          fixedRow('simpleRateBase'),
          fixedRow('simpleRateOver'),
          fixedRow('overRateThreshold'),
          fixedRow('standardRate'),
          fixedRow('bookkeepingMultiplier'),
          fixedRow('basicDeduction'),
          fixedRow('standardCreditBiz'),
          bracketRow(),
          fixedRow('localTaxRate'),
          yearlyRow('health', t.insuranceYear),
          yearlyRow('longTermCare', t.insuranceYear),
          yearlyRow('pension', t.insuranceYear),
          fixedRow('dependentIncomeLimit'),
        ]}
      />
    </>
  )
}
