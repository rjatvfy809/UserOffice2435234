<script setup lang="ts">
import UCard from '@nuxt/ui/components/Card.vue'
import { computed } from 'vue'

import { api, verifySession, type Order } from '../api'
import { formatMoney, positionsOf } from '../format'
import type { DemoState } from '../query'
import StatusBadge from './StatusBadge.vue'

const props = defineProps<{ order: Order; state: DemoState | null }>()
const invoiceUrl = computed(() => api.invoiceUrl(props.order.number, props.state))
</script>

<template>
  <UCard>
    <div class="grid gap-6 md:grid-cols-2">
      <section aria-labelledby="total-title">
        <h2
          id="total-title"
          class="font-semibold text-highlighted"
        >
          Сумма предложения
        </h2>
        <p
          v-if="order.total_kopecks !== null"
          class="mt-2 text-4xl font-bold tracking-tight text-highlighted tabular-nums"
        >
          {{ formatMoney(order.total_kopecks) }}
        </p>
        <p
          v-else
          class="mt-2 text-2xl font-semibold text-highlighted"
        >
          {{ order.processing.code === 'cancelled' ? 'Суммы нет' : 'Сумма появится после подбора' }}
        </p>
        <p class="mt-1">
          {{ order.total_kopecks !== null ? 'за' : 'Подобрано' }}
          {{ positionsOf(order.processed_count, order.total_count) }}
        </p>
        <p
          v-if="order.total_kopecks !== null && !order.total_is_final"
          class="mt-2 text-sm text-muted"
        >
          <template v-if="order.processing.code === 'cancelled'">
            Заявка отменена: сумма показана для справки.
          </template>
          <template v-else-if="order.payment.code === 'paid'">
            Оплачен счёт за подобранные позиции. Оставшиеся в него не вошли: предложение по ним придёт
            отдельно.
          </template>
          <template v-else>
            Это не окончательная сумма: она вырастет после подбора оставшихся позиций.
          </template>
        </p>
      </section>

      <section
        aria-labelledby="invoice-title"
        class="border-t border-default pt-5 md:border-t-0 md:border-l md:pt-0 md:pl-6"
      >
        <div class="flex flex-wrap items-center justify-between gap-2">
          <h2
            id="invoice-title"
            class="font-semibold wrap-anywhere text-highlighted"
          >
            Счёт<template v-if="order.invoice">
              № {{ order.invoice.number }}
            </template>
          </h2>
          <p class="flex items-center gap-2 text-sm">
            Оплата:
            <StatusBadge
              group="payment"
              :code="order.payment.code"
              :title="order.payment.title"
            />
          </p>
        </div>
        <template v-if="order.invoice?.available">
          <!-- Обычная ссылка, а не RouterLink: файл отдаёт сервер. -->
          <a
            :href="invoiceUrl"
            download
            class="mt-4 inline-flex min-h-12 w-full items-center justify-center rounded-md bg-primary px-5 font-semibold text-white hover:bg-primary/85 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary sm:w-auto"
            @click="verifySession"
          >
            <span aria-hidden="true">↓&nbsp;</span>Скачать счёт (PDF)
          </a>
          <p
            v-if="order.payer.is_fictional"
            class="mt-2 text-sm text-muted"
          >
            Учебный счёт, не для оплаты.
          </p>
        </template>
        <p
          v-else-if="order.invoice"
          class="mt-3 text-muted"
        >
          Счёт выставлен, файл ещё готовится. Кнопка скачивания появится здесь.
        </p>
        <p
          v-else
          class="mt-3 text-muted"
        >
          <template v-if="order.processing.code === 'cancelled'">
            Заявка отменена, счёта по ней не будет.
          </template>
          <template v-else>
            Счёт появится здесь, когда будет готово предложение по заявке.
          </template>
        </p>
      </section>
    </div>
  </UCard>
</template>
