/** 화면 표시용 서식(계산 아님). 금액 단위는 만 원. */

/** 100 미만은 소수 첫째 자리, 그 이상은 정수(천 단위 쉼표) */
export function won(n: number): string {
  if (!Number.isFinite(n)) return '—'
  const digits = Math.abs(n) < 100 ? 1 : 0
  return n.toLocaleString('ko-KR', { minimumFractionDigits: 0, maximumFractionDigits: digits })
}

export function pct(rate: number, digits = 1): string {
  return `${(rate * 100).toLocaleString('ko-KR', { maximumFractionDigits: digits })}%`
}
