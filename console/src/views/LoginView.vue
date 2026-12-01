<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ApiError, api } from '../api'
import { useSession } from '../stores/session'
import AuthLayout from '../components/AuthLayout.vue'

const s = useSession()
const router = useRouter()
const route = useRoute()
const { t } = useI18n()
const username = ref('')
const password = ref('')
const busy = ref(false)
const error = ref<string | null>(null)

async function submit(): Promise<void> {
  error.value = null
  if (!username.value || !password.value) {
    error.value = t('login.fill_both')
    return
  }
  busy.value = true
  try {
    await s.login(username.value.trim(), password.value)
    const next = typeof route.query.next === 'string' ? route.query.next : '/'
    await router.replace(next)
  } catch (e) {
    error.value = e instanceof ApiError && e.status === 401 ? t('login.bad_credentials')
      : e instanceof ApiError && e.status === 0 ? t('state.network') : String((e as Error).message)
  } finally {
    busy.value = false
  }
}
</script>

<template>
  <AuthLayout>
    <form class="box surface-card" novalidate @submit.prevent="submit">
      <div>
        <p class="kicker">{{ t('login.place') }}</p>
        <h1>{{ t('login.title') }}</h1>
      </div>
      <label class="field">
        <span>{{ t('login.username') }}</span>
        <input v-model="username" class="input" autocomplete="username" autofocus />
      </label>
      <label class="field">
        <span>{{ t('login.password') }}</span>
        <input v-model="password" class="input" type="password" autocomplete="current-password" />
      </label>
      <p v-if="error" class="err-text" role="alert">{{ error }}</p>
      <button class="btn btn-primary submit" type="submit" :disabled="busy">
        {{ busy ? t('login.signing_in') : t('login.submit') }}
      </button>
      <p v-if="api.mocked" class="hint">{{ t('login.mock_hint') }}</p>
    </form>
  </AuthLayout>
</template>

<style scoped>
.box {
  width: min(460px, 100%);
  display: flex;
  flex-direction: column;
  gap: 20px;
  padding: clamp(20px, 3vw, 36px);
}
.kicker {
  margin-bottom: 5px;
  font-size: var(--fs-s);
  color: var(--muted);
  font-weight: var(--weight-medium);
}
.submit {
  min-height: 42px;
  font-size: var(--fs-m);
  margin-top: 4px;
}
</style>
