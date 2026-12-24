<script setup lang="ts">
import { DEMO_STATES, type DemoState } from '../query'

defineProps<{ current: string | null }>()
defineEmits<{ select: [state: DemoState] }>()
</script>

<template>
  <aside
    aria-labelledby="demo-title"
    class="rounded-lg border-2 border-dashed border-slate-500 bg-slate-800 p-3 text-white"
  >
    <p
      id="demo-title"
      class="mb-2 text-sm"
    >
      <strong>Режим демонстрации.</strong> Переключите состояние заявки — покупатель этой панели не видит.
    </p>
    <div
      role="group"
      aria-label="Состояние заявки"
      class="grid grid-cols-2 gap-2 sm:grid-cols-4 lg:grid-cols-7"
    >
      <button
        v-for="item in DEMO_STATES"
        :key="item.code"
        type="button"
        :aria-pressed="current === item.code"
        class="min-h-11 cursor-pointer rounded-md border border-slate-400 px-2 text-sm hover:bg-slate-700 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-white aria-pressed:border-white aria-pressed:bg-white aria-pressed:font-semibold aria-pressed:text-slate-900"
        @click="$emit('select', item.code)"
      >
        <span
          v-if="current === item.code"
          aria-hidden="true"
        >✓ </span>{{ item.label }}
      </button>
    </div>
  </aside>
</template>
