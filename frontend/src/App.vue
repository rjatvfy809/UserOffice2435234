<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { api, ApiError, type User } from './api'
import LoginForm from './components/LoginForm.vue'

const error = ref('')
const user = ref<User | null>(null)
// Пока не известно, есть ли сессия, не показываем ни форму входа, ни содержимое.
const checking = ref(true)
// Проверить вход не удалось (не 401): форму не показываем, только ошибку.
const authFailed = ref(false)

function isUnauthorized(e: unknown): boolean {
  return e instanceof ApiError && e.status === 401
}

function signedOut() {
  user.value = null
  error.value = ''
}

async function logout() {
  error.value = ''
  try {
    await api.logout()
    signedOut()
  } catch (e) {
    error.value = String(e)
  }
}

onMounted(async () => {
  try {
    user.value = await api.me()
  } catch (e) {
    if (!isUnauthorized(e)) {
      authFailed.value = true
      error.value = String(e)
    }
  } finally {
    checking.value = false
  }
})
</script>

<template>
  <main>
    <h1>user_office</h1>
    <p v-if="checking">
      Проверяю вход…
    </p>
    <template v-else-if="user">
      <p>
        Вы вошли как <strong>{{ user.login }}</strong>
        <button @click="logout">
          Выйти
        </button>
      </p>
      <p>Страница заявки появится здесь</p>
    </template>
    <LoginForm
      v-else-if="!authFailed"
      @logged-in="user = $event"
    />
    <p
      v-if="error"
      role="alert"
    >
      {{ error }}
    </p>
  </main>
</template>
