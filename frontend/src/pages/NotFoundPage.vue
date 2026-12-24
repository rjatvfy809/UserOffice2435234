<script setup lang="ts">
import UCard from '@nuxt/ui/components/Card.vue'
import { RouterLink } from 'vue-router'
</script>

<template>
  <UCard>
    <h1 class="text-xl font-semibold text-highlighted">
      Страница не найдена
    </h1>
    <RouterLink
      to="/"
      class="mt-3 inline-flex min-h-11 items-center text-primary underline"
    >
      К моей заявке
    </RouterLink>
  </UCard>
</template>
