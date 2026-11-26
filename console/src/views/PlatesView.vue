<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { PlateCategory, PlateEntry } from '../api/types'
import { useSession } from '../stores/session'
import { useToast } from '../stores/toast'
import { errorText, useAsync } from '../lib/useAsync'
import { useWords } from '../lib/words'
import { isValidPlate, normalizePlate } from '../lib/plate'
import { formatDate, dayStart } from '../lib/format'
import StateBlock from '../components/StateBlock.vue'
import PlateText from '../components/PlateText.vue'
import Icon from '../components/Icon.vue'

const s = useSession()
const toast = useToast()
const { t } = useI18n()
const { en } = useWords()
const search = ref('')
const cat = ref('')
const q = useAsync(() => api.plates({ q: search.value || undefined, category: cat.value || undefined }))
let timer: number | undefined
watch(search, () => {
  window.clearTimeout(timer)
  timer = window.setTimeout(() => void q.run(), 250)
})
watch(cat, () => void q.run())

const YL: PlateCategory[] = ['taxi', 'route', 'municipal', 'emergency']
const PK: PlateCategory[] = ['subscriber', 'resident', 'disabled', 'staff']
const all: PlateCategory[] = [...YL, ...PK, 'blacklist']

type Draft = Omit<PlateEntry, 'id'> & { id?: number }
const editing = ref<Draft | null>(null)
const busy = ref(false)
const confirmDel = ref<number | null>(null)
const plateErr = computed(() => (editing.value && editing.value.plate && !isValidPlate(normalizePlate(editing.value.plate)) ? t('plate.invalid') : null))

