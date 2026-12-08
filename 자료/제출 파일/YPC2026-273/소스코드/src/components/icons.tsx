/**
 * 인라인 SVG 아이콘. 24 그리드, 선 1.8. 활성 탭은 filled로 면 형태를 쓴다.
 */
import type { ReactNode } from 'react'

function Svg({ size = 24, children }: { size?: number; children: ReactNode }) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 24 24"
      fill="none"
      stroke="currentColor"
      strokeWidth="1.8"
      strokeLinecap="round"
      strokeLinejoin="round"
      aria-hidden="true"
    >
      {children}
    </svg>
  )
}

const knock = 'var(--white)'

/** ① 내 진짜 월급 — 지갑 */
export function IconWallet({ filled = false, size }: { filled?: boolean; size?: number }) {
  return (
    <Svg size={size}>
      <path d="M6 6.2 15.6 3.6a1.2 1.2 0 0 1 1.5 1.1V6" />
      <rect x="3" y="6" width="18" height="14" rx="3" fill={filled ? 'currentColor' : 'none'} />
      <path
        d="M21 10.5h-4a2.5 2.5 0 0 0 0 5h4"
        stroke={filled ? knock : 'currentColor'}
        fill={filled ? 'currentColor' : 'none'}
      />
      <circle cx="17" cy="13" r="0.6" fill={filled ? knock : 'currentColor'} stroke="none" />
    </Svg>
  )
}

/** ② 떼어 둘 돈 — 동전이 들어가는 저금함 */
export function IconSave({ filled = false, size }: { filled?: boolean; size?: number }) {
  return (
    <Svg size={size}>
      <circle cx="12" cy="5" r="2.6" fill={filled ? 'currentColor' : 'none'} />
      <rect x="3.5" y="9.5" width="17" height="11" rx="3" fill={filled ? 'currentColor' : 'none'} />
      <path d="M9.5 13.5h5" stroke={filled ? knock : 'currentColor'} />
    </Svg>
  )
}

/** ③ 취업 vs 프리랜서 — 가방 */
export function IconBag({ filled = false, size }: { filled?: boolean; size?: number }) {
  return (
    <Svg size={size}>
      <path d="M9 7V5.6A1.6 1.6 0 0 1 10.6 4h2.8A1.6 1.6 0 0 1 15 5.6V7" />
      <rect x="3" y="7" width="18" height="13" rx="3" fill={filled ? 'currentColor' : 'none'} />
      <path d="M3 12.5h18" stroke={filled ? knock : 'currentColor'} />
      <path d="M11 12.5h2v1.6h-2z" stroke={filled ? knock : 'currentColor'} />
    </Svg>
  )
}

/** ④ AI 답 검산 — 돋보기 안의 체크 */
export function IconCheckSearch({ filled = false, size }: { filled?: boolean; size?: number }) {
  return (
    <Svg size={size}>
      <circle cx="10.5" cy="10.5" r="7" fill={filled ? 'currentColor' : 'none'} />
      <path d="m15.8 15.8 4.7 4.7" />
      <path d="m7.6 10.6 2 2 3.6-3.7" stroke={filled ? knock : 'currentColor'} />
    </Svg>
  )
}

export function IconRefresh({ size = 20 }: { size?: number }) {
  return (
    <Svg size={size}>
      <path d="M20 11.5A8 8 0 1 1 17.4 6" />
      <path d="M20 4v4.5h-4.5" />
    </Svg>
  )
}

export function IconChevronRight({ size = 20 }: { size?: number }) {
  return (
    <Svg size={size}>
      <path d="m9 5 7 7-7 7" />
    </Svg>
  )
}

export function IconChevronDown({ size = 20 }: { size?: number }) {
  return (
    <Svg size={size}>
      <path d="m5 9 7 7 7-7" />
    </Svg>
  )
}

export function IconInfo({ size = 16 }: { size?: number }) {
  return (
    <Svg size={size}>
      <circle cx="12" cy="12" r="9" />
      <path d="M12 11v5" />
      <circle cx="12" cy="7.8" r="0.4" fill="currentColor" />
    </Svg>
  )
}

export function IconCheck({ size = 16 }: { size?: number }) {
  return (
    <Svg size={size}>
      <path d="m5 12.5 4.5 4.5L19 7.5" />
    </Svg>
  )
}

export function IconX({ size = 16 }: { size?: number }) {
  return (
    <Svg size={size}>
      <path d="M6 6l12 12M18 6 6 18" />
    </Svg>
  )
}

/** 신고 방식 썸네일용 */
export function IconDoc({ size = 20 }: { size?: number }) {
  return (
    <Svg size={size}>
      <path d="M6 3h8l4 4v14H6z" />
      <path d="M14 3v4h4M9 12h6M9 16h4" />
    </Svg>
  )
}

export function IconRuler({ size = 20 }: { size?: number }) {
  return (
    <Svg size={size}>
      <rect x="3" y="8" width="18" height="8" rx="2" />
      <path d="M7 8v3M11 8v4M15 8v3M19 8v3" />
    </Svg>
  )
}

export function IconBook({ size = 20 }: { size?: number }) {
  return (
    <Svg size={size}>
      <path d="M4 5.5A1.5 1.5 0 0 1 5.5 4H19v14H5.5A1.5 1.5 0 0 0 4 19.5z" />
      <path d="M4 19.5A1.5 1.5 0 0 0 5.5 21H19M8 8h7" />
    </Svg>
  )
}

export function IconShield({ size = 20 }: { size?: number }) {
  return (
    <Svg size={size}>
      <path d="M12 3 5 6v5c0 4.5 3 8.3 7 10 4-1.7 7-5.5 7-10V6z" />
      <path d="m9 12 2 2 4-4" />
    </Svg>
  )
}

/** 상태바 */
export function StatusIcons() {
  return (
    <span className="flex items-center gap-1.5" aria-hidden="true">
      <svg width="18" height="12" viewBox="0 0 18 12" fill="currentColor">
        <rect x="0" y="8" width="3" height="4" rx="1" />
        <rect x="5" y="5.5" width="3" height="6.5" rx="1" />
        <rect x="10" y="3" width="3" height="9" rx="1" />
        <rect x="15" y="0" width="3" height="12" rx="1" />
      </svg>
      <svg width="16" height="12" viewBox="0 0 16 12" fill="none" stroke="currentColor" strokeWidth="1.8" strokeLinecap="round">
        <path d="M1.5 4.5a9.5 9.5 0 0 1 13 0M4 7.3a6 6 0 0 1 8 0" />
        <circle cx="8" cy="10.2" r="1" fill="currentColor" stroke="none" />
      </svg>
      <svg width="26" height="12" viewBox="0 0 26 12" fill="none">
        <rect x="0.5" y="0.5" width="22" height="11" rx="3.5" stroke="currentColor" opacity="0.4" />
        <rect x="2.5" y="2.5" width="16" height="7" rx="2" fill="currentColor" />
        <path d="M24 4v4" stroke="currentColor" strokeWidth="1.5" strokeLinecap="round" opacity="0.4" />
      </svg>
    </span>
  )
}
