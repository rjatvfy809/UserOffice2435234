// Приложение целиком: настоящие main.ts, роутер и страницы, подменён только ответ сервера.
import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import type { App } from 'vue'

import type { Order } from './api'

type Reply = { status: number; body?: unknown } | Promise<{ status: number; body?: unknown }>

const user = { id: 1, login: 'demo' }
const order: Order = {
  number: '853933',
  currency: 'RUB',
  processing: {
    code: 'offer_ready',
    title: 'Предложение готово',
    description: 'Счёт выставлен.',
    customer_action: 'Проверьте предложение.',
    action_required: true,
    steps: [
      { code: 'received', title: 'Заявка получена', state: 'done' },
      { code: 'offer_ready', title: 'Предложение готово', state: 'current' },
      { code: 'shipped', title: 'Отгружено', state: 'upcoming' },
    ],
  },
  payment: { code: 'unpaid', title: 'Ожидает оплаты' },
  payer: {
    name: 'ООО Учебный покупатель',
    inn: '0000000000',
    kpp: '000000000',
    address: 'Учебный адрес',
    email: 'buyer@example.com',
    is_fictional: true,
    note: 'Вымышленные реквизиты.',
  },
  items: [],
  processed_count: 9,
  total_count: 10,
  total_kopecks: 13178600,
  total_is_final: false,
  invoice: { number: 'DEMO-853933', filename: 'a.pdf', available: true },
}

// Ответы сервера по «МЕТОД адрес»; тест меняет их по ходу сценария.
let replies: Record<string, Reply>
let calls: string[]

beforeEach(() => {
  calls = []
  replies = {
    'GET /auth/me': { status: 200, body: user },
    'GET /auth/config': { status: 200, body: { demo_login_enabled: true } },
    'POST /auth/logout': { status: 204 },
    'GET /orders': { status: 200, body: [{ number: '853933' }] },
    'GET /orders/853933': { status: 200, body: order },
  }
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const key = `${init?.method ?? 'GET'} ${url.replace('/api', '')}`
      calls.push(key)
      const { status, body } = await (replies[key] ?? { status: 500 })
      return new Response(status === 204 ? null : JSON.stringify(body ?? {}), { status })
    }),
  )
  vi.stubGlobal('scrollTo', vi.fn())
})

afterEach(() => {
  const root = document.querySelector('#app') as (Element & { __vue_app__?: App }) | null
  root?.__vue_app__?.unmount()
  vi.unstubAllGlobals()
})

async function start(path: string) {
  vi.resetModules()
  window.history.replaceState(null, '', path)
  document.body.innerHTML = '<div id="app"></div>'
  await import('./main')
}

const text = () => document.body.textContent ?? ''
const see = (part: string) => vi.waitFor(() => expect(text()).toContain(part))
const at = (path: string) => vi.waitFor(() => expect(location.pathname + location.search).toBe(path))

function click(label: string) {
  const target = [...document.querySelectorAll<HTMLElement>('a, button')].find((el) => el.textContent?.includes(label))
  if (!target) throw new Error(`Нет кнопки «${label}»`)
  target.click()
}

function fill(name: string, value: string) {
  const input = document.querySelector<HTMLInputElement>(`input[name=${name}]`)!
  input.value = value
  input.dispatchEvent(new Event('input', { bubbles: true }))
}

/** Ответ, который приходит только по команде теста. */
function delayed(status: number, body?: unknown) {
  let send = () => {}
  const reply = new Promise<{ status: number; body?: unknown }>((resolve) => {
    send = () => resolve({ status, body })
  })
  return { reply, send }
}

/** Даёт позднему ответу дойти до страницы: всё ожидание здесь — на промисах, без таймеров. */
async function settle() {
  for (let i = 0; i < 5; i++) await new Promise((resolve) => setTimeout(resolve))
}

test('вход по паролю, ошибка выхода и выход', async () => {
  replies['GET /auth/me'] = { status: 401 }
  replies['GET /auth/config'] = { status: 500 }
  replies['POST /auth/login'] = { status: 401 }
  await start('/')
  await at('/login')
  await see('Войти')
  expect(text()).not.toContain('Войти как демо')

  fill('login', 'demo')
  fill('password', 'secret')
  document.querySelector('form')!.dispatchEvent(new Event('submit', { cancelable: true }))
  await see('Неверный логин или пароль.')

  replies['POST /auth/login'] = { status: 200, body: user }
  document.querySelector('form')!.dispatchEvent(new Event('submit', { cancelable: true }))
  await at('/orders/853933')
  await see('131\u00a0786\u00a0₽')
  expect(document.title).toBe('Заявка № 853933 — Кабинет покупателя')

  replies['POST /auth/logout'] = { status: 500 }
  click('Выйти')
  await see('Не удалось выйти, попробуйте ещё раз.')

  replies['POST /auth/logout'] = { status: 204 }
  const before = calls.length
  click('Выйти')
  await at('/login')
  expect(calls.slice(before)).not.toContain('GET /orders/853933')
})

test('вход как демо: отказ, затем успех', async () => {
  replies['GET /auth/me'] = { status: 401 }
  replies['POST /auth/demo'] = { status: 429 }
  await start('/login')
  await see('Войти как демо')

  click('Войти как демо')
  await see('Слишком много демо-входов подряд.')

  replies['POST /auth/demo'] = { status: 200, body: user }
  click('Войти как демо')
  await at('/orders/853933')
})

