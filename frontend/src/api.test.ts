import { afterEach, expect, test, vi } from 'vitest'

import { api, ApiError, setUnauthorizedHandler, verifySession } from './api'

afterEach(() => vi.unstubAllGlobals())

test('401 до назначения обработчика остаётся обычной ошибкой', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 401 })))
  await expect(api.orders()).rejects.toMatchObject({ status: 401 })
})

test('ошибка HTTP превращается в ApiError', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 500 })))
  await expect(api.ready()).rejects.toBeInstanceOf(ApiError)
})

test('login отправляет логин и пароль в теле POST', async () => {
  const fetchMock = vi.fn(async () => new Response(JSON.stringify({ id: 1, login: 'alice' })))
  vi.stubGlobal('fetch', fetchMock)

  await expect(api.login('alice', 'secret')).resolves.toEqual({ id: 1, login: 'alice' })
  expect(fetchMock).toHaveBeenCalledWith(
    '/api/auth/login',
    expect.objectContaining({ method: 'POST', body: '{"login":"alice","password":"secret"}' }),
  )
})

test('logout принимает ответ 204 без тела', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response(null, { status: 204 })))
  await expect(api.logout()).resolves.toBeUndefined()
})

test('me без сессии даёт ApiError с кодом 401', async () => {
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 401 })))
  await expect(api.me()).rejects.toMatchObject({ status: 401 })
})

test('ссылка на счёт кодирует номер и состояние', () => {
  expect(api.invoiceUrl('853933')).toBe('/api/orders/853933/invoice')
  expect(api.invoiceUrl('a/b?c', 'paid&x=1')).toBe('/api/orders/a%2Fb%3Fc/invoice?state=paid%26x%3D1')
})

test('401 по истёкшей сессии вызывает обработчик, а неверный пароль — нет', async () => {
  const handler = vi.fn()
  setUnauthorizedHandler(handler)
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 401 })))

  await expect(api.login('a', 'b')).rejects.toBeInstanceOf(ApiError)
  expect(handler).not.toHaveBeenCalled()
  await expect(api.order('853933', 'shipped')).rejects.toBeInstanceOf(ApiError)
  expect(handler).toHaveBeenCalledOnce()
})

test('номер «..» не уходит запросом на другой адрес', async () => {
  const fetchMock = vi.fn()
  vi.stubGlobal('fetch', fetchMock)
  await expect(api.order('..')).rejects.toMatchObject({ status: 404 })
  expect(fetchMock).not.toHaveBeenCalled()
})

test('проверка сессии при скачивании вызывает обработчик 401', async () => {
  const handler = vi.fn()
  setUnauthorizedHandler(handler)
  vi.stubGlobal('fetch', vi.fn(async () => new Response('{}', { status: 401 })))

  verifySession()
  await vi.waitFor(() => expect(handler).toHaveBeenCalledOnce())
})
