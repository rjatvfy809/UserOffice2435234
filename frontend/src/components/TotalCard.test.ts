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

test('в отменённой заявке нет обещаний счёта и роста суммы', async () => {
  const processing = { ...order.processing, code: 'cancelled' as const }

  const html = await render({ ...order, processing, processed_count: 9, total_kopecks: 100_00 })

  expect(html).toContain('счёта по ней не будет')
  expect(html).not.toContain('вырастет')
  expect(html).not.toContain('появится')
  // Отменить могли и до подбора.
  expect(await render({ ...order, processing })).not.toContain('появится')
})

test('после оплаты пояснение говорит об отдельном предложении', async () => {
  const html = await render({ ...order, payment: { code: 'paid', title: 'Оплачено' }, total_kopecks: 100_00 })

  expect(html).toContain('предложение по ним придёт')
  expect(html).not.toContain('вырастет')
})

test('окончательная сумма — без оговорок', async () => {
  const html = await render({ ...order, total_kopecks: 100_00, total_is_final: true })

  expect(html).not.toContain('окончательная')
})

test('счёт без файла: объяснение вместо кнопки', async () => {
  const html = await render({ ...order, invoice: { number: 'DEMO-1', filename: null, available: false } })

  expect(html).toContain('файл ещё готовится')
  expect(html).not.toContain('<a ')
})

test('настоящий счёт не помечен учебным', async () => {
  const invoice = { number: '1', filename: 'a.pdf', available: true }

  const html = await render({ ...order, invoice, payer: { ...order.payer, is_fictional: false } })

  expect(html).not.toContain('Учебный счёт')
})
