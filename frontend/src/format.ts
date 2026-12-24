// Чистые функции отображения: деньги, склонения, вид плашки по коду статуса.
const NBSP = '\u00a0'

/** Копейки целым числом → «131 786 ₽». Только целочисленная арифметика. */
export function formatMoney(kopecks: number): string {
  if (!Number.isSafeInteger(kopecks)) return 'сумма уточняется'
  const abs = Math.abs(kopecks)
  const rest = abs % 100
  const rubles = String((abs - rest) / 100).replace(/\B(?=(\d{3})+(?!\d))/g, NBSP)
  const fraction = rest ? `,${String(rest).padStart(2, '0')}` : ''
  return `${kopecks < 0 ? '−' : ''}${rubles}${fraction}${NBSP}₽`
}

export function plural(n: number, forms: readonly [string, string, string]): string {
  const mod100 = Math.abs(n) % 100
  const mod10 = mod100 % 10
  if (mod100 >= 11 && mod100 <= 14) return forms[2]
  if (mod10 === 1) return forms[0]
  return mod10 >= 2 && mod10 <= 4 ? forms[1] : forms[2]
}

export function countPositions(n: number): string {
  return `${n} ${plural(n, ['позиция', 'позиции', 'позиций'])}`
}

/** «9 из 10 позиций», «0 из 1 позиции»: после «из» — родительный падеж. */
export function positionsOf(part: number, total: number): string {
  return `${part} из ${total} ${plural(total, ['позиции', 'позиций', 'позиций'])}`
}

export type BadgeColor = 'neutral' | 'info' | 'success' | 'warning'
export interface BadgeKind {
  color: BadgeColor
  // Значок дублирует смысл цвета: статус различим и без цвета.
  mark: string
}

const NEUTRAL: BadgeKind = { color: 'neutral', mark: '•' }
const INFO: BadgeKind = { color: 'info', mark: '→' }
const DONE: BadgeKind = { color: 'success', mark: '✓' }
const ATTENTION: BadgeKind = { color: 'warning', mark: '!' }

const KINDS = {
  processing: {
    received: INFO,
    matching: INFO,
    needs_clarification: ATTENTION,
    offer_ready: ATTENTION,
    preparing: INFO,
    shipped: DONE,
    cancelled: NEUTRAL,
  },
  item: { matched: DONE, pending: { color: 'neutral', mark: '…' }, needs_clarification: ATTENTION },
  payment: { not_invoiced: NEUTRAL, unpaid: ATTENTION, paid: DONE },
} satisfies Record<string, Record<string, BadgeKind>>

export type BadgeGroup = keyof typeof KINDS

/** Неизвестный код — нейтральный вид; текст всегда берётся с сервера. */
export function badgeKind(group: BadgeGroup, code: string): BadgeKind {
  const kinds: Record<string, BadgeKind> = KINDS[group]
  return (Object.hasOwn(kinds, code) && kinds[code]) || NEUTRAL
}
