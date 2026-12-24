import { afterEach, expect, test, vi } from 'vitest'

import { api, ApiError } from './api'

afterEach(() => vi.unstubAllGlobals())

test('enqueueDemo отправляет POST на /api/tasks/demo', async () => {
  const fetchMock = vi.fn(
    async () => new Response(JSON.stringify({ task_id: 'abc', state: 'PENDING' })),
  )
  vi.stubGlobal('fetch', fetchMock)

  const task = await api.enqueueDemo(10)

  expect(task.task_id).toBe('abc')
  expect(fetchMock).toHaveBeenCalledWith(
    '/api/tasks/demo',
    expect.objectContaining({ method: 'POST', body: '{"n":10}' }),
  )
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
