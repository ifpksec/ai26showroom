import { useState, type ReactNode } from 'react'
import { IconChevronDown, IconInfo } from './icons.tsx'
import type { RuleRow } from './rulesView.ts'

export const DISCLAIMER = '추정치, 신고 전 세무사·공단 확인'

/** 계산 결과 바로 아래에 붙이는 확인 문구 */
export function Disclaimer({ className = 'mt-3' }: { className?: string }) {
  return (
    <p className={`kb-t-caption kb-c-500 flex items-center gap-1 ${className}`}>
      <IconInfo size={14} />
      {DISCLAIMER}
    </p>
  )
}

/** 섹션 사이 회색 가로띠 */
export function Band() {
  return <div className="kb-band" aria-hidden="true" />
}

/** 두 줄 헤드라인(파란 작은 라벨 + 큰 검정 제목)으로 여는 섹션 */
export function Section({
  eyebrow,
  title,
  right,
  children,
  id,
}: {
  eyebrow?: ReactNode
  title?: ReactNode
  right?: ReactNode
  children: ReactNode
  id?: string
}) {
  return (
    <section className="kb-section" id={id}>
      {(eyebrow || title) && (
        <div className="kb-head">
          <div>
            {eyebrow && <span className="kb-eyebrow kb-t-caption">{eyebrow}</span>}
            {title && <h2 className="kb-t-h2">{title}</h2>}
          </div>
          {right}
        </div>
      )}
      {children}
    </section>
  )
}

/** 화면의 주역 숫자: 소제목 → 큰 숫자 → 변화 한 줄 */
export function Hero({ label, value, children }: { label: ReactNode; value: ReactNode; children?: ReactNode }) {
  return (
    <div>
      <div className="kb-t-body-st kb-c-700">{label}</div>
      <div className="kb-t-display mt-1">{value}</div>
      {children}
    </div>
  )
}

export function Card({ children, className = '' }: { children: ReactNode; className?: string }) {
  return <div className={`kb-card ${className}`}>{children}</div>
}

/** 연한 회색 안내 박스 */
export function Notice({ children, className = '' }: { children: ReactNode; className?: string }) {
  return (
    <div className={`kb-notice kb-t-caption ${className}`}>
      <IconInfo size={16} />
      <div>{children}</div>
    </div>
  )
}

/** 가로 꽉 차는 그라데이션 배너(화면당 하나) */
export function Promo({ label, title, children }: { label: ReactNode; title: ReactNode; children?: ReactNode }) {
  return (
    <div className="kb-promo">
      <div className="kb-promo-sub kb-t-caption">{label}</div>
      <div className="kb-t-display mt-1">{title}</div>
      {children && <div className="kb-promo-sub kb-t-caption relative z-[1] mt-2 max-w-[220px]">{children}</div>}
      <span className="kb-coin kb-coin-back" aria-hidden="true">
        <i />
      </span>
      <span className="kb-coin" aria-hidden="true">
        <i />
      </span>
    </div>
  )
}

export function Badge({ tone = 'blue', children }: { tone?: 'blue' | 'gray' | 'danger'; children: ReactNode }) {
  const cls = tone === 'gray' ? 'kb-badge-gray' : tone === 'danger' ? 'kb-badge-danger' : ''
  return <span className={`kb-badge ${cls}`}>{children}</span>
}

/** 리스트 로우: 40px 원형 썸네일 · 제목+보조 · 오른쪽 숫자 또는 화살표 */
export function ListRow({
  thumb,
  thumbTone,
  title,
  sub,
  right,
  onClick,
  selected,
  muted,
}: {
  thumb: ReactNode
  thumbTone?: 'blue'
  title: ReactNode
  sub?: ReactNode
  right?: ReactNode
  onClick?: () => void
  selected?: boolean
  muted?: boolean
}) {
  const inner = (
    <>
      <span className={`kb-thumb ${thumbTone === 'blue' ? 'kb-thumb-blue' : ''}`}>{thumb}</span>
      <span className="kb-row-main">
        <span className={`kb-row-title ${muted ? 'kb-c-500' : ''}`}>{title}</span>
        {sub && <span className="kb-row-sub kb-t-caption block">{sub}</span>}
      </span>
      {right && <span className="kb-row-right">{right}</span>}
    </>
  )
  if (onClick) {
    return (
      <button type="button" className="kb-list-row kb-press" onClick={onClick} aria-current={selected || undefined}>
        {inner}
      </button>
    )
  }
  return <div className="kb-list-row">{inner}</div>
}

