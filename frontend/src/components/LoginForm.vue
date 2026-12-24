<script setup lang="ts">
import UButton from '@nuxt/ui/components/Button.vue'
import UFormField from '@nuxt/ui/components/FormField.vue'
import UInput from '@nuxt/ui/components/Input.vue'
import { ref } from 'vue'

import { api, type User } from '../api'
import { loginErrorMessage } from '../messages'

const emit = defineEmits<{ 'logged-in': [user: User] }>()

const login = ref('')
const password = ref('')
const error = ref('')
const busy = ref(false)

async function submit() {
  busy.value = true
  error.value = ''
  try {
    emit('logged-in', await api.login(login.value, password.value))
  } catch (e) {
    error.value = loginErrorMessage(e)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <form
    class="space-y-4"
    @submit.prevent="submit"
  >
    <UFormField label="Логин">
      <UInput
        v-model="login"
        name="login"
        autocomplete="username"
        :maxlength="64"
        required
        size="xl"
        :ui="{ base: 'min-h-11' }"
        class="w-full"
      />
    </UFormField>
    <UFormField label="Пароль">
      <UInput
        v-model="password"
        name="password"
        type="password"
        autocomplete="current-password"
        required
        size="xl"
        :ui="{ base: 'min-h-11' }"
        class="w-full"
      />
    </UFormField>
    <p
      v-if="error"
      class="text-sm text-error"
      role="alert"
    >
      {{ error }}
    </p>
    <UButton
      type="submit"
      :disabled="busy"
      block
      class="min-h-11"
    >
      Войти
    </UButton>
  </form>
</template>
