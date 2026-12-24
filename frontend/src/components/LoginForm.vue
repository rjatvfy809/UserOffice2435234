<script setup lang="ts">
import { ref } from 'vue'

import { api, ApiError, type User } from '../api'

const emit = defineEmits<{ 'logged-in': [user: User] }>()

const login = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

function message(e: unknown): string {
  if (e instanceof ApiError && e.status === 401) return 'Неверный логин или пароль'
  if (e instanceof ApiError && e.status === 429) return 'Слишком много попыток, попробуйте позже'
  return 'Не удалось войти, попробуйте ещё раз'
}

async function submit() {
  busy.value = true
  error.value = ''
  try {
    emit('logged-in', await api.login(login.value, password.value))
  } catch (e) {
    error.value = message(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form
    class="login-form"
    @submit.prevent="submit"
  >
    <label for="login">Логин</label>
    <input
      id="login"
      v-model="login"
      name="login"
      autocomplete="username"
      maxlength="64"
      required
    >
    <label for="password">Пароль</label>
    <input
      id="password"
      v-model="password"
      name="password"
      type="password"
      autocomplete="current-password"
      required
    >
    <button
      type="submit"
      :disabled="busy"
    >
      Войти
    </button>
    <p
      v-if="error"
      class="error"
      role="alert"
    >
      {{ error }}
    </p>
  </form>
</template>

<style scoped>
.login-form {
  display: flex;
  flex-direction: column;
  gap: 0.5rem;
  max-width: 20rem;
}

input,
button {
  padding: 0.5rem;
  font: inherit;
}

button {
  margin-top: 0.5rem;
}

.error {
  color: #b00020;
}
</style>
