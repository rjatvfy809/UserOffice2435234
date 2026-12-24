import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { createMemoryHistory } from 'vue-router'

import { createAppRouter } from './router'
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
