<script setup lang="ts">
import UCard from '@nuxt/ui/components/Card.vue'
import USkeleton from '@nuxt/ui/components/Skeleton.vue'
import { onMounted, ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'

import { api, ApiError } from '../api'
import LoadError from '../components/LoadError.vue'

const route = useRoute()
const router = useRouter()
const view = ref<'loading' | 'empty' | 'error'>('loading')

async function load() {
  view.value = 'loading'
  try {
    const [first] = await api.orders()
    if (!first) {
      view.value = 'empty'
      return
    }
    await router.replace({ name: 'order', params: { number: first.number }, query: route.query })
  } catch (e) {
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
    class="space-y-3"
  >
    <span class="sr-only">Загружаем заявки…</span>
    <USkeleton class="h-10 w-2/3" />
    <USkeleton class="h-40 w-full" />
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
