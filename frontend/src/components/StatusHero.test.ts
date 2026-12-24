import { expect, test } from 'vitest'
import { createSSRApp } from 'vue'
import { renderToString } from 'vue/server-renderer'

import type { Order } from '../api'
import StatusHero from './StatusHero.vue'

function render(code: Order['processing']['code'], action: string | null) {
  const order: Order = {
    number: '853933',
    currency: 'RUB',
    processing: { code, title: '', description: '', customer_action: action, action_required: action !== null, steps: [] },
    payment: { code: 'not_invoiced', title: 'Счёт не выставлен' },
    payer: { name: '', inn: '', kpp: '', address: '', email: 'buyer@example.com', is_fictional: true, note: null },
    items: [],
    processed_count: 0,
    total_count: 0,
    total_kopecks: null,
    total_is_final: false,
    invoice: null,
  }
  return renderToString(createSSRApp(StatusHero, { order }))
}

test('при уточнении сказано, как ответить менеджеру', async () => {
  expect(await render('needs_clarification', 'Ответьте менеджеру.')).toContain('buyer@example.com')
  expect(await render('offer_ready', 'Проверьте предложение.')).not.toContain('buyer@example.com')
})

test('отменённая заявка не обещает продвижения', async () => {
  const html = await render('cancelled', null)

  expect(html).toContain('отправьте новую заявку')
  expect(html).not.toContain('продвинется')
})

test('когда действий нет, сказано, что статус изменится', async () => {
  const html = await render('received', null)

  expect(html).toContain('От вас ничего не требуется')
  expect(html).toContain('продвинется')
})
