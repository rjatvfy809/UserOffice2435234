<script setup lang="ts">
import UCard from '@nuxt/ui/components/Card.vue'
import USkeleton from '@nuxt/ui/components/Skeleton.vue'
import { computed, onBeforeUnmount, ref, shallowRef, watch } from 'vue'
import { RouterLink, useRoute, useRouter } from 'vue-router'

import { api, ApiError, type Order } from '../api'
import DemoBar from '../components/DemoBar.vue'
import ItemList from '../components/ItemList.vue'
import LoadError from '../components/LoadError.vue'
import PayerCard from '../components/PayerCard.vue'
import ProcessingSteps from '../components/ProcessingSteps.vue'
import StatusHero from '../components/StatusHero.vue'
import TotalCard from '../components/TotalCard.vue'
import { APP_TITLE } from '../messages'
import { parseState, type DemoState } from '../query'
import { session } from '../session'

const route = useRoute()
const router = useRouter()

const number = computed(() => (route.name === 'order' ? String(route.params.number) : null))
const isDemo = computed(() => session.user?.login === 'demo')
const state = computed(() => (isDemo.value ? parseState(route.query.state) : null))

// Заявка вместе с состоянием, в котором получена: ссылка на счёт должна ему соответствовать.
const loaded = shallowRef<{ order: Order; state: DemoState | null } | null>(null)
const view = ref<'loading' | 'ready' | 'not-found' | 'error'>('loading')
let request = 0

onBeforeUnmount(() => {
  request++
})

async function load() {
  // Счётчик растёт и при уходе с заявки: поздний ответ не должен менять заголовок вкладки.
  const id = ++request
  const current = number.value
  // При выходе пользователь исчезает раньше, чем страница: запрос дал бы 401.
  if (current === null || !session.user) return
  const wanted = state.value
  if (loaded.value?.order.number !== current) loaded.value = null
  view.value = 'loading'
  try {
    const order = await api.order(current, wanted)
    if (id !== request) return
    loaded.value = { order, state: wanted }
    view.value = 'ready'
    document.title = `Заявка № ${order.number} — ${APP_TITLE}`
  } catch (e) {
    if (id !== request) return
    loaded.value = null
    // 401 уводит на вход обработчиком в main.ts.
    if (e instanceof ApiError && e.status === 401) return
    view.value = e instanceof ApiError && e.status === 404 ? 'not-found' : 'error'
    document.title = `${view.value === 'not-found' ? 'Заявка не найдена' : 'Ошибка загрузки'} — ${APP_TITLE}`
  }
}

function selectState(next: DemoState) {
  void router.replace({ query: { ...route.query, state: next } })
}

watch([number, state], load, { immediate: true })
</script>

<template>
  <div class="space-y-5">
    <!-- Живая область стоит в DOM заранее: диктор замечает только смену текста в ней. -->
    <p
      role="status"
      class="sr-only"
    >
      {{ view === 'loading' && loaded ? 'Загружаем заявку…' : '' }}
    </p>
    <DemoBar
      v-if="isDemo"
      :current="state ?? loaded?.order.processing.code ?? null"
      @select="selectState"
    />

    <UCard v-if="view === 'not-found'">
      <h1 class="text-xl font-semibold text-highlighted">
        Заявка не найдена
      </h1>
      <p class="mt-2 text-muted">
        Проверьте номер в адресе.
      </p>
      <RouterLink
        to="/"
        class="mt-3 inline-flex min-h-11 items-center text-primary underline"
      >
        К моей заявке
      </RouterLink>
    </UCard>
    <LoadError
      v-else-if="view === 'error'"
      @retry="load"
    />
    <div
      v-else-if="!loaded"
      role="status"
    >
      <span class="sr-only">Загружаем заявку…</span>
      <!-- USkeleton сам ставит role="alert" с английской подписью: прячем от диктора. -->
      <div
        aria-hidden="true"
        class="space-y-4"
      >
        <USkeleton class="h-48 w-full" />
        <USkeleton class="h-24 w-full" />
        <USkeleton class="h-64 w-full" />
      </div>
    </div>
    <div
      v-else
      class="space-y-5"
      :class="{ 'opacity-60': view === 'loading' }"
      :aria-busy="view === 'loading'"
    >
      <StatusHero :order="loaded.order" />
      <ProcessingSteps :steps="loaded.order.processing.steps" />
      <TotalCard
        :order="loaded.order"
        :state="loaded.state"
      />
      <ItemList
        :items="loaded.order.items"
        :cancelled="loaded.order.processing.code === 'cancelled'"
      />
      <PayerCard :payer="loaded.order.payer" />
    </div>
  </div>
</template>
