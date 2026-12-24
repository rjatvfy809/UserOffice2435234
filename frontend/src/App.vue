<script setup lang="ts">
import UApp from '@nuxt/ui/components/App.vue'
import UButton from '@nuxt/ui/components/Button.vue'
import { nextTick, onMounted, ref, useTemplateRef } from 'vue'
import { RouterView, useRouter } from 'vue-router'

import { api } from './api'
import LoadError from './components/LoadError.vue'
import { APP_TITLE } from './messages'
import { isPageChange } from './router'
import { session } from './session'

const router = useRouter()
// Пока не известно, есть ли сессия, не показываем ни форму входа, ни содержимое.
const ready = ref(false)
const logoutError = ref('')
const content = useTemplateRef<HTMLElement>('content')

function focusContent() {
  content.value?.focus()
}

router.afterEach((to, from, failure) => {
  if (!failure && isPageChange(to, from)) void nextTick(focusContent)
})

async function logout() {
  logoutError.value = ''
  try {
    await api.logout()
    session.user = undefined
    await router.replace('/login')
  } catch {
    logoutError.value = 'Не удалось выйти, попробуйте ещё раз.'
  }
}

async function retry() {
  ready.value = false
  const { path, query } = router.currentRoute.value
  await router.replace({ path, query, force: true })
  ready.value = true
}

onMounted(async () => {
  await router.isReady()
  ready.value = true
})
</script>

<template>
  <UApp :toaster="null">
    <div class="min-h-screen text-default">
      <!-- prevent: переход по #content роутер счёл бы навигацией. -->
      <a
        href="#content"
        class="absolute top-2 left-2 z-50 inline-flex min-h-11 -translate-y-[200%] items-center rounded-md bg-primary px-4 font-semibold text-white focus:translate-y-0 focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
        @click.prevent="focusContent"
      >
        К содержимому
      </a>
      <header class="border-b border-default bg-default">
        <div class="mx-auto flex max-w-6xl flex-wrap items-center justify-between gap-x-4 gap-y-1 px-4 py-2 sm:px-6">
          <p class="py-2 font-semibold text-highlighted">
            {{ APP_TITLE }}
          </p>
          <div
            v-if="session.user"
            class="flex min-w-0 items-center gap-3"
          >
            <span class="min-w-0 text-sm break-all text-muted">{{ session.user.login }}</span>
            <UButton
              color="neutral"
              variant="outline"
              class="min-h-11"
              @click="logout"
            >
              Выйти
            </UButton>
          </div>
        </div>
        <p
          v-if="logoutError"
          role="alert"
          class="px-4 pb-2 text-center text-sm text-error"
        >
          {{ logoutError }}
        </p>
      </header>
      <main
        id="content"
        ref="content"
        tabindex="-1"
        class="mx-auto max-w-6xl px-4 py-5 focus:outline-none sm:px-6 sm:py-8"
      >
        <p
          v-if="!ready"
          role="status"
          class="text-muted"
        >
          Загружаем…
        </p>
        <LoadError
          v-else-if="session.failed"
          @retry="retry"
        />
        <RouterView v-else />
      </main>
    </div>
  </UApp>
</template>
