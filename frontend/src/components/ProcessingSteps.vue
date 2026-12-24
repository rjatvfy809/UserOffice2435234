<script setup lang="ts">
import type { Step, StepState } from '../api'

defineProps<{ steps: Step[] }>()

const MARKER: Record<StepState, string> = {
  done: 'border-success bg-success text-white',
  current: 'border-primary bg-primary text-white ring-4 ring-primary/20',
  upcoming: 'border-accented bg-default text-muted',
}
const HINT: Record<StepState, string> = { done: 'пройден', current: 'сейчас', upcoming: 'впереди' }
</script>

<template>
  <section
    aria-labelledby="steps-title"
    class="rounded-lg border border-default bg-default p-4 sm:p-6"
  >
    <h2
      id="steps-title"
      class="mb-4 font-semibold text-highlighted"
    >
      Этапы обработки
    </h2>
    <ol class="flex flex-col gap-3 md:flex-row md:gap-2">
      <li
        v-for="(step, index) in steps"
        :key="step.code"
        :aria-current="step.state === 'current' ? 'step' : undefined"
        class="flex flex-1 items-center gap-3 md:flex-col md:gap-2 md:text-center"
      >
        <span
          aria-hidden="true"
          class="flex size-8 shrink-0 items-center justify-center rounded-full border-2 text-sm font-bold"
          :class="MARKER[step.state]"
        >{{ step.state === 'done' ? '✓' : index + 1 }}</span>
        <span :class="step.state === 'current' ? 'font-semibold text-highlighted' : 'text-muted'">
          {{ step.title }}
          <span
            class="block text-xs font-normal"
            :class="step.state === 'current' ? 'text-primary' : 'sr-only'"
          >{{ HINT[step.state] }}</span>
        </span>
      </li>
    </ol>
  </section>
</template>
