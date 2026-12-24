<script setup lang="ts">
import type { Item } from '../api'
import { countPositions, formatMoney } from '../format'
import OfferInfo from './OfferInfo.vue'

const props = defineProps<{ items: Item[]; cancelled?: boolean }>()

type PricedItem = Item & { unit_price_kopecks: number; line_total_kopecks: number }

function hasPrice(item: Item): item is PricedItem {
  return item.unit_price_kopecks !== null && item.line_total_kopecks !== null
}

function laterText(item: Item): string {
  if (props.cancelled) return 'нет предложения'
  return item.status === 'needs_clarification' ? 'появится после уточнения' : 'появится после подбора'
}

function etaText(item: Item): string {
  return props.cancelled ? 'не планируется' : (item.shipping_eta ?? 'срок уточняется')
}
</script>

<template>
  <section
    aria-labelledby="items-title"
    class="rounded-lg border border-default bg-default"
  >
    <div class="flex flex-wrap items-baseline justify-between gap-2 p-4 sm:px-6">
      <h2
        id="items-title"
        class="font-semibold text-highlighted"
      >
        Позиции заявки
      </h2>
      <p class="text-sm text-muted">
        {{ countPositions(items.length) }}
      </p>
    </div>

    <!-- От 900px — таблица, уже — карточки; скрытый вариант не виден и экранному диктору. -->
    <table class="hidden w-full table-fixed border-t border-default text-left text-sm min-[900px]:table">
      <caption class="sr-only">
        Что вы просили и что мы предлагаем
      </caption>
      <thead class="bg-muted text-muted">
        <tr>
          <th
            scope="col"
            class="w-10 p-2 pl-4 font-medium"
          >
            №
          </th>
          <th
            scope="col"
            class="w-[22%] p-2 font-medium"
          >
            Вы просили
          </th>
          <th
            scope="col"
            class="w-[29%] p-2 font-medium"
          >
            <span aria-hidden="true">→ </span>Мы предлагаем
          </th>
          <th
            scope="col"
            class="w-[9%] p-2 text-right font-medium"
          >
            Кол-во
          </th>
          <th
            scope="col"
            class="p-2 text-right font-medium"
          >
            Цена
          </th>
          <th
            scope="col"
            class="p-2 text-right font-medium"
          >
            Сумма
          </th>
          <th
            scope="col"
            class="w-[12%] p-2 pr-4 font-medium"
          >
            Отгрузка
          </th>
        </tr>
      </thead>
      <tbody class="divide-y divide-default">
        <tr
          v-for="item in items"
          :key="item.position"
          class="align-top"
        >
          <td class="p-2 py-3 pl-4 text-muted">
            {{ item.position }}
          </td>
          <th
            scope="row"
            class="p-2 py-3 font-normal wrap-anywhere"
          >
            {{ item.client_name }}
          </th>
          <td class="p-2 py-3">
            <OfferInfo
              :item="item"
              :cancelled="cancelled"
            />
          </td>
          <td class="p-2 py-3 text-right wrap-anywhere tabular-nums">
            {{ item.quantity }}&nbsp;{{ item.unit }}
          </td>
          <td
            v-if="!hasPrice(item)"
            colspan="2"
            class="p-2 py-3 text-center text-muted"
          >
            {{ laterText(item) }}
          </td>
          <template v-else>
            <td class="p-2 py-3 text-right tabular-nums">
              {{ formatMoney(item.unit_price_kopecks) }}
            </td>
            <td class="p-2 py-3 text-right font-semibold text-highlighted tabular-nums">
              {{ formatMoney(item.line_total_kopecks) }}
            </td>
          </template>
          <td class="p-2 py-3 pr-4 wrap-anywhere">
            {{ etaText(item) }}
          </td>
        </tr>
      </tbody>
    </table>

    <ul class="divide-y divide-default border-t border-default min-[900px]:hidden">
      <li
        v-for="item in items"
        :key="item.position"
        class="p-4 sm:px-6"
      >
        <h3 class="text-sm text-muted">
          Позиция {{ item.position }} · вы просили
        </h3>
        <p class="wrap-anywhere">
          {{ item.client_name }}
        </p>
        <div class="mt-2 rounded-md border-l-4 border-primary/40 bg-muted p-3">
          <p class="mb-1 text-sm text-muted">
            <span aria-hidden="true">↳ </span>Мы предлагаем
          </p>
          <OfferInfo
            :item="item"
            :cancelled="cancelled"
          />
        </div>
        <dl class="mt-3 grid grid-cols-2 gap-x-3 gap-y-2 text-sm">
          <div>
            <dt class="text-muted">
              Количество
            </dt>
            <dd class="wrap-anywhere tabular-nums">
              {{ item.quantity }}&nbsp;{{ item.unit }}
            </dd>
          </div>
          <div>
            <dt class="text-muted">
              Отгрузка
            </dt>
            <dd class="wrap-anywhere">
              {{ etaText(item) }}
            </dd>
          </div>
          <div
            v-if="!hasPrice(item)"
            class="col-span-2"
          >
            <dt class="text-muted">
              Цена и сумма
            </dt>
            <dd>{{ laterText(item) }}</dd>
          </div>
          <template v-else>
            <div>
              <dt class="text-muted">
                Цена
              </dt>
              <dd class="tabular-nums">
                {{ formatMoney(item.unit_price_kopecks) }}
              </dd>
            </div>
            <div>
              <dt class="text-muted">
                Сумма
              </dt>
              <dd class="text-base font-semibold text-highlighted tabular-nums">
                {{ formatMoney(item.line_total_kopecks) }}
              </dd>
            </div>
          </template>
        </dl>
      </li>
    </ul>
  </section>
</template>
