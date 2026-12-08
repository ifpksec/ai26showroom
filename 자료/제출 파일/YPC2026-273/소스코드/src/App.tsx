import { useMemo, useRef, useState, type ComponentType } from 'react'
import { computeAll } from './results.ts'
import { exampleState, type AppState } from './state.ts'
import { RealSalaryScreen } from './screens/RealSalary.tsx'
import { SetAsideScreen } from './screens/SetAside.tsx'
import { JobCompareScreen } from './screens/JobCompare.tsx'
import { AICheckScreen } from './screens/AICheck.tsx'
import { IconBag, IconCheckSearch, IconRefresh, IconSave, IconWallet, StatusIcons } from './components/icons.tsx'

const TABS: readonly { id: string; label: string; title: string; Icon: ComponentType<{ filled?: boolean }> }[] = [
  { id: 'salary', label: '진짜 월급', title: '내 진짜 월급', Icon: IconWallet },
  { id: 'aside', label: '떼어 둘 돈', title: '떼어 둘 돈', Icon: IconSave },
  { id: 'job', label: '취업 비교', title: '취업 vs 프리랜서', Icon: IconBag },
  { id: 'ai', label: 'AI 검산', title: 'AI 답 검산', Icon: IconCheckSearch },
]
type TabId = 'salary' | 'aside' | 'job' | 'ai'

export default function App() {
  // 입력값은 메모리에만 둔다(서버·localStorage 저장 없음).
  const [state, setState] = useState<AppState>(exampleState)
  // 주소 끝 #aside 등으로 탭을 바로 열 수 있게 한다(화면 캡처·링크 공유용, 저장 아님).
  const [tab, setTabState] = useState<TabId>(() => {
    const h = window.location.hash.slice(1)
    return TABS.some((t) => t.id === h) ? (h as TabId) : 'salary'
  })
  const scrollRef = useRef<HTMLElement>(null)
  const setTab = (id: TabId) => {
    setTabState(id)
    window.history.replaceState(null, '', `#${id}`)
    scrollRef.current?.scrollTo(0, 0)
  }
  const results = useMemo(() => computeAll(state), [state])
  const update = (fn: (s: AppState) => void) =>
    setState((prev) => {
      const next = structuredClone(prev)
      fn(next)
      return next
    })
  const current = TABS.find((t) => t.id === tab)!

  return (
    <div className="kb-stage">
      <div className="kb-phone">
        <div className="kb-statusbar" aria-hidden="true">
          <span>16:40</span>
          <StatusIcons />
        </div>

        <header className="kb-header">
          <h1 className="kb-t-h1">{current.title}</h1>
          <button
            type="button"
            className="kb-icon-btn kb-press kb-t-label"
            onClick={() => setState(exampleState())}
            aria-label="김하늘님 예시 데이터로 되돌리기"
          >
            <IconRefresh size={18} />
            예시로
          </button>
        </header>

        <main className="kb-scroll" ref={scrollRef}>
          {tab === 'salary' && <RealSalaryScreen state={state} results={results} update={update} />}
          {tab === 'aside' && <SetAsideScreen state={state} results={results} update={update} />}
          {tab === 'job' && <JobCompareScreen state={state} results={results} update={update} />}
          {tab === 'ai' && <AICheckScreen state={state} results={results} />}
        </main>

        <nav className="kb-nav" aria-label="화면 이동">
          {TABS.map((t) => {
            const active = tab === t.id
            return (
              <button
                key={t.id}
                type="button"
                className="kb-nav-item"
                onClick={() => setTab(t.id as TabId)}
                aria-current={active ? 'page' : undefined}
              >
                <t.Icon filled={active} />
                <span>{t.label}</span>
              </button>
            )
          })}
        </nav>
        <div className="kb-home" aria-hidden="true" />
      </div>
    </div>
  )
}
