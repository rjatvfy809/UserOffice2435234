<script setup lang="ts">
import UCard from '@nuxt/ui/components/Card.vue'
import USkeleton from '@nuxt/ui/components/Skeleton.vue'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '../api'
import LoadError from '../components/LoadError.vue'

const route = useRoute()
const router = useRouter()
const view = ref<'loading' | 'empty' | 'error'>('loading')
let request = 0

onBeforeUnmount(() => {
  request++
})

async function load() {
  // Поздний ответ после ухода со страницы не должен перебрасывать на заявку.
  const id = ++request
  view.value = 'loading'
  try {
    const [first] = await api.orders()
    if (id !== request) return
    if (!first) {
      view.value = 'empty'
      return
    }
    await router.replace({ name: 'order', params: { number: first.number }, query: route.query })
  } catch (e) {
    if (id !== request) return
    // 401 уводит на вход обработчиком в main.ts.
    if (!(e instanceof ApiError && e.status === 401)) view.value = 'error'
  }
}

onMounted(load)
</script>

<template>
  <div
    v-if="view === 'loading'"
    role="status"
  >
    <span class="sr-only">Загружаем заявки…</span>
    <!-- USkeleton сам ставит role="alert" с английской подписью: прячем от диктора. -->
    <div
      aria-hidden="true"
      class="space-y-3"
    >
      <USkeleton class="h-10 w-2/3" />
      <USkeleton class="h-40 w-full" />
    </div>
  </div>
  <LoadError
    v-else-if="view === 'error'"
    @retry="load"
  />
  <UCard v-else>
    <h1 class="text-xl font-semibold text-highlighted">
      Заявок пока нет
    </h1>
    <p class="mt-2 text-muted">
      Когда заявка попадёт в учётную систему, она появится здесь.
    </p>
  </UCard>
</template>
