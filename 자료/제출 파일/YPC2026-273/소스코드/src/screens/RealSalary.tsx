import { Bar, BarChart, Cell, ReferenceLine, ResponsiveContainer, XAxis, YAxis } from 'recharts'
import { exampleMonths } from '../data/example.ts'
import { won } from '../components/format.ts'
import { Band, Collapsible, Disclaimer, Hero, NumberField, RulesFooter, Section, StatCard } from '../components/ui.tsx'
import type { Results } from '../results.ts'
import type { AppState } from '../state.ts'

const C = {
  bar: 'var(--kb-blue)',
  short: 'var(--danger)',
  mean: 'var(--kb-navy)',
  p20: 'var(--gray-500)',
  tick: 'var(--gray-500)',
}

/** '2026.01' → '2026년 1월' */
function monthName(i: number): string {
  const m = exampleMonths[i]
  if (!m) return `${i + 1}번째 달`
  const [y, mm] = m.split('.')
  return `${y}년 ${Number(mm)}월`
}

export function RealSalaryScreen({
  state,
  results,
  update,
}: {
  state: AppState
  results: Results
  update: (fn: (s: AppState) => void) => void
}) {
  const input = state.realSalary
  const { stats, p20, mean } = results.salary
  const deficitCount = results.deficits.filter(Boolean).length
  const data = input.incomes.map((v, i) => ({
    month: exampleMonths[i]?.slice(5).replace(/^0/, '') ?? `${i + 1}`,
    income: v,
    deficit: results.deficits[i],
  }))
  const short = p20.vsLiving < 0

  return (
    <>
      <Section>
        <Hero label="나쁜 달(하위 20%) 기준 내 월급" value={`월 ${won(p20.reliable)}만 원`}>
          <p className="kb-t-body-st mt-1">
            생활비 {won(input.livingCost)}만 원 대비{' '}
            <span className={short ? 'kb-c-danger' : 'kb-c-blue'}>
              {short ? `−${won(-p20.vsLiving)}만 원 부족` : `+${won(p20.vsLiving)}만 원 여유`}
            </span>
          </p>
          <p className="kb-t-caption kb-c-500 mt-1">
            평균({won(stats.mean)}만 원)으로 계산하면 월 {won(mean.reliable)}만 원
          </p>
        </Hero>
        <Disclaimer />

        <div className="kb-carousel mt-5">
          <StatCard name="월평균 수입" value={`${won(stats.mean)}만 원`} change="12개월 평균" />
          <StatCard name="중앙값" value={`${won(stats.median)}만 원`} change="가운데 달" />
          <StatCard name="하위 20%" value={`${won(stats.p20)}만 원`} change={`이보다 적은 달 ${stats.monthsBelowP20}달`} tone="danger" />
          <StatCard
            name="생활비 부족한 달"
            value={`${deficitCount}달`}
            change={deficitCount > 0 ? '12달 중' : '없어요'}
            tone={deficitCount > 0 ? 'danger' : 'blue'}
          />
        </div>
      </Section>

      <Band />

      <Section eyebrow={`최근 12개월 · ${monthName(0)}~${monthName(11)}`} title="달마다 수입이 이만큼 달라요">
        <div className="h-52">
          <ResponsiveContainer width="100%" height="100%">
            <BarChart data={data} margin={{ top: 8, right: 0, left: -24, bottom: 0 }}>
              <XAxis
                dataKey="month"
                tick={{ fontSize: 11, fill: C.tick }}
                interval={0}
                tickLine={false}
                axisLine={false}
                tickFormatter={(m: string) => `${m}월`}
              />
              <YAxis tick={{ fontSize: 11, fill: C.tick }} tickLine={false} axisLine={false} tickFormatter={(v: number) => won(v)} />
              <Bar dataKey="income" radius={[4, 4, 4, 4]} isAnimationActive={false} barSize={14}>
                {data.map((d, i) => (
                  <Cell key={i} fill={d.deficit ? C.short : C.bar} />
                ))}
              </Bar>
              <ReferenceLine y={stats.mean} stroke={C.mean} strokeDasharray="4 3" />
              <ReferenceLine y={stats.p20} stroke={C.p20} strokeDasharray="2 2" />
            </BarChart>
          </ResponsiveContainer>
        </div>
        <div className="kb-t-caption kb-c-600 mt-3 flex flex-wrap gap-x-4 gap-y-1">
          <span>
            <span className="kb-line-key" style={{ color: C.mean }} />
            평균 {won(stats.mean)}
          </span>
          <span>
            <span className="kb-line-key" style={{ color: C.p20 }} />
            하위 20% {won(stats.p20)}
          </span>
          <span>
            <span className="kb-dot" style={{ background: C.short }} />
            생활비 부족한 달
          </span>
        </div>

        <div className="kb-card-gray mt-5">
          <p className="kb-t-body-st">
            12달 중 <span className={deficitCount > 0 ? 'kb-c-danger' : 'kb-c-blue'}>{deficitCount}달</span>은 생활비가
            부족해요
          </p>
          <p className="kb-t-caption kb-c-600 mt-1">
            그 달 수입 − 적립 − 고정 경비가 생활비보다 적은 달이에요. 하위 20%({won(stats.p20)}만 원)보다 수입이 적은
            달은 {stats.monthsBelowP20}달이에요.
          </p>
        </div>
      </Section>

      <Band />

      <Section eyebrow="입력" title="내 돈 흐름을 넣어 보세요">
        <NumberField
          label="세금·보험 적립률"
          unit="%"
          value={Math.round(input.saveRate * 1000) / 10}
          step={0.1}
          onChange={(n) => update((s) => void (s.realSalary.saveRate = n / 100))}
        />
        <NumberField
          label="월 고정 경비"
          value={input.fixedCost}
          onChange={(n) => update((s) => void (s.realSalary.fixedCost = n))}
        />
        <NumberField
          label="월 생활비"
          value={input.livingCost}
          onChange={(n) => update((s) => void (s.realSalary.livingCost = n))}
        />
        <div className="mt-3 border-t border-gray-100 pt-2">
          <Collapsible title="최근 12개월 수입">
            {input.incomes.map((v, i) => (
              <NumberField
                key={i}
                label={monthName(i)}
                value={v}
                onChange={(n) => update((s) => void (s.realSalary.incomes[i] = n))}
              />
            ))}
          </Collapsible>
        </div>
      </Section>

      <RulesFooter
        rows={[]}
        emptyText="이 화면은 제도 값을 쓰지 않아요. 적립률·고정 경비·생활비는 입력한 값으로 계산해요."
      />
    </>
  )
}
