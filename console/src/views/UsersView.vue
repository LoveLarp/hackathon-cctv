<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { ApiKey, Lang, Role } from '../api/types'
import type { UserInput } from '../api/contract'
import { useSession } from '../stores/session'
import { useToast } from '../stores/toast'
import { errorText, useAsync } from '../lib/useAsync'
import { formatDateTime } from '../lib/format'
import { LANGS } from '../i18n'
import StateBlock from '../components/StateBlock.vue'
import Icon from '../components/Icon.vue'

const s = useSession()
const toast = useToast()
const { t } = useI18n()
const users = useAsync(() => api.listUsers())
const keys = useAsync(() => api.listApiKeys())
const roles: Role[] = ['admin', 'operator', 'viewer']

const draft = ref<UserInput | null>(null)
const confirmDel = ref<number | null>(null)
const newKey = ref<{ name: string; scope: ApiKey['scope'] } | null>(null)
const revealed = ref<string | null>(null)

async function create(): Promise<void> {
  const d = draft.value
  if (!d || d.username.length < 3 || (d.password ?? '').length < 8) return
  try {
    await api.createUser(d)
    draft.value = null
    toast.push(t('users.created'), 'ok')
    await users.run()
  } catch (e) {
    toast.push(errorText(e), 'due')
  }
}
async function setRole(id: number, role: Role): Promise<void> {
  try {
    await api.updateUser(id, { role })
    await users.run()
  } catch (e) {
    toast.push(errorText(e), 'due')
  }
}
async function setLang(id: number, language: Lang): Promise<void> {
  try {
    await api.updateUser(id, { language })
    await users.run()
  } catch (e) {
    toast.push(errorText(e), 'due')
  }
}
async function remove(id: number): Promise<void> {
  try {
    await api.deleteUser(id)
    confirmDel.value = null
    await users.run()
  } catch (e) {
    toast.push(errorText(e), 'due')
  }
}
async function createKey(): Promise<void> {
  if (!newKey.value?.name) return
  try {
    const k = await api.createApiKey(newKey.value)
    revealed.value = k.key ?? null
    newKey.value = null
    await keys.run()
  } catch (e) {
    toast.push(errorText(e), 'due')
  }
}
async function removeKey(id: number): Promise<void> {
  try {
    await api.deleteApiKey(id)
    await keys.run()
  } catch (e) {
    toast.push(errorText(e), 'due')
  }
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div class="spacer"><h1>{{ t('users.title') }}</h1><p class="page-subtitle">{{ t('workspace.users') }}</p></div>
      <button class="btn btn-primary" type="button" @click="draft = { username: '', password: '', role: 'operator', language: s.lang }"><Icon name="plus" :size="16" />{{ t('users.add') }}</button>
    </div>
    <form v-if="draft" class="panel form" @submit.prevent="create">
      <div class="grid-form">
        <label class="field"><span>{{ t('login.username') }}</span><input v-model="draft.username" class="input" autocomplete="off" /></label>
        <label class="field"><span>{{ t('login.password') }}</span><input v-model="draft.password" class="input" type="password" autocomplete="new-password" /><span class="hint">{{ t('setup.password_rule') }}</span></label>
        <label class="field"><span>{{ t('users.role') }}</span><select v-model="draft.role" class="select"><option v-for="r in roles" :key="r" :value="r">{{ t(`enum.role.${r}`) }}</option></select></label>
        <label class="field"><span>{{ t('shell.language') }}</span><select v-model="draft.language" class="select"><option v-for="l in LANGS" :key="l.code" :value="l.code">{{ l.name }}</option></select></label>
      </div>
      <p class="small muted">{{ t('users.roles_hint') }}</p>
      <div class="actions">
        <button class="btn btn-primary" type="submit" :disabled="draft.username.length < 3 || (draft.password ?? '').length < 8">{{ t('users.add') }}</button>
        <button class="btn btn-quiet" type="button" @click="draft = null">{{ t('common.cancel') }}</button>
      </div>
    </form>
    <StateBlock :loading="users.loading.value && !users.data.value" :error="users.error.value" :empty="!!users.data.value && !users.data.value.length" :rows="4" @retry="users.run()">
      <div class="table-wrap">
        <table class="table">
          <thead><tr><th>{{ t('login.username') }}</th><th>{{ t('users.role') }}</th><th>{{ t('shell.language') }}</th><th /></tr></thead>
          <tbody>
            <tr v-for="u in users.data.value ?? []" :key="u.id">
              <td><b>{{ u.username }}</b> <span v-if="u.id === s.user?.id" class="small muted">({{ t('users.you') }})</span></td>
              <td>
                <select class="select role" :value="u.role" :disabled="u.id === s.user?.id" :aria-label="t('users.role')" @change="setRole(u.id, ($event.target as HTMLSelectElement).value as Role)">
                  <option v-for="r in roles" :key="r" :value="r">{{ t(`enum.role.${r}`) }}</option>
                </select>
              </td>
              <td>
                <select class="select role" :value="u.language" :aria-label="t('shell.language')" @change="setLang(u.id, ($event.target as HTMLSelectElement).value as Lang)">
                  <option v-for="l in LANGS" :key="l.code" :value="l.code">{{ l.label }}</option>
                </select>
              </td>
              <td class="acts">
                <template v-if="u.id !== s.user?.id">
                  <template v-if="confirmDel === u.id">
                    <button class="btn btn-s btn-danger" type="button" @click="remove(u.id)">{{ t('common.delete') }}</button>
                    <button class="btn btn-s btn-quiet" type="button" @click="confirmDel = null">{{ t('common.cancel') }}</button>
                  </template>
                  <button v-else class="btn btn-s btn-icon btn-quiet btn-danger" type="button" :aria-label="t('common.delete')" @click="confirmDel = u.id"><Icon name="trash" :size="14" /></button>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </StateBlock>

    <section class="section">
      <div class="sec-row">
        <h2>{{ t('users.keys') }}</h2>
        <button class="btn btn-s" type="button" @click="newKey = { name: '', scope: 'read' }"><Icon name="key" :size="14" />{{ t('users.add_key') }}</button>
      </div>
      <p class="small muted">{{ t('users.keys_hint') }}</p>
      <form v-if="newKey" class="panel form" @submit.prevent="createKey">
        <div class="grid-form">
          <label class="field"><span>{{ t('alerts.name') }}</span><input v-model="newKey.name" class="input" /></label>
          <label class="field"><span>{{ t('users.scope') }}</span>
            <select v-model="newKey.scope" class="select"><option value="read">{{ t('users.scope_read') }}</option><option value="ingest">{{ t('users.scope_ingest') }}</option></select>
          </label>
        </div>
        <div class="actions">
          <button class="btn btn-primary" type="submit" :disabled="!newKey.name">{{ t('users.add_key') }}</button>
          <button class="btn btn-quiet" type="button" @click="newKey = null">{{ t('common.cancel') }}</button>
        </div>
      </form>
      <div v-if="revealed" class="panel reveal" role="status">
        <p class="small"><b>{{ t('users.key_once') }}</b></p>
        <code class="mono">{{ revealed }}</code>
        <button class="btn btn-s" type="button" @click="revealed = null">{{ t('common.close') }}</button>
      </div>
      <StateBlock :loading="keys.loading.value && !keys.data.value" :error="keys.error.value" :empty="!!keys.data.value && !keys.data.value.length" :empty-title="t('users.no_keys')" icon="key" :rows="2" @retry="keys.run()">
        <div class="table-wrap">
          <table class="table">
            <thead><tr><th>{{ t('alerts.name') }}</th><th>{{ t('users.scope') }}</th><th>{{ t('users.created_at') }}</th><th>{{ t('users.last_used') }}</th><th /></tr></thead>
            <tbody>
              <tr v-for="k in keys.data.value ?? []" :key="k.id">
                <td>{{ k.name }}</td>
                <td>{{ k.scope === 'read' ? t('users.scope_read') : t('users.scope_ingest') }}</td>
                <td class="mono small">{{ formatDateTime(k.created_ts) }}</td>
                <td class="mono small">{{ k.last_used_ts ? formatDateTime(k.last_used_ts) : '—' }}</td>
                <td class="acts"><button class="btn btn-s btn-quiet btn-danger" type="button" @click="removeKey(k.id)">{{ t('users.revoke') }}</button></td>
              </tr>
            </tbody>
          </table>
        </div>
      </StateBlock>
    </section>
  </div>
</template>

<style scoped>
.form {
  display: flex;
  flex-direction: column;
  gap: 12px;
  padding: 14px;
  margin-bottom: 12px;
}
.role {
  width: auto;
  min-height: var(--control-h-s);
  padding-top: 4px;
  padding-bottom: 4px;
}
.acts {
  text-align: right;
  white-space: nowrap;
}
.sec-row {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  margin-bottom: 4px;
}
.section > .small {
  margin-bottom: 10px;
}
.reveal {
  display: flex;
  flex-wrap: wrap;
  align-items: center;
  gap: 8px 12px;
  padding: 10px 14px;
  margin-bottom: 12px;
  border-color: var(--accent-line);
}
.reveal code {
  overflow-wrap: anywhere;
}
</style>
