<script setup lang="ts">
import { ref } from 'vue'
import { useRoute, useRouter } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { ApiError, api } from '../api'
import { useSession } from '../stores/session'
import LangPicker from '../components/LangPicker.vue'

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
  <div class="auth">
    <form class="box" novalidate @submit.prevent="submit">
      <div class="head">
        <LangPicker />
      </div>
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
  </div>
</template>

<style scoped>
.auth {
  min-height: 100vh;
  display: grid;
  place-items: center;
  padding: 24px 16px;
  background: var(--ground);
}
.box {
  width: min(380px, 100%);
  display: flex;
  flex-direction: column;
  gap: 16px;
  padding: 28px;
  border: 1px solid var(--line);
  border-radius: var(--r-l);
  background: var(--surface);
  box-shadow: var(--shadow-pop);
}
.head {
  display: flex;
  align-items: center;
  justify-content: flex-end;
  margin: -8px -8px -4px 0;
}
.kicker {
  font-size: var(--fs-s);
  color: var(--muted);
  font-weight: 600;
}
.submit {
  min-height: 42px;
  font-size: var(--fs-m);
  margin-top: 4px;
}
@media (max-width: 480px) {
  .box {
    padding: 20px;
  }
}
</style>
