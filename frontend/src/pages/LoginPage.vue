<script setup lang="ts">
import UButton from '@nuxt/ui/components/Button.vue'
import UCard from '@nuxt/ui/components/Card.vue'
import { onBeforeUnmount, onMounted, ref } from 'vue'
import { useRouter } from 'vue-router'

import { api, type User } from '../api'
import LoginForm from '../components/LoginForm.vue'
import { demoErrorMessage } from '../messages'
import { session } from '../session'

const router = useRouter()
const demoEnabled = ref(false)
const busy = ref(false)

async function enter(user: User) {
  session.user = user
  session.notice = ''
  await router.replace('/')
}

async function demo() {
  busy.value = true
  session.notice = ''
  try {
    await enter(await api.demoLogin())
  } catch (e) {
    session.notice = demoErrorMessage(e)
  } finally {
    busy.value = false
  }
}

onMounted(async () => {
  try {
    demoEnabled.value = (await api.authConfig()).demo_login_enabled
  } catch {
    // Без настроек остаётся обычный вход по паролю.
  }
})
onBeforeUnmount(() => {
  session.notice = ''
})
</script>

<template>
  <div class="mx-auto max-w-sm">
    <UCard>
      <h1 class="text-2xl font-semibold text-highlighted">
        Вход
      </h1>
      <p class="mt-1 mb-5 text-muted">
        Ход обработки вашей заявки, предложение и счёт.
      </p>
      <p
        v-if="session.notice"
        role="alert"
        class="mb-4 rounded-md border border-warning bg-warning/10 p-3 text-sm"
      >
        {{ session.notice }}
      </p>
      <LoginForm @logged-in="enter" />
      <div
        v-if="demoEnabled"
        class="mt-5 border-t border-default pt-5"
      >
        <UButton
          color="neutral"
          variant="outline"
          block
          class="min-h-11"
          :disabled="busy"
          @click="demo"
        >
          Войти как демо
        </UButton>
        <p class="mt-2 text-sm text-muted">
          Без пароля, учебная заявка учебного покупателя.
        </p>
      </div>
    </UCard>
  </div>
</template>
