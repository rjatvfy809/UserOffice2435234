<script setup lang="ts">
import UButton from '@nuxt/ui/components/Button.vue'
import UCard from '@nuxt/ui/components/Card.vue'

defineEmits<{ retry: [] }>()
</script>

<template>
  <UCard>
    <div role="alert">
      <h1 class="text-xl font-semibold text-highlighted">
        Не удалось загрузить данные
      </h1>
      <p class="mt-2 text-muted">
        Проверьте соединение с интернетом и повторите.
      </p>
    </div>
    <UButton
      class="mt-4 min-h-11"
      @click="$emit('retry')"
    >
      Повторить
    </UButton>
  </UCard>
</template>
