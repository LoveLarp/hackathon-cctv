<script setup lang="ts">
import { computed, ref, watch } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { Tariff } from '../api/types'
import { useSession } from '../stores/session'
import { useToast } from '../stores/toast'
import { errorText, useAsync } from '../lib/useAsync'
import { dayStart, formatKzt, isoDay } from '../lib/format'
import { estimateAmount } from '../lib/tariff'
import { useWords } from '../lib/words'
import ParkingTabs from '../components/ParkingTabs.vue'
import StateBlock from '../components/StateBlock.vue'

const s = useSession()
const toast = useToast()
const { t } = useI18n()
const { duration, en } = useWords()
const q = useAsync(() => api.tariff())
const settings = useAsync(() => api.settings())
const form = ref<Tariff | null>(null)
watch(() => q.data.value, (v) => (form.value = v ? structuredClone(v) : null), { immediate: true })
const dirty = computed(() => !!form.value && JSON.stringify(form.value) !== JSON.stringify(q.data.value))
const saving = ref(false)
const cats = ['subscriber', 'resident', 'disabled', 'staff']

async function save(): Promise<void> {
  if (!form.value) return
  saving.value = true
  try {
    q.data.value = await api.putTariff(form.value)
    toast.push(t('tariff.saved'), 'ok')
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    saving.value = false
  }
}

// Worked examples, all starting today at the given local time.
const today = dayStart(isoDay(Date.now() / 1000))
const examples = computed(() => {
  const f = form.value
  if (!f) return []
  const cases: [string, number][] = [['09:00', 10 * 60], ['09:00', 14 * 60 + 59], ['09:00', 15 * 60 + 1], ['09:00', 3600], ['09:00', 2 * 3600 + 600], ['21:30', 3 * 3600], ['20:00', 12 * 3600]]
  return cases.map(([start, dur]) => {
    const [h, m] = start.split(':').map(Number)
    const from = today + h * 3600 + m * 60
    return { start, dur, base: estimateAmount(f, from, from + dur), resident: estimateAmount(f, from, from + dur, 'resident') }
  })
})
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div class="spacer"><h1>{{ t('nav.tariff') }}</h1><p class="page-subtitle">{{ t('workspace.tariff') }}</p></div>
      <span v-if="dirty" class="chip warn">{{ t('geom.unsaved') }}</span>
      <button class="btn btn-primary" type="button" :disabled="!dirty || saving || !s.isAdmin" @click="save">{{ saving ? t('common.saving') : t('common.save') }}</button>
    </div>
    <ParkingTabs />
    <StateBlock :loading="q.loading.value && !q.data.value" :error="q.error.value" @retry="q.run()">
      <div v-if="form" class="cols">
        <form class="tariff surface-card" @submit.prevent="save">
          <fieldset>
            <legend>{{ t('tariff.grace_title') }}</legend>
            <div class="grid-form">
              <label class="field"><span>{{ t('tariff.grace_min') }}</span><input v-model.number="form.grace_min" class="input num" type="number" min="0" max="120" /></label>
              <label class="field"><span>{{ t('tariff.charge_from') }}</span>
                <select v-model="form.charge_from" class="select">
                  <option value="arrival">{{ t('tariff.from_arrival') }}</option>
                  <option value="after_grace">{{ t('tariff.from_grace') }}</option>
                </select>
              </label>
            </div>
            <p class="hint">{{ t('tariff.grace_hint', { n: form.grace_min }) }}</p>
          </fieldset>
          <fieldset>
            <legend>{{ t('tariff.rates') }}</legend>
            <div class="grid-form">
              <label class="field"><span>{{ t('tariff.unit') }}</span>
                <select v-model="form.unit" class="select">
                  <option value="started_hour">{{ t('tariff.started_hour') }}</option>
                  <option value="hour">{{ t('tariff.per_hour') }}</option>
                </select>
              </label>
              <label class="field"><span>{{ t('tariff.day_rate') }}</span><input v-model.number="form.day_rate" class="input num" type="number" min="0" step="10" /></label>
              <label class="field"><span>{{ t('tariff.night_rate') }}</span><input v-model.number="form.night_rate" class="input num" type="number" min="0" step="10" /></label>
              <label class="field"><span>{{ t('tariff.night_from') }}</span><input v-model="form.night_from" class="input num" type="time" /></label>
              <label class="field"><span>{{ t('tariff.night_to') }}</span><input v-model="form.night_to" class="input num" type="time" /></label>
              <label class="field"><span>{{ t('tariff.daily_cap') }}</span><input v-model.number="form.daily_cap" class="input num" type="number" min="0" step="100" /></label>
            </div>
            <p class="hint">{{ t('tariff.tz', { tz: form.tz }) }}</p>
          </fieldset>
          <fieldset>
            <legend>{{ t('tariff.discounts') }}</legend>
            <p class="hint">{{ t('tariff.discounts_hint') }}</p>
            <div class="grid-form">
              <label v-for="c in cats" :key="c" class="field">
                <span>{{ en('category', c) }}</span>
                <select v-model.number="form.category_rules[c]" class="select">
                  <option :value="0">{{ t('tariff.free') }}</option>
                  <option :value="0.5">{{ t('tariff.half') }}</option>
                  <option :value="1">{{ t('tariff.full') }}</option>
                </select>
              </label>
            </div>
          </fieldset>
          <p class="small muted">{{ t('tariff.unpaid_fine', { kzt: formatKzt(settings.data.value?.mrp_kzt ?? 4325) }) }}</p>
        </form>

        <section class="examples surface-card">
          <h2>{{ t('tariff.examples') }}</h2>
          <p class="small muted">{{ t('tariff.examples_hint') }}</p>
          <div class="table-wrap"><table class="table num">
            <thead>
              <tr><th>{{ t('pk.entry') }}</th><th>{{ t('pk.duration') }}</th><th class="r">{{ t('tariff.regular') }}</th><th class="r">{{ en('category', 'resident') }}</th></tr>
            </thead>
            <tbody>
              <tr v-for="ex in examples" :key="`${ex.start}-${ex.dur}`">
                <td>{{ ex.start }}</td>
                <td>{{ duration(ex.dur) }}</td>
                <td class="r"><b>{{ formatKzt(ex.base) }}</b></td>
                <td class="r">{{ formatKzt(ex.resident) }}</td>
              </tr>
            </tbody>
          </table></div>
        </section>
      </div>
    </StateBlock>
  </div>
</template>

<style scoped>
.cols {
  display: grid;
  grid-template-columns: minmax(0, 1fr) minmax(0, 420px);
  gap: 24px;
  align-items: start;
}
.tariff {
  display: flex;
  flex-direction: column;
  gap: 18px;
}
fieldset {
  margin: 0;
  padding: 0;
  border: 0;
  display: flex;
  flex-direction: column;
  gap: 10px;
}
legend {
  font-weight: 650;
  font-size: var(--fs-l);
  padding: 0 0 8px;
}
.examples h2 {
  margin-bottom: 4px;
}
.examples .table-wrap { margin-top: 12px; }
.examples .table {
  margin-top: 10px;
}
@media (max-width: 960px) {
  .cols {
    grid-template-columns: minmax(0, 1fr);
  }
}
</style>
