<script setup lang="ts">
import { computed, ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { ImportPreview, ImportResult } from '../api/types'
import { errorText } from '../lib/useAsync'
import { isValidPlate, normalizePlate } from '../lib/plate'
import Icon from '../components/Icon.vue'

const { t } = useI18n()
const FIELDS = ['plate', 'owner', 'category', 'valid_from', 'valid_to', 'note'] as const
const CATS = ['taxi', 'route', 'municipal', 'emergency', 'subscriber', 'resident', 'disabled', 'staff', 'blacklist']

const step = ref<1 | 2 | 3>(1)
const file = ref<File | null>(null)
const preview = ref<ImportPreview | null>(null)
const mapping = ref<Record<string, string | null>>({})
const busy = ref(false)
const error = ref<string | null>(null)
const result = ref<ImportResult | null>(null)
const dragOver = ref(false)

async function choose(f: File | null | undefined): Promise<void> {
  if (!f) return
  error.value = null
  if (!/\.(csv|xlsx|xls|txt)$/i.test(f.name)) {
    error.value = t('import.bad_type')
    return
  }
  file.value = f
  busy.value = true
  try {
    preview.value = await api.importPreview(f)
    mapping.value = { ...preview.value.suggested_mapping }
    step.value = 2
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
function onDrop(e: DragEvent): void {
  dragOver.value = false
  void choose(e.dataTransfer?.files[0])
}

// Per-row check of the sample with the current mapping, so problems show before importing.
function colIndex(field: string): number {
  const c = mapping.value[field]
  return c && preview.value ? preview.value.columns.indexOf(c) : -1
}
const sampleChecks = computed(() => (preview.value?.sample_rows ?? []).map((r) => {
  const get = (f: string) => (colIndex(f) >= 0 ? r[colIndex(f)] ?? '' : '')
  const plate = normalizePlate(get('plate'))
  const issues: string[] = []
  if (!plate) issues.push(t('import.e_no_plate'))
  else if (!isValidPlate(plate)) issues.push(t('import.e_bad_plate'))
  const c = get('category').toLowerCase()
  if (c && !CATS.includes(c)) issues.push(t('import.e_bad_cat', { c: get('category') }))
  return { plate, issues }
}))
const okCount = computed(() => sampleChecks.value.filter((x) => !x.issues.length).length)

async function run(): Promise<void> {
  if (!file.value || !mapping.value.plate) return
  busy.value = true
  error.value = null
  try {
    result.value = await api.importPlates(file.value, mapping.value)
    step.value = 3
  } catch (e) {
    error.value = errorText(e)
  } finally {
    busy.value = false
  }
}
function restart(): void {
  step.value = 1
  file.value = null
  preview.value = null
  result.value = null
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <h1>{{ t('plates.import') }}</h1>
      <RouterLink to="/plates" class="btn btn-quiet">{{ t('plates.title') }}</RouterLink>
    </div>
    <ol class="crumbs small">
      <li :class="{ on: step === 1 }">1 · {{ t('import.s_file') }}</li>
      <li :class="{ on: step === 2 }">2 · {{ t('import.s_map') }}</li>
      <li :class="{ on: step === 3 }">3 · {{ t('import.s_result') }}</li>
    </ol>

    <section v-if="step === 1" class="pane">
      <label
        class="drop"
        :class="{ over: dragOver }"
        @dragover.prevent="dragOver = true"
        @dragleave="dragOver = false"
        @drop.prevent="onDrop"
      >
        <Icon name="file" :size="28" />
        <b>{{ busy ? t('import.reading') : t('import.drop') }}</b>
        <span class="small muted">{{ t('import.formats') }}</span>
        <input type="file" accept=".csv,.xlsx,.xls,.txt" class="sr-only" @change="choose(($event.target as HTMLInputElement).files?.[0])" />
      </label>
      <p v-if="error" class="err-text" role="alert">{{ error }}</p>
      <div class="sample small muted">
        <p>{{ t('import.example') }}</p>
        <pre class="mono">plate;owner;category;valid_from;valid_to;note
512HKM20;Серікбаев Т.;subscriber;01.12.2026;31.12.2026;
333TAX20;ЖШС «Ұлытау Такси»;taxi;;;</pre>
      </div>
    </section>

    <section v-else-if="step === 2 && preview" class="pane">
      <p class="small muted">{{ file?.name }} · {{ t('import.columns_n', { n: preview.columns.length }) }}</p>
      <h2>{{ t('import.s_map') }}</h2>
      <div class="grid-form">
        <label v-for="fl in FIELDS" :key="fl" class="field">
          <span>{{ t(`import.f_${fl}`) }}<template v-if="fl === 'plate'"> *</template></span>
          <select v-model="mapping[fl]" class="select" :aria-invalid="fl === 'plate' && !mapping[fl]">
            <option :value="null">{{ t('import.skip') }}</option>
            <option v-for="c in preview.columns" :key="c" :value="c">{{ c }}</option>
          </select>
        </label>
      </div>
      <h3>{{ t('import.preview') }}</h3>
      <p class="small muted">{{ t('import.preview_hint', { ok: okCount, n: sampleChecks.length }) }}</p>
      <div class="table-wrap">
        <table class="table small">
          <thead>
            <tr>
              <th>#</th>
              <th v-for="c in preview.columns" :key="c">
                {{ c }}
                <span v-if="Object.entries(mapping).find(([, v]) => v === c)" class="chip accent plain">{{ t(`import.f_${Object.entries(mapping).find(([, v]) => v === c)![0]}`) }}</span>
              </th>
              <th>{{ t('import.check') }}</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="(r, i) in preview.sample_rows" :key="i" :class="{ bad: sampleChecks[i].issues.length }">
              <td class="num muted">{{ i + 2 }}</td>
              <td v-for="(cell, j) in r" :key="j">{{ cell }}</td>
              <td>
                <span v-if="!sampleChecks[i].issues.length" class="chip ok">{{ sampleChecks[i].plate }}</span>
                <span v-else class="err-text">{{ sampleChecks[i].issues.join('; ') }}</span>
              </td>
            </tr>
          </tbody>
        </table>
      </div>
      <p class="hint">{{ t('import.dupes') }}</p>
      <p v-if="error" class="err-text" role="alert">{{ error }}</p>
      <div class="actions">
        <button class="btn" type="button" @click="restart">{{ t('wizard.back') }}</button>
        <button class="btn btn-primary" type="button" :disabled="busy || !mapping.plate" @click="run">{{ busy ? t('import.importing') : t('import.run') }}</button>
      </div>
    </section>

    <section v-else-if="result" class="pane">
      <h2>{{ t('import.done') }}</h2>
      <p class="num totals">
        <span class="chip ok">{{ t('import.inserted', { n: result.inserted }) }}</span>
        <span class="chip plain">{{ t('import.updated', { n: result.updated }) }}</span>
        <span class="chip" :class="result.errors.length ? 'due' : 'off'">{{ t('import.errors', { n: result.errors.length }) }}</span>
      </p>
      <div v-if="result.errors.length" class="table-wrap">
        <table class="table small">
          <thead><tr><th>{{ t('import.row') }}</th><th>{{ t('import.problem') }}</th></tr></thead>
          <tbody>
            <tr v-for="e in result.errors" :key="e.row"><td class="num">{{ e.row }}</td><td>{{ e.message }}</td></tr>
          </tbody>
        </table>
      </div>
      <div class="actions">
        <RouterLink to="/plates" class="btn btn-primary">{{ t('plates.title') }}</RouterLink>
        <button class="btn" type="button" @click="restart">{{ t('import.another') }}</button>
      </div>
    </section>
  </div>
</template>

<style scoped>
.crumbs {
  display: flex;
  gap: 16px;
  list-style: none;
  margin: 0 0 12px;
  padding: 0;
  color: var(--muted);
  font-weight: 600;
}
.crumbs .on {
  color: var(--ink);
  text-decoration: underline;
  text-decoration-color: var(--accent);
  text-decoration-thickness: 3px;
  text-underline-offset: 6px;
}
.pane {
  display: flex;
  flex-direction: column;
  gap: 12px;
  max-width: 1100px;
}
.drop {
  display: flex;
  flex-direction: column;
  align-items: center;
  gap: 6px;
  padding: 36px 16px;
  border: 1.5px dashed var(--line-strong);
  border-radius: var(--r-m);
  background: var(--surface);
  cursor: pointer;
  text-align: center;
}
.drop.over,
.drop:focus-within {
  border-color: var(--accent-line);
  background: var(--accent-soft);
}
pre {
  margin: 6px 0 0;
  padding: 8px;
  border-radius: var(--r-s);
  background: var(--sunken);
  overflow-x: auto;
}
tr.bad td {
  background: color-mix(in srgb, var(--due) 8%, transparent);
}
.totals {
  display: flex;
  gap: 8px;
  flex-wrap: wrap;
}
</style>
