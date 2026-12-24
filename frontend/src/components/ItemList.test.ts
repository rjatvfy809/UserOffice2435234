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
