<script setup lang="ts">
import UBadge from '@nuxt/ui/components/Badge.vue'
import UCard from '@nuxt/ui/components/Card.vue'

import type { Payer } from '../api'

defineProps<{ payer: Payer }>()
</script>

<template>
  <UCard>
    <section aria-labelledby="payer-title">
      <div class="flex flex-wrap items-center justify-between gap-2">
        <h2
          id="payer-title"
          class="font-semibold text-highlighted"
        >
          Плательщик
        </h2>
        <UBadge
          v-if="payer.is_fictional"
          color="neutral"
          variant="outline"
        >
          учебные данные
        </UBadge>
      </div>
      <dl class="mt-3 grid gap-3 wrap-anywhere sm:grid-cols-2">
        <div class="sm:col-span-2">
          <dt class="text-sm text-muted">
            Название
          </dt>
          <dd>{{ payer.name }}</dd>
        </div>
        <div>
          <dt class="text-sm text-muted">
            ИНН
          </dt>
          <dd class="tabular-nums">
            {{ payer.inn }}
          </dd>
        </div>
        <div>
          <dt class="text-sm text-muted">
            КПП
          </dt>
          <dd class="tabular-nums">
            {{ payer.kpp }}
          </dd>
        </div>
        <div>
          <dt class="text-sm text-muted">
            Адрес
          </dt>
          <dd>{{ payer.address }}</dd>
        </div>
        <div>
          <dt class="text-sm text-muted">
            Почта
          </dt>
          <dd>{{ payer.email }}</dd>
        </div>
      </dl>
      <p
        v-if="payer.note"
        class="mt-3 text-sm text-muted"
      >
        {{ payer.note }}
      </p>
    </section>
  </UCard>
</template>
