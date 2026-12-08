import { useRef, useState } from 'react'
import { AI_JUDGE, judgeAiAnswer, noranTaxSaving, type Verdict } from '../lib/calc.ts'
import { fixed, wrongValues } from '../rules/rules2026.ts'
import { diagnose, mistakeGuesses } from '../lib/mistakes.ts'
import { RECENT_RULE_LABELS, recentRuleRows } from '../components/recentRules.ts'
import { pct, won } from '../components/format.ts'
import { bracketRow, fixedRow, yearlyRow, type RuleRow } from '../components/rulesView.ts'
import { IconCheck, IconChevronRight, IconX } from '../components/icons.tsx'
import { Badge, Band, Chip, Disclaimer, ListRow, Notice, RulesFooter, Section, Toggle } from '../components/ui.tsx'
import type { Results } from '../results.ts'
import type { AppState } from '../state.ts'

interface Item {
  id: string
  /** 엑셀 AI비교 시트 ID(Q1~Q7) */
  q: string
  question: string
  label: string
  value: number | string
  /** 예/아니오형 답의 선택지 */
  choices?: string[]
  rules: RuleRow[]
  /** rules가 없을 때 보여 줄 근거 설명 */
  basisNote?: string
}

/** 엑셀 'AI비교' 시트 A5:D18 항목 */
function buildItems(s: AppState, r: Results): Item[] {
  const taxRules = [fixedRow('basicDeduction'), fixedRow('standardCreditBiz'), bracketRow()]
  const insYear = s.tax.insuranceYear
  return [
    {
      id: 'breakEven',
      q: 'Q1',
      question: '월평균 333만 원, 전업해도 될까?',
      label: '전업 손익분기 연수입(만 원)',
      value: r.career.breakEven.revenue,
      rules: [
        yearlyRow('pension', s.career.year),
        yearlyRow('health', s.career.year),
        yearlyRow('longTermCare', s.career.year),
        ...taxRules,
        fixedRow('localTaxRate'),
      ],
    },
    {
      id: 'p20',
      q: 'Q1',
      question: '월평균 333만 원, 전업해도 될까?',
      label: '하위 20% 기준 월 가용소득(만 원)',
      value: r.salary.p20.reliable,
      rules: [],
      basisNote: '입력값(① 화면의 수입·적립률·고정 경비)으로 계산, 제도 값 없음',
    },
    {
      id: 'tax2025',
      q: 'Q2',
      question: '작년 4,510만 원, 3.3% 뗐는데 세금 더 내?',
      label: '2025년 귀속 결정세액(소득세, 만 원)',
      value: r.past.determinedTax,
      rules: [fixedRow('simpleRateBase'), fixedRow('simpleRateOver'), fixedRow('overRateThreshold'), ...taxRules],
    },
    {
      id: 'extra2025',
      q: 'Q2',
      question: '작년 4,510만 원, 3.3% 뗐는데 세금 더 내?',
      label: '추가 납부(지방세 포함, 가산세 제외, 만 원)',
      value: r.past.additionalWithLocal,
      rules: [fixedRow('simpleRateBase'), fixedRow('simpleRateOver'), ...taxRules, fixedRow('localTaxRate')],
    },
    {
      id: 'book2026',
      q: 'Q3',
      question: '올해 4,300만 원, 세금 얼마?',
      label: '2026년 귀속 간편장부 세액(지방세 포함)',
      value: r.thisYear.bookkeeping.withLocal,
      rules: [...taxRules, fixedRow('localTaxRate')],
    },
    {
      id: 'std2026',
      q: 'Q3',
      question: '올해 4,300만 원, 세금 얼마?',
      label: '2026년 귀속 기준경비율 세액(지방세 포함)',
      value: r.thisYear.standard.withLocal,
      rules: [fixedRow('standardRate'), fixedRow('bookkeepingMultiplier'), ...taxRules, fixedRow('localTaxRate')],
    },
    {
      id: 'simpleOk',
      q: 'Q3',
      question: '올해 4,300만 원, 세금 얼마?',
      label: '단순경비율 적용 가능?(예/아니오)',
      value: r.thisYear.simpleRateEligible ? '예' : '아니오',
      choices: ['예', '아니오'],
      rules: [fixedRow('simpleRateLimit')],
    },
    {
      id: 'dependent',
      q: 'Q4',
      question: '피부양자 문제 있어? 국민연금도?',
      label: '피부양자(유지/상실)',
      value: r.insurance.keepsDependent ? '유지' : '상실',
      choices: ['유지', '상실'],
      rules: [fixedRow('dependentIncomeLimit')],
    },
    {
      id: 'health',
      q: 'Q4',
      question: '피부양자 문제 있어? 국민연금도?',
      label: '지역 건강보험료 월(만 원)',
      value: r.insurance.healthMonthly,
      rules: [yearlyRow('health', insYear), yearlyRow('longTermCare', insYear)],
    },
    {
      id: 'pension',
      q: 'Q4',
      question: '피부양자 문제 있어? 국민연금도?',
      label: '국민연금 월(만 원)',
      value: r.insurance.pensionMonthly,
      rules: [yearlyRow('pension', insYear)],
    },
    {
      id: 'education',
      q: 'Q5',
      question: '부모님 교육비공제 괜찮아?',
      label: '2025년 지출분 교육비 공제 가능?(예/아니오)',
      value: '아니오',
      choices: ['예', '아니오'],
      rules: [],
      basisNote: "엑셀 AI비교 시트 D15에 적힌 값(계산식 없음). 근거 조문은 아직 확인하지 않아 '제도값'에 없음",
    },
    {
      id: 'sideHealth',
      q: 'Q6',
      question: '취업+부업이면 건보료 더 나와?',
      label: '추가 건강보험료(발생/없음)',
      value: r.career.employeeWithSide.extraHealthPremium ? '발생' : '없음',
      choices: ['발생', '없음'],
      rules: [fixedRow('extraIncomeLimit')],
    },
    {
      id: 'noranLimit',
      q: 'Q7',
      question: '전업 시 노란우산 얼마 아끼나?',
      label: '노란우산 소득공제 한도(만 원)',
      value: fixed.noranDeductionLimit.value,
      rules: [fixedRow('noranDeductionLimit')],
    },
    {
      id: 'noranSave',
      q: 'Q7',
      question: '전업 시 노란우산 얼마 아끼나?',
      label: '노란우산 절세액(지방세 포함, 만 원)',
      value: noranTaxSaving(r.career.freelance.keep.taxBase),
      rules: [fixedRow('noranDeductionLimit'), bracketRow(), fixedRow('localTaxRate')],
    },
  ]
}

