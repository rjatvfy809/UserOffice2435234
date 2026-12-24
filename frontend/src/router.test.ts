import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { createMemoryHistory, START_LOCATION, type RouteLocationNormalized } from 'vue-router'

import { createAppRouter, isPageChange } from './router'
import { session } from './session'

beforeEach(() => {
  vi.stubGlobal('document', { title: '' })
  Object.assign(session, { user: undefined, failed: false, notice: '' })
})
afterEach(() => vi.unstubAllGlobals())

async function open(demoStatus: number) {
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string) => {
      if (url === '/api/auth/demo') {
        return new Response(JSON.stringify({ id: 1, login: 'demo', detail: 'Not Found' }), { status: demoStatus })
      }
      return new Response('{}', { status: 401 })
    }),
  )
  const router = createAppRouter(createMemoryHistory())
  await router.push('/?demo=1')
  return router.currentRoute.value
}

test('/?demo=1 входит сам и убирает параметр', async () => {
  const route = await open(200)

  expect(route.fullPath).toBe('/')
  expect(session.user?.login).toBe('demo')
})

test('при выключенном демо-входе открывается форма с объяснением', async () => {
  const route = await open(404)

  expect(route.fullPath).toBe('/login')
  expect(session.user).toBeUndefined()
  expect(session.notice).toBe('Демо-вход сейчас выключен. Войдите по логину и паролю.')
})

test('фокус переносится только при смене страницы после первой загрузки', async () => {
  session.user = { id: 1, login: 'buyer' }
  const router = createAppRouter(createMemoryHistory())
  const changes: boolean[] = []
  router.afterEach((to: RouteLocationNormalized, from: RouteLocationNormalized) => {
    changes.push(isPageChange(to, from))
  })

  await router.push('/')
  await router.push('/orders/1')
  await router.push('/orders/1?state=shipped')
  await router.push('/orders/2')
  await router.push('/nothing')

  expect(changes).toEqual([false, false, false, true, true])
})

test('прямое открытие заявки фокус не переносит, а уход с главной на вход — переносит', () => {
  const page = (path: string) => createAppRouter(createMemoryHistory()).resolve(path)

  expect(isPageChange(page('/orders/1'), START_LOCATION)).toBe(false)
  expect(isPageChange(page('/orders/1'), page('/'))).toBe(false)
  expect(isPageChange(page('/login'), page('/'))).toBe(true)
})
