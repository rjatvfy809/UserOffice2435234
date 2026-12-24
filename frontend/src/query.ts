// Разбор параметров адреса: только значения из белого списка.
export const DEMO_STATES = [
  { code: 'received', label: 'Получена' },
  { code: 'matching', label: 'Подбор' },
  { code: 'offer_ready', label: 'Предложение' },
  { code: 'needs_clarification', label: 'Уточнение' },
  { code: 'preparing', label: 'Комплектация' },
  { code: 'shipped', label: 'Отгружено' },
  { code: 'cancelled', label: 'Отменена' },
] as const

export type DemoState = (typeof DEMO_STATES)[number]['code']

export function parseState(value: unknown): DemoState | null {
  return DEMO_STATES.find((s) => s.code === value)?.code ?? null
}

export function parseDemo(value: unknown): boolean {
  return value === '1'
}