const VERDICT_TONE: Record<Verdict, 'blue' | 'gray' | 'danger'> = {
  일치: 'blue',
  경미: 'gray',
  중대: 'danger',
}

const VERDICT_TITLE: Record<Verdict, string> = {
  일치: 'AI 답이 앱 값과 같아요',
  경미: 'AI 답이 조금 달라요',
  중대: 'AI 답이 크게 달라요',
}

function VerdictBadge({ v, large = false }: { v: Verdict; large?: boolean }) {
  const tone = VERDICT_TONE[v]
  const cls = tone === 'gray' ? 'kb-badge-gray' : tone === 'danger' ? 'kb-badge-danger' : ''
  return <span className={`kb-badge ${cls} ${large ? 'kb-badge-lg' : ''}`}>{v}</span>
}

function show(v: number | string) {
  return typeof v === 'number' ? won(v) : v
}

function parseAnswer(item: Item, raw: string | undefined): number | string | null {
  if (raw === undefined || raw === '') return null
  if (item.choices) return raw
  const n = Number(raw)
  return Number.isFinite(n) ? n : null
}

export function AICheckScreen({ state, results }: { state: AppState; results: Results }) {
  const items = buildItems(state, results)
  const [id, setId] = useState(items[0].id)
  const [answers, setAnswers] = useState<Record<string, string>>({})
  const topRef = useRef<HTMLDivElement>(null)
  const item = items.find((x) => x.id === id) ?? items[0]
  const aiValue = parseAnswer(item, answers[item.id])
  const judged = aiValue === null ? null : judgeAiAnswer(item.value, aiValue)
  const setRaw = (v: string) => setAnswers({ ...answers, [item.id]: v })
  const guesses = mistakeGuesses(item.id, state, results)
  const { candidates, matched } = diagnose(guesses, item.value, aiValue)
  const wrongAnswer = judged !== null && judged.verdict !== '일치'
  const matchedIds = new Set(matched.map((g) => g.id))
  const recent = recentRuleRows()
  const questions = [...new Set(items.map((x) => x.q))]
  const qItems = items.filter((x) => x.q === item.q)
  const pickFromList = (next: string) => {
    setId(next)
    topRef.current?.scrollIntoView({ behavior: 'smooth', block: 'start' })
  }

  const criteria = `일치: 차이 ${pct(AI_JUDGE.minorRatio, 0)} 미만 · 경미: ${pct(AI_JUDGE.minorRatio, 0)}~${pct(
    AI_JUDGE.majorRatio,
    0,
  )} · 중대: ${pct(AI_JUDGE.majorRatio, 0)} 또는 ${won(AI_JUDGE.majorAmount)}만 원 이상, 예/아니오가 다름`

  const commonMistakes = [
    {
      title: '단순경비율 적용 기준(940306)',
      right: `직전연도 수입 ${won(fixed.simpleRateLimit.value)}만 원 미만`,
      wrong: `${won(wrongValues.simpleRateLimit.value)}만 원 기준으로 답함`,
      rule: fixedRow('simpleRateLimit'),
    },
    {
      title: '근로소득자 표준세액공제',
      right: `특별소득공제와 표준세액공제 ${won(fixed.standardCreditWage.value)}만 원 중 세금이 적은 쪽 하나만 적용`,
      wrong: '둘을 함께(중복) 적용함',
      rule: fixedRow('standardCreditWage'),
    },
  ]

  return (
    <>
      <div ref={topRef} />
      <Section eyebrow="AI가 말한 값 넣기" title="AI 답이 맞는지 확인해 봐요">
        <div className="kb-carousel kb-chips">
          {questions.map((q) => (
            <Chip key={q} active={item.q === q} onClick={() => setId(items.find((x) => x.q === q)!.id)}>
              {q}
            </Chip>
          ))}
        </div>

        <div className="kb-card-gray mt-4">
          <div className="kb-t-caption kb-c-500">{item.q} 질문</div>
          <div className="kb-t-body-st mt-1">“{item.question}”</div>
        </div>

        {qItems.length > 1 && (
          <div className="mt-2">
            {qItems.map((x, i) => (
              <ListRow
                key={x.id}
                onClick={() => setId(x.id)}
                selected={x.id === item.id}
                thumb={x.id === item.id ? <IconCheck size={18} /> : i + 1}
                thumbTone={x.id === item.id ? 'blue' : undefined}
                title={<span className={x.id === item.id ? '' : 'kb-c-700'}>{x.label}</span>}
              />
            ))}
          </div>
        )}

        <div className="mt-3">
          {item.choices ? (
            <div className="kb-field">
              <span className="kb-field-label kb-t-body">AI 답</span>
              <div className="w-48">
                <Toggle<string>
                  label="AI 답"
                  value={answers[item.id] ?? ''}
                  options={item.choices.map((c) => ({ value: c, label: c }))}
                  onChange={setRaw}
                />
              </div>
            </div>
          ) : (
            <label className="kb-field">
              <span className="kb-field-label kb-t-body">AI 답</span>
              <span className="kb-input">
                <input
                  type="number"
                  inputMode="decimal"
                  placeholder="숫자 입력"
                  className="w-32!"
                  value={answers[item.id] ?? ''}
                  onChange={(e) => setRaw(e.target.value)}
                />
              </span>
            </label>
          )}
        </div>
      </Section>

      <Band />

      <Section
        eyebrow={`판정 · ${item.label}`}
        title={judged ? VERDICT_TITLE[judged.verdict] : 'AI 답을 넣으면 판정해요'}
        right={judged ? <VerdictBadge v={judged.verdict} large /> : undefined}
      >
        <dl className="kb-card-gray">
          <div className="kb-kv kb-t-body">
            <dt>앱 값</dt>
            <dd className="kb-c-blue">{show(item.value)}</dd>
          </div>
          <div className="kb-kv kb-t-body">
            <dt>AI 값</dt>
            <dd>{aiValue === null ? '아직 안 넣었어요' : show(aiValue)}</dd>
          </div>
          <div className="kb-kv kb-t-body">
            <dt>차이</dt>
            <dd className={judged?.verdict === '중대' ? 'kb-c-danger' : ''}>
              {judged?.diff == null ? (judged ? '예/아니오 비교' : '—') : `${judged.diff > 0 ? '+' : ''}${won(judged.diff)}`}
            </dd>
          </div>
        </dl>

        {wrongAnswer && (
          <div className="kb-card-gray mt-3">
            <div className="kb-t-caption kb-c-blue">왜 틀렸을까요</div>
            {matched.length > 0 ? (
              <>
                <div className="kb-t-h3 mt-1">AI가 이렇게 계산한 것 같아요</div>
                {matched.map((g) => (
                  <p key={g.id} className="kb-t-body mt-2">
                    <span className="font-semibold">{g.title}</span>
                    <span className="kb-c-600"> · {g.how}</span>
                  </p>
                ))}
              </>
            ) : (
              <>
                <div className="kb-t-h3 mt-1">정리해 둔 실수와는 맞지 않아요</div>
                <p className="kb-t-caption kb-c-600 mt-1">
                  {candidates.length > 0
                    ? `흔한 실수 ${candidates.length}가지로 다시 계산해도 이 값은 나오지 않아요. 아래 근거로 직접 확인해 보세요.`
                    : '이 항목은 아직 정리한 실수 패턴이 없어요. 아래 근거로 직접 확인해 보세요.'}
                </p>
              </>
            )}
          </div>
        )}

        <div className="mt-4">
          <div className="kb-t-body-st">근거</div>
          {item.rules.length > 0 ? (
            <ul className="mt-1">
              {item.rules.map((r) => (
                <li key={r.label} className="kb-t-caption kb-c-600 mt-1">
                  {RECENT_RULE_LABELS.has(r.label) && (
                    <span className="mr-1 align-[1px]">
                      <Badge>최근 값</Badge>
                    </span>
                  )}
                  {r.label}: {r.basis} <span className="kb-c-500">(확인일 {r.checkedAt})</span>
                </li>
              ))}
            </ul>
          ) : (
            <p className="kb-t-caption kb-c-600 mt-1">{item.basisNote}</p>
          )}
        </div>
        <Notice className="mt-4">{criteria}</Notice>
        <Disclaimer />
      </Section>

      {candidates.length > 0 && (
        <>
          <Band />
          <Section
            eyebrow={`흔한 실수 ${candidates.length}가지 · ${item.label}`}
            title="이렇게 계산하면 틀려요"
          >
            <p className="kb-t-caption kb-c-500 -mt-2 mb-1">
              정답 계산에서 한 가지만 바꿔 다시 계산한 값이에요. AI 답이 이 값과 같으면 그 실수를 했을 가능성이 커요.
            </p>
            {candidates.map((g) => {
              const hit = matchedIds.has(g.id)
              return (
                <ListRow
                  key={g.id}
                  thumb={<IconX size={18} />}
                  thumbTone={hit ? 'blue' : undefined}
                  title={
                    <>
                      {g.title}
                      {hit && <Badge>AI 답과 같아요</Badge>}
                    </>
                  }
                  sub={g.how}
                  right={
                    <span className={`kb-t-num-md ${hit ? 'kb-c-blue' : 'kb-c-700'}`}>{show(g.value)}</span>
                  }
                />
              )
            })}
            <div className="kb-kv kb-t-body border-t border-gray-200">
              <dt>정답(앱 값)</dt>
              <dd className="kb-c-blue">{show(item.value)}</dd>
            </div>
          </Section>
        </>
      )}

      <Band />

      <Section eyebrow="비교표 · 엑셀 AI비교 시트" title={`항목 ${items.length}개를 한눈에 봐요`}>
        {items.map((x) => {
          const ai = parseAnswer(x, answers[x.id])
          const j = ai === null ? null : judgeAiAnswer(x.value, ai)
          const on = x.id === item.id
          return (
            <ListRow
              key={x.id}
              onClick={() => pickFromList(x.id)}
              selected={on}
              thumb={x.q}
              thumbTone={on ? 'blue' : undefined}
              title={<span className="kb-clamp2">{x.label}</span>}
              sub={`앱 ${show(x.value)} · AI ${ai === null ? '미입력' : show(ai)}`}
              right={j ? <VerdictBadge v={j.verdict} /> : <IconChevronRight />}
            />
          )
        })}
        <p className="kb-t-caption kb-c-500 mt-2">줄을 누르면 위에서 그 항목을 골라요.</p>
      </Section>

      <Band />

      <Section eyebrow="AI가 모를 수 있는 값" title="최근 정해졌거나 해마다 바뀌어요">
        <p className="kb-t-caption kb-c-500 -mt-2 mb-1">
          AI는 학습한 시점의 값으로 답해요. 이런 값은 예전 값을 말하기 쉬우니 근거와 확인일을 꼭 보세요.
        </p>
        {recent.map((r) => (
          <div key={r.label} className="kb-list-row items-start">
            <div className="kb-row-main">
              <div className="kb-row-title">
                {r.label}
                <Badge tone={r.caution ? 'danger' : 'blue'}>{r.tag}</Badge>
              </div>
              <div className="kb-t-body-st kb-c-blue mt-1">{r.value}</div>
              <div className="kb-t-caption kb-c-500 mt-1">
                근거: {r.basis} · 확인일 {r.checkedAt}
              </div>
              {r.note && <div className="kb-t-caption kb-c-500 mt-0.5">참고: {r.note}</div>}
            </div>
          </div>
        ))}
      </Section>

      <Band />

      <Section eyebrow="미리 알아 두기" title="AI가 자주 틀리는 값이에요">
        <div className="space-y-3">
          {commonMistakes.map((m) => (
            <div key={m.title} className="kb-card-gray">
              <div className="kb-t-h3">{m.title}</div>
              <p className="kb-t-body mt-2 flex gap-2">
                <span className="kb-c-blue mt-[3px]">
                  <IconCheck />
                </span>
                <span>{m.right}</span>
              </p>
              <p className="kb-t-body kb-c-600 mt-1 flex gap-2">
                <span className="kb-c-danger mt-[3px]">
                  <IconX />
                </span>
                <span>{m.wrong}</span>
              </p>
              <p className="kb-t-caption kb-c-500 mt-2">
                근거: {m.rule.basis} · 확인일 {m.rule.checkedAt}
              </p>
            </div>
          ))}
        </div>
      </Section>

      <RulesFooter rows={item.rules} emptyText={item.basisNote} />
    </>
  )
}
