<script setup lang="ts">
// Колонка «Мы предлагаем»: товар поставщика, статус подбора и вопрос покупателю.
import type { Item } from '../api'
import StatusBadge from './StatusBadge.vue'

defineProps<{ item: Item; cancelled?: boolean }>()
</script>

<template>
  <div class="space-y-1 wrap-anywhere">
    <template v-if="item.supplier_name">
      <p class="font-medium text-highlighted">
        {{ item.supplier_name }}
      </p>
      <p
        v-if="item.supplier_sku"
        class="text-sm text-muted"
      >
        Артикул {{ item.supplier_sku }}
      </p>
    </template>
    <p
      v-if="cancelled && item.status !== 'matched'"
      class="text-muted"
    >
      Не подобрано
    </p>
    <StatusBadge
      v-else-if="item.status !== 'matched'"
      group="item"
      :code="item.status"
      :title="item.status_title"
    />
    <p
      v-if="item.question"
      class="border-l-2 border-warning pl-2 text-sm"
    >
      {{ item.question }}
    </p>
  </div>
</template>
