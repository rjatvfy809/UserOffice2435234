import { expect, test } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

import type { Item } from '../api'
import ItemList from './ItemList.vue'

const item: Item = {
  position: 1,
  client_name: '<img src=x onerror=alert(1)>',
  supplier_name: '<script>alert(2)</script>',
  supplier_sku: null,
  quantity: 2,
  unit: 'шт',
  unit_price_kopecks: null,
  line_total_kopecks: null,
  shipping_eta: null,
  status: 'pending',
  status_title: 'Подбираем вариант',
  question: null,
}

test('названия из данных выводятся текстом, а позиция без цены — без нулей', async () => {
  const html = await renderToString(createSSRApp(ItemList, { items: [item] }))

  expect(html).not.toContain('<img')
  expect(html).not.toContain('<script')
  expect(html).toContain('&lt;img src=x onerror=alert(1)&gt;')
  expect(html).toContain('появится после подбора')
  expect(html).not.toContain('₽')
})

test('позиция с ценой показывает цену и сумму', async () => {
  const priced: Item = { ...item, unit_price_kopecks: 100_00, line_total_kopecks: 200_00 }

  const html = await renderToString(createSSRApp(ItemList, { items: [priced] }))

  expect(html).toContain('200\u00a0₽')
  expect(html).not.toContain('появится после')
})

test('в отменённой заявке ничего не обещаем', async () => {
  const matched: Item = { ...item, position: 2, status: 'matched', shipping_eta: '2-3 рабочих дня после оплаты' }

  const html = await renderToString(createSSRApp(ItemList, { items: [item, matched], cancelled: true }))

  expect(html).toContain('Не подобрано')
  for (const promise of ['Подбираем', 'появится', 'уточняется', 'после оплаты']) expect(html).not.toContain(promise)
})

test('без суммы позиции цена тоже не показывается', async () => {
  const half: Item = { ...item, unit_price_kopecks: 100_00 }

  const html = await renderToString(createSSRApp(ItemList, { items: [half] }))

  expect(html).toContain('появится после подбора')
  expect(html).not.toContain('₽')
})

test('у подобранной позиции есть артикул, у спорной — вопрос покупателю', async () => {
  const matched: Item = { ...item, status: 'matched', supplier_sku: 'DEMO-001' }
  const unclear: Item = { ...item, position: 2, status: 'needs_clarification', supplier_name: null, question: 'Подойдёт замена?' }

  const html = await renderToString(createSSRApp(ItemList, { items: [matched, unclear] }))

  expect(html).toContain('Артикул DEMO-001')
  expect(html).toContain('Подойдёт замена?')
  expect(html).toContain('появится после уточнения')
})
