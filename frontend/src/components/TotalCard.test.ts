import { expect, test } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

import type { Order } from '../api'
import TotalCard from './TotalCard.vue'

const order = {
  number: '853933',
  payment: { code: 'not_invoiced', title: 'Счёт не выставлен' },
  payer: { is_fictional: true },
  processed_count: 0,
  total_count: 10,
  total_kopecks: null,
  total_is_final: false,
  invoice: null,
} as Order

const render = (value: Order) => renderToString(createSSRApp(TotalCard, { order: value, state: null }))

test('без счёта кнопки скачивания нет', async () => {
  const html = await render(order)

  expect(html).not.toContain('<a ')
  expect(html).not.toContain('/invoice')
  expect(html).toContain('Счёт появится здесь')
})

test('со счётом есть ссылка на скачивание', async () => {
  const html = await render({ ...order, invoice: { number: 'DEMO-1', filename: 'a.pdf', available: true } })

  expect(html).toContain('href="/api/orders/853933/invoice"')
})
