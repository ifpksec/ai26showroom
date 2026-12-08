import { Bar, BarChart, Cell, LabelList, ResponsiveContainer, XAxis, YAxis } from 'recharts'
import { fixed, RULE_YEARS, type RuleYear } from '../rules/rules2026.ts'
import { won } from '../components/format.ts'
import { bracketRow, fixedRow, wageCreditRow, wageDeductionRow, yearlyRow } from '../components/rulesView.ts'
import {
  Band,
  Collapsible,
  Disclaimer,
  Hero,
  ListRow,
  Notice,
  NumberField,
  RulesFooter,
  Section,
  Toggle,
} from '../components/ui.tsx'
import type { Results } from '../results.ts'
import type { AppState } from '../state.ts'

const C = {
  bar: 'var(--kb-blue)',
  best: 'var(--kb-navy)',
  tick: 'var(--gray-500)',
  label: 'var(--gray-800)',
}

export function JobCompareScreen({
  state,
  results,
  update,
}: {
  state: AppState
  results: Results
  update: (fn: (s: AppState) => void) => void
}) {
  const c = state.career
  const r = results.career
  const s = r.summary
  const cols = [
    { key: 'A', thumb: 'A', name: 'A 취업', full: '취업', row: s.A },
    { key: 'B', thumb: 'B', name: 'B 취업+부업', full: '취업 + 부업', row: s.B },
    { key: 'C1', thumb: 'C', name: 'C 유지', full: '전업 · 수입 유지', row: s.C_keep },
    { key: 'C2', thumb: 'C', name: 'C 하락', full: '전업 · 수입 하락', row: s.C_down },
    { key: 'C3', thumb: 'C', name: 'C 상승', full: '전업 · 수입 상승', row: s.C_up },
  ]
  const chart = cols.map((x) => ({ name: x.name, total: Math.round(x.row.realTotal) }))
  const maxTotal = Math.max(...chart.map((d) => d.total))
  const be = r.breakEven.revenue
  const sideIncome = r.employeeWithSide.sideIncome
  const extra = r.employeeWithSide.extraHealthPremium

  return (
    <>
      <Section>
        <Hero label="전업이 취업(A)과 같아지려면" value={be > 0 ? `연 ${won(be)}만 원` : '계산 범위 밖'}>
          {be > 0 && (
            <>
              <p className="kb-t-body-st mt-1">
                최고 실적({won(c.bestRevenue)}만 원)보다{' '}
                <span className={r.breakEvenOverBest >= 0 ? 'kb-c-danger' : 'kb-c-blue'}>
                  {Math.round(Math.abs(r.breakEvenOverBest) * 100)}% {r.breakEvenOverBest >= 0 ? '많아요' : '적어요'}
                </span>
              </p>
              <p className="kb-t-caption kb-c-500 mt-1">최근 12개월 수입의 {r.breakEvenVsRecent.toFixed(2)}배</p>
            </>
          )}
        </Hero>
        <Disclaimer />
      </Section>

      <Band />

      <Section eyebrow={`${c.year}년 기준 · 실질 합계`} title="가처분소득에 퇴직금까지 더했어요">
        <div className="h-48">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={chart} margin={{ top: 20, right: 0, left: -20, bottom: 0 }}>
              <XAxis
                dataKey="name"
                tick={{ fontSize: 11, fill: C.tick }}
                interval={0}
                tickLine={false}
                axisLine={false}
              />
              <YAxis tick={{ fontSize: 11, fill: C.tick }} tickLine={false} axisLine={false} tickFormatter={(v: number) => won(v)} />
              <Bar dataKey="total" radius={[6, 6, 6, 6]} barSize={28} isAnimationActive={false}>
                {chart.map((d, i) => (
                  <Cell key={i} fill={d.total === maxTotal ? C.best : C.bar} />
                ))}
                <LabelList
                  dataKey="total"
                  position="top"
                  formatter={(v) => won(Number(v))}
                  style={{ fontSize: 11, fontWeight: 600, fill: C.label }}
                />
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </div>

        <div className="mt-3">
          {cols.map((x) => (
            <ListRow
              key={x.key}
              thumb={x.thumb}
              thumbTone={Math.round(x.row.realTotal) === maxTotal ? 'blue' : undefined}
              title={x.full}
              sub={`세금 ${won(x.row.tax)} · 4대보험 ${won(x.row.insurance)}만\u00a0원`}
              right={
                <span className={`kb-t-num-md ${Math.round(x.row.realTotal) === maxTotal ? 'kb-c-blue' : ''}`}>
                  {won(x.row.realTotal)}만 원
                </span>
              }
            />
          ))}
        </div>

        <div className="mt-2 border-t border-gray-100 pt-2">
          <Collapsible title="항목별 비교표 (만 원, 연)">
            <table className="kb-table">
              <thead>
                <tr>
                  <th />
                  {cols.map((x) => (
                    <th key={x.key}>{x.name}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {(
                  [
                    ['수입', 'revenue'],
                    ['경비', 'expense'],
                    ['4대보험', 'insurance'],
                    ['세금', 'tax'],
                    ['퇴직금', 'severance'],
                  ] as const
                ).map(([label, k]) => (
                  <tr key={k}>
                    <td>{label}</td>
                    {cols.map((x) => (
                      <td key={x.key}>{won(x.row[k])}</td>
                    ))}
                  </tr>
                ))}
                <tr className="kb-total">
                  <td>실질 합계</td>
                  {cols.map((x) => (
                    <td key={x.key} className="kb-c-blue">
                      {won(x.row.realTotal)}
                    </td>
                  ))}
                </tr>
              </tbody>
            </table>
          </Collapsible>
        </div>
        <Notice className="mt-3">
          근로자 세금은 특별소득공제와 표준세액공제 중 세금이 적은 쪽만 적용했어요(A: {r.employee.method}, B:{' '}
          {r.employeeWithSide.method}).
        </Notice>
        <Disclaimer />
      </Section>

      <Band />

      <Section eyebrow="취업 + 부업" title={extra ? '부업 건강보험료가 더 나와요' : '부업 건강보험료는 더 안 나와요'}>
        <ListRow
          thumb="B"
          thumbTone={extra ? undefined : 'blue'}
          title="부업 소득금액"
          sub={`보수 외 소득이 ${won(fixed.extraIncomeLimit.value)}만 원을 넘으면 발생해요`}
          right={
            <>
              <div className="kb-t-num-md">{won(sideIncome)}만 원</div>
              <div className={`kb-t-label mt-0.5 ${extra ? 'kb-c-danger' : 'kb-c-blue'}`}>
                추가 보험료 {extra ? '발생' : '없음'}
              </div>
            </>
          }
        />
      </Section>

      <Band />

      <Section eyebrow="입력" title="제안받은 조건을 넣어 보세요">
        <div className="mb-3">
          <Toggle<RuleYear>
            label="적용 연도"
            value={c.year}
            options={RULE_YEARS.map((y) => ({ value: y, label: `${y}년 제도` }))}
            onChange={(y) => update((st) => void (st.career.year = y))}
          />
        </div>
        <NumberField label="연봉 제안" value={c.salary} onChange={(n) => update((st) => void (st.career.salary = n))} />
        <NumberField label="부업 수입" value={c.sideRevenue} onChange={(n) => update((st) => void (st.career.sideRevenue = n))} />
        <NumberField label="부업 경비" value={c.sideExpense} onChange={(n) => update((st) => void (st.career.sideExpense = n))} />
        <NumberField label="전업 경비" value={c.fullExpense} onChange={(n) => update((st) => void (st.career.fullExpense = n))} />
        <NumberField
          label="전업 수입: 유지"
          value={c.scenarios.keep}
          onChange={(n) => update((st) => void (st.career.scenarios.keep = n))}
        />
        <NumberField
          label="전업 수입: 하락"
          value={c.scenarios.down}
          onChange={(n) => update((st) => void (st.career.scenarios.down = n))}
        />
        <NumberField
          label="전업 수입: 상승"
          value={c.scenarios.up}
          onChange={(n) => update((st) => void (st.career.scenarios.up = n))}
        />
        <NumberField label="최고 연 실적" value={c.bestRevenue} onChange={(n) => update((st) => void (st.career.bestRevenue = n))} />
        <p className="kb-t-caption kb-c-500 mt-2">금액은 모두 만 원, 1년 기준이에요.</p>
      </Section>

      <RulesFooter
        rows={[
          yearlyRow('pension', c.year),
          yearlyRow('health', c.year),
          yearlyRow('longTermCare', c.year),
          yearlyRow('employment', c.year),
          fixedRow('employeeShare'),
          fixedRow('basicDeduction'),
          fixedRow('standardCreditBiz'),
          fixedRow('standardCreditWage'),
          wageDeductionRow(),
          wageCreditRow(),
          bracketRow(),
          fixedRow('localTaxRate'),
          fixedRow('extraIncomeLimit'),
        ]}
      />
    </>
  )
}
