import { expect, test } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

import type { Order } from '../api'
import TotalCard from './TotalCard.vue'

const order: Order = {
  number: '853933',
  currency: 'RUB',
  processing: {
    code: 'received',
    title: 'Заявка получена',
    description: 'Мы получили заявку.',
    customer_action: null,
    action_required: false,
    steps: [],
  },
  payment: { code: 'not_invoiced', title: 'Счёт не выставлен' },
  payer: {
    name: 'ООО «Учебный покупатель»',
    inn: '0000000000',
    kpp: '000000000',
    address: 'г. Учебный',
    email: 'demo@example.com',
    is_fictional: true,
    note: null,
  },
  items: [],
  processed_count: 0,
  total_count: 10,
  total_kopecks: null,
  total_is_final: false,
  invoice: null,
}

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
