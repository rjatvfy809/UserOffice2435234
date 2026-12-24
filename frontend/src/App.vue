<script setup lang="ts">
import { onMounted, ref } from 'vue'

import { api, ApiError, type TaskOut, type User } from './api'
import LoginForm from './components/LoginForm.vue'

const health = ref<Record<string, string> | null>(null)
const task = ref<TaskOut | null>(null)
const error = ref('')
const busy = ref(false)
const user = ref<User | null>(null)
// Пока не известно, есть ли сессия, не показываем ни форму входа, ни содержимое.
const checking = ref(true)
// Проверить вход не удалось (не 401): форму не показываем, только ошибку.
const authFailed = ref(false)

const DONE = new Set(['SUCCESS', 'FAILURE', 'REVOKED'])

function isUnauthorized(e: unknown): boolean {
  return e instanceof ApiError && e.status === 401
}

function signedOut() {
  user.value = null
  task.value = null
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
  try {
    health.value = await api.ready()
  } catch (e) {
    error.value = String(e)
  }
})

async function runDemo() {
  busy.value = true
  error.value = ''
  try {
    const started = await api.enqueueDemo(5_000_000)
    if (!user.value) return
    task.value = started
    while (task.value && !DONE.has(task.value.state)) {
      const taskId = task.value.task_id
      await new Promise((r) => setTimeout(r, 1000))
      // Пока шла пауза или запрос, пользователь мог выйти: signedOut() обнуляет task.
      if (!user.value || !task.value) break
      const next = await api.getTask(taskId)
      if (!user.value || !task.value) break
      task.value = next
    }
  } catch (e) {
    // Сессия истекла или пользователя отключили: возвращаемся к форме входа.
    if (isUnauthorized(e)) signedOut()
    else error.value = String(e)
  } finally {
    busy.value = false
  }
}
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
      <p>Сервисы: {{ health ?? 'проверяю…' }}</p>
      <button
        :disabled="busy"
        @click="runDemo"
      >
        Запустить тяжёлую задачу
      </button>
      <pre v-if="task">{{ task }}</pre>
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
