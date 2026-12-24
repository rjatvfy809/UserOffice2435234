import { expect, test } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

import type { Payer } from '../api'
import PayerCard from './PayerCard.vue'

const payer: Payer = {
  name: 'ООО Покупатель',
  inn: '7700000000',
  kpp: '770001001',
  address: 'г. Москва',
  email: 'buyer@example.com',
  is_fictional: false,
  note: null,
}

const render = (value: Payer) => renderToString(createSSRApp(PayerCard, { payer: value }))

test('реквизиты выводятся, пометка — только у учебных', async () => {
  const real = await render(payer)
  for (const value of [payer.name, payer.inn, payer.kpp, payer.address, payer.email]) expect(real).toContain(value)
  expect(real).not.toContain('учебные данные')

  const training = await render({ ...payer, is_fictional: true, note: 'Вымышленные реквизиты.' })
  expect(training).toContain('учебные данные')
  expect(training).toContain('Вымышленные реквизиты.')
})
