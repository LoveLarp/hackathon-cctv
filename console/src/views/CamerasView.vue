<script setup lang="ts">
import { ref } from 'vue'
import { useI18n } from 'vue-i18n'
import { api } from '../api'
import type { Camera } from '../api/types'
import { useLive } from '../stores/live'
import { useSession } from '../stores/session'
import { useToast } from '../stores/toast'
import { errorText } from '../lib/useAsync'
import { useWords } from '../lib/words'
import StateBlock from '../components/StateBlock.vue'
import ZoneSwatch from '../components/ZoneSwatch.vue'
import Icon from '../components/Icon.vue'
import CameraStatus from '../components/CameraStatus.vue'

const live = useLive()
const s = useSession()
const toast = useToast()
const { t } = useI18n()
const { en } = useWords()
const confirmDelete = ref<number | null>(null)

function kinds(id: number): string[] {
  return [...new Set((live.zones[id] ?? []).map((z) => z.kind))]
}
function count(id: number, kind: string): number {
  return (live.zones[id] ?? []).filter((z) => z.kind === kind).length
}

async function toggle(c: Camera): Promise<void> {
  try {
    await api.updateCamera(c.id, { enabled: !c.enabled })
    await live.loadCameras()
  } catch (e) {
    toast.push(errorText(e), 'due')
  }
}
async function remove(id: number): Promise<void> {
  try {
    await api.deleteCamera(id)
    confirmDelete.value = null
    toast.push(t('cameras.deleted'), 'ok')
    await live.loadCameras()
  } catch (e) {
    toast.push(errorText(e), 'due')
  }
}
</script>

<template>
  <div class="page">
    <div class="page-head">
      <div class="spacer"><h1>{{ t('nav.cameras') }}</h1><p class="page-subtitle">{{ t('workspace.cameras') }}</p></div>
      <RouterLink v-if="s.isAdmin" to="/cameras/new" class="btn btn-primary"><Icon name="plus" :size="16" />{{ t('cameras.add') }}</RouterLink>
    </div>
    <StateBlock
      :loading="live.loading && !live.loaded"
      :error="live.error"
      :empty="live.loaded && !live.cameras.length"
      :empty-title="t('wall.no_cameras')" icon="camera"
      :empty-text="t('wall.no_cameras_text')"
      @retry="live.loadCameras()"
    >
      <template v-if="s.isAdmin" #empty-action>
        <RouterLink to="/cameras/new" class="btn btn-primary">{{ t('cameras.add_first') }}</RouterLink>
      </template>
      <div class="table-wrap">
        <table class="table" role="table">
          <thead>
            <tr>
              <th>{{ t('cameras.name') }}</th>
              <th>{{ t('cameras.group') }}</th>
              <th>{{ t('cameras.modules') }}</th>
              <th>{{ t('cameras.geometry') }}</th>
              <th>{{ t('common.status') }}</th>
              <th class="r">{{ t('health.fps') }}</th>
              <th />
            </tr>
          </thead>
          <tbody>
            <tr v-for="c in live.cameras" :key="c.id">
              <td>
                <RouterLink :to="`/cameras/${c.id}`" class="cname">{{ c.name }}</RouterLink>
                <p class="small muted">{{ c.location }} · {{ c.preset ? c.preset.toUpperCase() : c.source_type.toUpperCase() }}</p>
              </td>
              <td :data-label="t('cameras.group')">{{ c.group || '—' }}</td>
              <td :data-label="t('cameras.modules')">
                <span v-for="m in c.modules" :key="m" class="chip plain mod">{{ t(`module.${m}`) }}</span>
                <span v-if="!c.modules.length" class="muted">—</span>
              </td>
              <td :data-label="t('cameras.geometry')">
                <span v-if="!kinds(c.id).length" class="muted small">{{ t('cameras.no_zones') }}</span>
                <span v-for="k in kinds(c.id)" :key="k" class="zk" :title="en('zone', k)">
                  <ZoneSwatch :kind="k" :width="22" /><span class="num small">{{ count(c.id, k) }}</span>
                </span>
              </td>
              <td>
                <CameraStatus :camera="c" />
              </td>
              <td class="r mono" :data-label="t('health.fps')">{{ c.health.state === 'online' ? c.health.fps.toFixed(1) : '—' }}</td>
              <td class="acts">
                <template v-if="confirmDelete === c.id">
                  <span class="small">{{ t('cameras.delete_q') }}</span>
                  <button class="btn btn-s btn-danger" type="button" @click="remove(c.id)">{{ t('common.delete') }}</button>
                  <button class="btn btn-s btn-quiet" type="button" @click="confirmDelete = null">{{ t('common.cancel') }}</button>
                </template>
                <template v-else>
                  <RouterLink :to="`/cameras/${c.id}/geometry`" class="btn btn-s">{{ t('cameras.draw') }}</RouterLink>
                  <template v-if="s.isAdmin">
                    <RouterLink :to="`/cameras/${c.id}/edit`" class="btn btn-s btn-icon btn-quiet" :aria-label="t('common.edit')" :title="t('common.edit')"><Icon name="edit" :size="14" /></RouterLink>
                    <button class="btn btn-s btn-quiet" type="button" @click="toggle(c)">{{ c.enabled ? t('cameras.disable') : t('cameras.enable') }}</button>
                    <button class="btn btn-s btn-icon btn-quiet btn-danger" type="button" :aria-label="t('common.delete')" :title="t('common.delete')" @click="confirmDelete = c.id"><Icon name="trash" :size="14" /></button>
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
.cname {
  font-weight: var(--weight-semibold);
  text-decoration: none;
}
.mod {
  margin-right: 4px;
}
.zk {
  display: inline-flex;
  align-items: center;
  gap: 3px;
  margin-right: 8px;
}
/* a flex <td> stops being a table cell: its border and height drift from the row */
.acts {
  text-align: right;
  white-space: nowrap;
}
.acts > * + * {
  margin-left: 6px;
}
@media (max-width: 720px) {
  .table-wrap { overflow: visible; border: 0; background: transparent; box-shadow: none; }
  .table { display: block; }
  .table thead { position: absolute; width: 1px; height: 1px; overflow: hidden; clip-path: inset(50%); }
  .table tbody { display: grid; gap: 12px; }
  .table tbody tr {
    display: grid;
    grid-template-columns: minmax(0, 1fr) minmax(96px, auto);
    gap: 10px 16px;
    padding: 16px;
    border: 1px solid var(--line);
    border-radius: var(--r-l);
    background: var(--surface);
  }
  .table tbody td { display: block; padding: 0; border: 0; text-align: left; overflow-wrap: anywhere; }
  .table tbody tr:hover td { background: transparent; }
  td:nth-child(5) { grid-area: 1 / 2; justify-self: end; }
  td[data-label]::before { display: block; content: attr(data-label); color: var(--muted); font-family: var(--font-ui); font-size: var(--fs-xs); }
  .table td.acts { display: flex; flex-wrap: wrap; grid-column: 1 / -1; gap: 6px; margin-top: 2px; padding-top: 8px; border-top: 1px solid var(--line); white-space: normal; }
  .acts > * + * { margin-left: 0; }
}
</style>
