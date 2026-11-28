<script setup lang="ts">
import { computed, onBeforeUnmount, onMounted, ref, watch } from 'vue'
import { onBeforeRouteLeave } from 'vue-router'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { Zone, ZoneKind } from '../api/types'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { useToast } from '../stores/toast'
import { errorText, useAsync } from '../lib/useAsync'
import { ALL_KINDS } from '../lib/zones'
import GeometryEditor from '../components/GeometryEditor.vue'
import StateBlock from '../components/StateBlock.vue'
import Icon from '../components/Icon.vue'

const props = defineProps<{ id: string }>()
const live = useLive()
const s = useSession()
const toast = useToast()
const { t } = useI18n()
const cid = computed(() => Number(props.id))
const cam = computed(() => live.byId.get(cid.value))
const zones = ref<Zone[]>([])
const saved = ref('[]')
const saving = ref(false)
const imageUrl = ref('')
const copyTo = ref<number | ''>('')
const copying = ref(false)
const editor = ref<InstanceType<typeof GeometryEditor> | null>(null)
const settings = useAsync(() => api.settings())

const load = useAsync(async () => {
  const z = await api.getZones(cid.value)
  zones.value = z
  saved.value = JSON.stringify(z)
  imageUrl.value = api.snapshotUrl(cid.value, Date.now())
  editor.value?.resetHistory()
  return z
})
watch(cid, () => void load.run())

const dirty = computed(() => JSON.stringify(zones.value) !== saved.value)
const kinds = computed<ZoneKind[]>(() => {
  const m = cam.value?.modules ?? []
  return ALL_KINDS.filter((k) => (k.startsWith('yellow') ? m.includes('yellow_line') : k === 'space' || k === 'gate' ? m.includes('parking') : true))
})
const defaults = computed(() => {
  const yl = settings.data.value?.yl
  return yl ? { yellow_1_4: yl.grace_1_4, yellow_1_10: yl.limit_1_10, yellow_1_17: yl.grace_1_17 } : {}
})
const otherCams = computed(() => live.cameras.filter((c) => c.id !== cid.value))

async function save(): Promise<void> {
  saving.value = true
  try {
    const body = zones.value.map((z) => ({ ...z, id: z.id > 0 ? z.id : 0, camera_id: cid.value }))
    const res = await api.putZones(cid.value, body)
    zones.value = res
    saved.value = JSON.stringify(res)
    await live.loadZones(cid.value)
    toast.push(t('geom.saved', { n: res.length }), 'ok')
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    saving.value = false
  }
}

async function copy(): Promise<void> {
  if (!copyTo.value) return
  if (dirty.value) await save()
  copying.value = true
  try {
    await api.copyZones(cid.value, copyTo.value)
    await live.loadZones(copyTo.value)
    toast.push(t('geom.copied', { name: live.byId.get(copyTo.value)?.name ?? '' }), 'ok')
    copyTo.value = ''
  } catch (e) {
    toast.push(errorText(e), 'due')
  } finally {
    copying.value = false
  }
}

function refreshSnapshot(): void {
  // a nonce, not the 5 s bucket: a second click within 5 s must still fetch a new frame
  imageUrl.value = api.snapshotUrl(cid.value, Date.now())
}

function onKey(e: KeyboardEvent): void {
  if ((e.ctrlKey || e.metaKey) && e.key.toLowerCase() === 's') {
    e.preventDefault()
    if (dirty.value && s.canAct) void save()
  }
}
function beforeUnload(e: BeforeUnloadEvent): void {
  if (dirty.value) e.preventDefault()
}
onMounted(() => {
  window.addEventListener('keydown', onKey)
  window.addEventListener('beforeunload', beforeUnload)
})
onBeforeUnmount(() => {
  window.removeEventListener('keydown', onKey)
  window.removeEventListener('beforeunload', beforeUnload)
})
onBeforeRouteLeave(() => (dirty.value ? window.confirm(t('geom.leave_q')) : true))
</script>

<template>
  <div class="page geo">
    <div class="page-head">
      <div class="title">
        <RouterLink :to="`/cameras/${id}`" class="small muted back"><Icon name="left" :size="14" />{{ cam?.name ?? t('nav.cameras') }}</RouterLink>
        <h1>{{ t('geom.title') }}</h1>
      </div>
      <span v-if="dirty" class="chip warn">{{ t('geom.unsaved') }}</span>
      <span v-else-if="load.data.value" class="chip ok">{{ t('geom.all_saved') }}</span>
      <button class="btn" type="button" @click="refreshSnapshot"><Icon name="refresh" :size="16" />{{ t('geom.new_snapshot') }}</button>
      <button class="btn btn-primary" type="button" :disabled="!dirty || saving || !s.canAct" @click="save">
        {{ saving ? t('common.saving') : t('common.save') }} <kbd>Ctrl S</kbd>
      </button>
    </div>
    <StateBlock :loading="load.loading.value && !load.data.value" :error="load.error.value" shape="frame" @retry="load.run()">
      <GeometryEditor
        ref="editor"
        v-model:zones="zones"
        :image-url="imageUrl"
        :camera-id="cid"
        :kinds="kinds"
        :defaults="defaults"
      />
      <section class="copy">
        <h3>{{ t('geom.copy_title') }}</h3>
        <p class="small muted">{{ t('geom.copy_hint') }}</p>
        <div class="actions">
          <select v-model="copyTo" class="select copy-sel" :aria-label="t('geom.copy_target')">
            <option value="">{{ t('geom.copy_target') }}</option>
            <option v-for="c in otherCams" :key="c.id" :value="c.id">{{ c.name }}</option>
          </select>
          <button class="btn" type="button" :disabled="!copyTo || copying || !s.canAct" @click="copy">
            <Icon name="copy" :size="16" />{{ copying ? t('common.saving') : t('geom.copy_run') }}
          </button>
        </div>
      </section>
    </StateBlock>
  </div>
</template>

<style scoped>
.title {
  margin-right: auto;
}
.back {
  display: inline-flex;
  align-items: center;
  gap: 2px;
  text-decoration: none;
}
.copy {
  margin-top: 18px;
  padding-top: 14px;
  border-top: 1px solid var(--line);
  max-width: 640px;
}
.copy .actions {
  margin-top: 8px;
}
.copy-sel {
  width: auto;
  min-width: 240px;
}
</style>