/** 지표 카드(가로 캐러셀용) */
export function StatCard({ name, value, change, tone }: { name: string; value: ReactNode; change?: ReactNode; tone?: 'danger' | 'blue' }) {
  return (
    <div className="kb-stat">
      <div className="kb-stat-name">{name}</div>
      <div className="kb-stat-value">{value}</div>
      {change && (
        <div className={`kb-stat-change ${tone === 'danger' ? 'kb-c-danger' : tone === 'blue' ? 'kb-c-blue' : 'kb-c-500'}`}>
          {change}
        </div>
      )}
    </div>
  )
}

export function Chip({ active, onClick, children }: { active: boolean; onClick: () => void; children: ReactNode }) {
  return (
    <button type="button" className="kb-chip kb-press" aria-pressed={active} onClick={onClick}>
      {children}
    </button>
  )
}

/** 알약형 토글(둘 중 하나 고르기) */
export function Toggle<T extends string | number>({
  value,
  options,
  onChange,
  label,
}: {
  value: T
  options: { value: T; label: string }[]
  onChange: (v: T) => void
  label: string
}) {
  return (
    <div className="kb-toggle" role="group" aria-label={label}>
      {options.map((o) => (
        <button key={String(o.value)} type="button" aria-pressed={o.value === value} onClick={() => onChange(o.value)}>
          {o.label}
        </button>
      ))}
    </div>
  )
}

export function Collapsible({
  title,
  defaultOpen = false,
  children,
}: {
  title: string
  defaultOpen?: boolean
  children: ReactNode
}) {
  const [open, setOpen] = useState(defaultOpen)
  return (
    <div>
      <button type="button" className="kb-collapse-head kb-press" onClick={() => setOpen(!open)} aria-expanded={open}>
        <span className="kb-t-h3">{title}</span>
        <IconChevronDown size={20} />
      </button>
      {open && <div className="mt-1">{children}</div>}
    </div>
  )
}

export function NumberField({
  label,
  value,
  onChange,
  unit = '만 원',
  step = 1,
}: {
  label: string
  value: number
  onChange: (v: number) => void
  unit?: string
  step?: number
}) {
  return (
    <label className="kb-field">
      <span className="kb-field-label kb-t-body">{label}</span>
      <span className="kb-input">
        <input
          type="number"
          inputMode="decimal"
          step={step}
          value={Number.isFinite(value) ? value : ''}
          onChange={(e) => onChange(e.target.value === '' ? 0 : Number(e.target.value))}
        />
        <span className="kb-input-unit">{unit}</span>
      </span>
    </label>
  )
}

export function SelectField<T extends string | number>({
  label,
  value,
  options,
  onChange,
}: {
  label: string
  value: T
  options: { value: T; label: string }[]
  onChange: (v: T) => void
}) {
  return (
    <label className="kb-field">
      <span className="kb-field-label kb-t-body">{label}</span>
      <span className="kb-input">
        <select
          value={String(value)}
          onChange={(e) => {
            const hit = options.find((o) => String(o.value) === e.target.value)
            if (hit) onChange(hit.value)
          }}
        >
          {options.map((o) => (
            <option key={String(o.value)} value={String(o.value)}>
              {o.label}
            </option>
          ))}
        </select>
        <IconChevronDown size={16} />
      </span>
    </label>
  )
}

/** 화면 아래 '적용한 제도 값' 펼침 메뉴 + 확인 문구 */
export function RulesFooter({ rows, emptyText }: { rows: RuleRow[]; emptyText?: string }) {
  return (
    <>
      <Band />
      <Section eyebrow="근거와 확인일" title="계산에 쓴 제도 값이에요">
        <Collapsible title={rows.length > 0 ? `적용한 제도 값 ${rows.length}개` : '적용한 제도 값'}>
          {rows.length === 0 ? (
            <p className="kb-t-body kb-c-600 py-2">{emptyText}</p>
          ) : (
            <ul>
              {rows.map((r) => (
                <li key={r.label} className="border-t border-gray-100 py-4 first:border-t-0">
                  <div className="kb-t-body-st">{r.label}</div>
                  <div className="kb-t-body kb-c-blue mt-1">{r.value}</div>
                  <div className="kb-t-caption kb-c-500 mt-1">
                    근거: {r.basis} · 확인일 {r.checkedAt}
                  </div>
                  {r.note && <div className="kb-t-caption kb-c-500 mt-1">참고: {r.note}</div>}
                </li>
              ))}
            </ul>
          )}
        </Collapsible>
        <Notice className="mt-4">
          이 앱의 모든 결과는 {DISCLAIMER}이 필요해요. 믿고쓰는돈은 입력값을 저장하거나 전송하지 않아요.
        </Notice>
      </Section>
    </>
  )
}
