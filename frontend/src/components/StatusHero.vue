<script setup lang="ts">
import UCard from '@nuxt/ui/components/Card.vue'

import type { Order } from '../api'

defineProps<{ order: Order }>()
</script>

<template>
  <UCard>
    <div class="grid gap-4 md:grid-cols-[3fr_2fr] md:items-start">
      <div class="min-w-0">
        <h1 class="text-base font-medium wrap-anywhere text-muted">
          Заявка № {{ order.number }}
        </h1>
        <p class="mt-1 text-3xl font-bold tracking-tight text-balance text-highlighted sm:text-4xl">
          {{ order.processing.title }}
        </p>
        <p class="mt-2 text-lg">
          {{ order.processing.description }}
        </p>
      </div>
      <div
        v-if="order.processing.action_required"
        class="rounded-md border-l-4 border-warning bg-warning/10 p-4"
      >
        <h2 class="font-semibold text-warning">
          <span aria-hidden="true">! </span>Что от вас нужно
        </h2>
        <p class="mt-1 text-lg text-highlighted">
          {{ order.processing.customer_action }}
        </p>
        <p
          v-if="order.processing.code === 'needs_clarification'"
          class="mt-2 wrap-anywhere"
        >
          Вопрос указан ниже, в списке позиций. Ответьте на письмо менеджера, которое пришло на
          {{ order.payer.email }}.
        </p>
      </div>
      <div
        v-else
        class="rounded-md border border-default bg-muted p-4"
      >
        <h2 class="font-semibold text-highlighted">
          От вас ничего не требуется
        </h2>
        <p class="mt-1 text-muted">
          <template v-if="order.processing.code === 'cancelled'">
            Оплачивать ничего не нужно. Если товары ещё нужны, отправьте новую заявку.
          </template>
          <template v-else>
            Статус на этой странице изменится, когда заявка продвинется дальше.
          </template>
        </p>
      </div>
    </div>
  </UCard>
</template>
