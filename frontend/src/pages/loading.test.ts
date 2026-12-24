import { afterEach, beforeEach, expect, test, vi } from 'vitest'
import { createSSRApp, type Component } from 'vue'
import { renderToString } from 'vue/server-renderer'
import { createMemoryHistory } from 'vue-router'

import { createAppRouter } from '../router'
import { session } from '../session'
import HomePage from './HomePage.vue'
import OrderPage from './OrderPage.vue'

beforeEach(() => {
  vi.stubGlobal('document', { title: '' })
  // Ответа нет: страница остаётся в состоянии загрузки.
  vi.stubGlobal('fetch', vi.fn(() => new Promise<Response>(() => {})))
  session.user = { id: 1, login: 'buyer' }
})
afterEach(() => vi.unstubAllGlobals())

async function render(page: Component, path: string) {
  const router = createAppRouter(createMemoryHistory())
  await router.push(path)
  const html = await renderToString(createSSRApp(page).use(router))
  // Комментарии шаблона в тестовой отрисовке остаются и мешают поиску по разметке.
  return html.replace(/<!--.*?-->/g, '')
}

test.each([
  ['заявки', OrderPage, '/orders/1', 'Загружаем заявку…'],
  ['списка заявок', HomePage, '/', 'Загружаем заявки…'],
])('загрузка %s: диктору виден только текст статуса', async (_, page, path, text) => {
  const html = await render(page, path)
  const hidden = html.indexOf('aria-hidden="true"')

  expect(html).toContain(text)
  expect(hidden).toBeGreaterThan(-1)
  expect(html.indexOf('role="alert"')).toBeGreaterThan(hidden)
})

test('область статуса заявки есть в разметке пустой, до появления текста', async () => {
  const html = await render(OrderPage, '/orders/1')

  expect(html).toContain('<p role="status" class="sr-only"></p>')
})