function startNew(): void {
  editing.value = { plate: '', owner: '', category: 'subscriber', valid_from: null, valid_to: null, note: '' }
}
async function save(): Promise<void> {
  const d = editing.value
  if (!d || !d.plate || plateErr.value) return
  busy.value = true
  try {
    const body = { ...d, plate: normalizePlate(d.plate) }
    delete body.id
    if (d.id) await api.updatePlate(d.id, body)
    else await api.createPlate(body)
    editing.value = null
    toast.push(t('plates.saved'), 'ok')
    await q.run()
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    busy.value = false
  }
}
async function remove(id: number): Promise<void> {
  try {
    await api.deletePlate(id)
    confirmDel.value = null
    await q.run()
  } catch (e) {
    toast.push(errorText(e), 'due')
  }
}
function expired(p: PlateEntry): boolean {
  return !!p.valid_to && dayStart(p.valid_to) + 86400 < Date.now() / 1000
}
function group(c: PlateCategory): string {
  return YL.includes(c) ? 'yl' : PK.includes(c) ? 'pk' : 'bl'
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <h1>{{ t('plates.title') }}</h1>
      <a class="btn" :href="api.platesExportUrl()" target="_blank" rel="noopener"><Icon name="download" :size="16" />{{ t('common.export_csv') }}</a>
      <RouterLink v-if="s.canAct" to="/plates/import" class="btn"><Icon name="upload" :size="16" />{{ t('plates.import') }}</RouterLink>
      <button v-if="s.canAct" class="btn btn-primary" type="button" @click="startNew"><Icon name="plus" :size="16" />{{ t('plates.add') }}</button>
    </div>
    <p class="muted small intro">{{ t('plates.intro') }}</p>
    <div class="toolbar">
      <label class="field"><span>{{ t('common.search') }}</span><input v-model="search" class="input" type="search" :placeholder="t('plates.search_ph')" /></label>
      <label class="field"><span>{{ t('plates.category') }}</span>
        <select v-model="cat" class="select">
          <option value="">{{ t('common.all') }}</option>
          <optgroup :label="t('module.yellow_line')"><option v-for="c in YL" :key="c" :value="c">{{ en('category', c) }}</option></optgroup>
          <optgroup :label="t('module.parking')"><option v-for="c in PK" :key="c" :value="c">{{ en('category', c) }}</option></optgroup>
          <option value="blacklist">{{ en('category', 'blacklist') }}</option>
        </select>
      </label>
    </div>

    <form v-if="editing" class="editor panel" @submit.prevent="save">
      <h2>{{ editing.id ? t('plates.edit') : t('plates.add') }}</h2>
      <div class="grid-form">
        <label class="field"><span>{{ t('common.plate') }}</span>
          <input v-model="editing.plate" class="input plate-in" :placeholder="t('plate.placeholder')" :aria-invalid="!!plateErr" />
          <span v-if="plateErr" class="err-text">{{ plateErr }}</span>
          <span v-else-if="editing.plate" class="hint">{{ t('plates.will_save_as') }} <PlateText :plate="normalizePlate(editing.plate)" size="s" /></span>
        </label>
        <label class="field"><span>{{ t('plates.owner') }}</span><input v-model="editing.owner" class="input" /></label>
        <label class="field"><span>{{ t('plates.category') }}</span>
          <select v-model="editing.category" class="select"><option v-for="c in all" :key="c" :value="c">{{ en('category', c) }}</option></select>
        </label>
        <label class="field"><span>{{ t('plates.valid_from') }}</span><input v-model="editing.valid_from" class="input" type="date" /></label>
        <label class="field"><span>{{ t('plates.valid_to') }}</span><input v-model="editing.valid_to" class="input" type="date" /></label>
        <label class="field"><span>{{ t('plates.note') }}</span><input v-model="editing.note" class="input" /></label>
      </div>
      <div class="actions">
        <button class="btn btn-primary" type="submit" :disabled="busy || !editing.plate || !!plateErr">{{ t('common.save') }}</button>
        <button class="btn btn-quiet" type="button" @click="editing = null">{{ t('common.cancel') }}</button>
      </div>
    </form>

    <StateBlock
      :loading="q.loading.value && !q.data.value"
      :error="q.error.value"
      :empty="!!q.data.value && !q.data.value.length"
      :empty-title="search || cat ? t('plates.none_found') : t('plates.empty')"
      :empty-text="search || cat ? undefined : t('plates.empty_text')"
      @retry="q.run()"
    >
      <template #empty-action>
        <RouterLink v-if="!search && !cat" to="/plates/import" class="btn">{{ t('plates.import') }}</RouterLink>
      </template>
      <div class="table-wrap">
        <table class="table">
          <thead>
            <tr>
              <th>{{ t('common.plate') }}</th>
              <th>{{ t('plates.owner') }}</th>
              <th>{{ t('plates.category') }}</th>
              <th>{{ t('plates.valid') }}</th>
              <th>{{ t('plates.note') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-for="p in q.data.value ?? []" :key="p.id">
              <td><PlateText :plate="p.plate" size="s" /></td>
              <td>{{ p.owner }}</td>
              <td><span class="chip plain" :class="`g-${group(p.category)}`">{{ en('category', p.category) }}</span></td>
              <td class="num small" :class="{ expired: expired(p) }">
                {{ p.valid_from ? formatDate(dayStart(p.valid_from)) : '…' }} – {{ p.valid_to ? formatDate(dayStart(p.valid_to)) : t('plates.open_ended') }}
              </td>
              <td class="small muted">{{ p.note }}</td>
              <td class="acts">
                <template v-if="s.canAct">
                  <template v-if="confirmDel === p.id">
                    <button class="btn btn-s btn-danger" type="button" @click="remove(p.id)">{{ t('common.delete') }}</button>
                    <button class="btn btn-s btn-quiet" type="button" @click="confirmDel = null">{{ t('common.cancel') }}</button>
                  </template>
                  <template v-else>
                    <button class="btn btn-s btn-icon" type="button" :aria-label="t('common.edit')" @click="editing = { ...p }"><Icon name="edit" :size="14" /></button>
                    <button class="btn btn-s btn-icon btn-quiet btn-danger" type="button" :aria-label="t('common.delete')" @click="confirmDel = p.id"><Icon name="trash" :size="14" /></button>
                  </template>
                </template>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
    </StateBlock>
  </div>
</template>

<style scoped>
.intro {
  margin: -6px 0 12px;
  max-width: 80ch;
}
.editor {
  padding: 14px;
  margin-bottom: 14px;
  display: flex;
  flex-direction: column;
  gap: 12px;
}
.plate-in {
  font-family: var(--font-plate);
  text-transform: uppercase;
}
.g-bl {
  color: var(--due);
  border-color: var(--due);
}
.expired {
  color: var(--due);
}
.acts {
  text-align: right;
  white-space: nowrap;
}
.acts .btn + .btn {
  margin-left: 4px;
}
</style>
