// Единственное место, где фронтенд знает адреса API. Компоненты вызывают эти функции,
// а не fetch напрямую. Типы повторяют схемы Pydantic из backend/app/api/.

export interface User {
  id: number
  login: string
}

export interface AuthConfig {
  demo_login_enabled: boolean
}

export type ProcessingCode =
  | 'received'
  | 'matching'
  | 'needs_clarification'
  | 'offer_ready'
  | 'preparing'
  | 'shipped'
  | 'cancelled'
export type PaymentCode = 'not_invoiced' | 'unpaid' | 'paid'
export type ItemStatus = 'matched' | 'pending' | 'needs_clarification'
export type StepState = 'done' | 'current' | 'upcoming'

export interface Status {
  code: ProcessingCode
  title: string
}

export interface Step extends Status {
  state: StepState
}

export interface Processing extends Status {
  description: string
  customer_action: string | null
  action_required: boolean
  steps: Step[]
}

export interface Payment {
  code: PaymentCode
  title: string
}

export interface Payer {
  name: string
  inn: string
  kpp: string
  address: string
  email: string
  is_fictional: boolean
  note: string | null
}

export interface Item {
  position: number
  client_name: string
  supplier_name: string | null
  supplier_sku: string | null
  quantity: number
  unit: string
  unit_price_kopecks: number | null
  line_total_kopecks: number | null
  shipping_eta: string | null
  status: ItemStatus
  status_title: string
  question: string | null
}

export interface Invoice {
  number: string
  filename: string | null
  available: boolean
}

interface Totals {
  processed_count: number
  total_count: number
  total_kopecks: number | null
  total_is_final: boolean
}

export interface OrderSummary extends Totals {
  number: string
  created_at: string
  currency: string
  processing: Status
  payment: Payment
}

export interface Order extends Totals {
  number: string
  currency: string
  processing: Processing
  payment: Payment
  payer: Payer
  items: Item[]
  invoice: Invoice | null
}

export class ApiError extends Error {
  constructor(
    public status: number,
    message: string,
  ) {
    super(message)
  }
}

let onUnauthorized = () => {}

/** Реакция на 401 по истёкшей сессии. Вход и проверка входа обрабатывают 401 сами. */
export function setUnauthorizedHandler(handler: () => void) {
  onUnauthorized = handler
}

const OWN_401 = ['/auth/login', '/auth/me']

/** Путь заявки. «.» и «..» браузер схлопнул бы в другой адрес — это заведомо не номер. */
function orderPath(number: string, suffix: string, state?: string | null): string {
  const query = state ? `?state=${encodeURIComponent(state)}` : ''
  return `/orders/${encodeURIComponent(number)}${suffix}${query}`
}

async function request<T>(path: string, init?: RequestInit): Promise<T> {
  const resp = await fetch(`/api${path}`, {
    ...init,
    headers: { 'Content-Type': 'application/json', ...init?.headers },
  })
  if (!resp.ok) {
    if (resp.status === 401 && !OWN_401.includes(path)) onUnauthorized()
    throw new ApiError(resp.status, `${init?.method ?? 'GET'} ${path}: ${resp.status}`)
  }
  // 204 приходит без тела: json() на нём падает.
  if (resp.status === 204) {
    return undefined as T
  }
  return (await resp.json()) as T
}

/** Для переходов мимо request (скачивание файла): при истёкшей сессии 401 уводит на вход. */
export function verifySession(): void {
  request('/orders').catch(() => {})
}

export const api = {
  login: (login: string, password: string) =>
    request<User>('/auth/login', { method: 'POST', body: JSON.stringify({ login, password }) }),
  logout: () => request<void>('/auth/logout', { method: 'POST' }),
  me: () => request<User>('/auth/me'),
  authConfig: () => request<AuthConfig>('/auth/config'),
  demoLogin: () => request<User>('/auth/demo', { method: 'POST' }),
  orders: () => request<OrderSummary[]>('/orders'),
  order: async (number: string, state?: string | null) => {
    if (number === '.' || number === '..') throw new ApiError(404, 'GET /orders: 404')
    return request<Order>(orderPath(number, '', state))
  },
  // Ссылка для <a download>: строится только из номера заявки и состояния.
  invoiceUrl: (number: string, state?: string | null) => `/api${orderPath(number, '/invoice', state)}`,
  ready: () => request<Record<string, string>>('/health/ready'),
}