test('переключатель состояния запрашивает заявку заново', async () => {
  replies['GET /orders/853933?state=shipped'] = {
    status: 200,
    body: { ...order, processing: { ...order.processing, title: 'Товар в пути' } },
  }
  await start('/orders/853933')
  await see('Режим демонстрации')

  click('Отгружено')

  await see('Товар в пути')
  await at('/orders/853933?state=shipped')
  expect(document.querySelector('a[download]')?.getAttribute('href')).toBe('/api/orders/853933/invoice?state=shipped')
})

test('обычный покупатель не видит переключателя, а скачивание проверяет сессию', async () => {
  replies['GET /auth/me'] = { status: 200, body: { id: 2, login: 'buyer' } }
  await start('/orders/853933?state=shipped')
  await see('Скачать счёт')
  expect(text()).not.toContain('Режим демонстрации')
  expect(calls).toContain('GET /orders/853933')

  // Сам файл отдаёт сервер: в jsdom переход не нужен.
  document.addEventListener('click', (event) => event.preventDefault(), { once: true })
  click('Скачать счёт')
  await vi.waitFor(() => expect(calls.at(-1)).toBe('GET /orders'))
})

test('сервер недоступен при запуске: повтор открывает заявку', async () => {
  replies['GET /auth/me'] = { status: 500 }
  await start('/')
  await see('Не удалось загрузить данные')

  replies['GET /auth/me'] = { status: 200, body: user }
  click('Повторить')

  await see('Предложение готово')
})

test('список заявок: сбой, повтор и пустой список', async () => {
  replies['GET /orders'] = { status: 500 }
  await start('/')
  await see('Не удалось загрузить данные')

  replies['GET /orders'] = { status: 200, body: [] }
  click('Повторить')

  await see('Заявок пока нет')
})

test.each(['/', '/orders/853933'])('сессия истекла на %s: переход на вход', async (path) => {
  const { reply, send } = delayed(401)
  const request = path === '/' ? 'GET /orders' : `GET ${path}`
  replies[request] = reply
  await start(path)
  await vi.waitFor(() => expect(calls).toContain(request))
  replies['GET /auth/me'] = { status: 401 }
  send()

  await at('/login')
  expect(text()).not.toContain('Не удалось загрузить данные')
})

test('заявка: сбой и повтор', async () => {
  replies['GET /orders/853933'] = { status: 500 }
  await start('/orders/853933')
  await see('Не удалось загрузить данные')
  expect(document.title).toBe('Ошибка загрузки — Кабинет покупателя')

  replies['GET /orders/853933'] = { status: 200, body: order }
  click('Повторить')

  await see('Предложение готово')
})

test('чужая заявка: «не найдена» и переход к своей с переносом фокуса', async () => {
  replies['GET /orders/1'] = { status: 404 }
  await start('/orders/1')
  await see('Заявка не найдена')
  expect(document.title).toBe('Заявка не найдена — Кабинет покупателя')

  click('К моей заявке')

  await at('/orders/853933')
  await vi.waitFor(() => expect(document.activeElement?.id).toBe('content'))
})

test('неизвестный адрес и ссылка «К содержимому»', async () => {
  await start('/nothing')
  await see('Страница не найдена')
  expect(document.activeElement?.id).not.toBe('content')

  click('К содержимому')

  expect(document.activeElement?.id).toBe('content')
})

test('вошедшему форма входа не показывается', async () => {
  await start('/login')
  await at('/orders/853933')
})

test.each([200, 500])('поздний ответ списка (%i) не уводит с другой страницы', async (status) => {
  const { reply, send } = delayed(status, [{ number: '853933' }])
  replies['GET /orders'] = reply
  await start('/')
  await see('Загружаем заявки…')

  window.history.pushState(null, '', '/nothing')
  window.dispatchEvent(new PopStateEvent('popstate', { state: null }))
  await see('Страница не найдена')
  send()
  await settle()

  expect(location.pathname).toBe('/nothing')
  expect(text()).toContain('Страница не найдена')
})

test.each([200, 500])('поздний ответ заявки (%i) не заменяет выбранное состояние', async (status) => {
  const { reply, send } = delayed(status, { ...order, processing: { ...order.processing, title: 'Устаревшее' } })
  replies['GET /orders/853933?state=matching'] = reply
  await start('/orders/853933')
  await see('Предложение готово')

  click('Подбор')
  await vi.waitFor(() => expect(calls).toContain('GET /orders/853933?state=matching'))
  replies['GET /orders/853933?state=offer_ready'] = { status: 200, body: order }
  click('Предложение')
  await vi.waitFor(() => expect(calls).toContain('GET /orders/853933?state=offer_ready'))
  send()
  await settle()

  expect(text()).not.toContain('Устаревшее')
  expect(text()).not.toContain('Не удалось загрузить данные')
})

test('переход к другой заявке не показывает данные прежней', async () => {
  const { reply, send } = delayed(200, { ...order, number: '2' })
  replies['GET /orders/2'] = reply
  await start('/orders/853933')
  await see('Заявка № 853933')

  window.history.pushState(null, '', '/orders/2')
  window.dispatchEvent(new PopStateEvent('popstate', { state: null }))
  await vi.waitFor(() => expect(text()).not.toContain('Заявка № 853933'))
  send()

  await see('Заявка № 2')
})
