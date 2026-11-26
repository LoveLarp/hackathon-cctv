import { defineStore } from 'pinia'
import { computed, ref, shallowRef } from 'vue'
import { api, type LiveSocket } from '../api'
import type { SocketStatus } from '../api/contract'
import type { Camera, CameraGroup, EventDTO, Health, SessionDTO, TrackDTO, Violation, YlTimer, Zone } from '../api/types'
import { errorText } from '../lib/useAsync'

/** Everything that streams: cameras and their health, tracks, yellow-zone timers, open sessions, events. */
export const useLive = defineStore('live', () => {
  const cameras = ref<Camera[]>([])
  const groups = ref<CameraGroup[]>([])
  const loading = ref(false)
  const error = ref<string | null>(null)
  const loaded = ref(false)
  const zones = ref<Record<number, Zone[]>>({})
  const tracks = shallowRef<Record<number, TrackDTO[]>>({})
  const timers = shallowRef<Record<number, YlTimer[]>>({})
  const sessions = shallowRef<Record<number, SessionDTO>>({})
  const events = shallowRef<EventDTO[]>([])
  const pending = ref<Violation[]>([])
  const pendingError = ref<string | null>(null)
  const pendingLoading = ref(false)
  const violationTick = ref(0)
  const socketStatus = ref<SocketStatus>('closed')
  let socket: LiveSocket | null = null
  const offs: (() => void)[] = []

  const byId = computed(() => new Map(cameras.value.map((c) => [c.id, c])))
  const openSessions = computed(() =>
    Object.values(sessions.value).filter((s) => !s.exit_ts).sort((a, b) => b.entry_ts - a.entry_ts))
  const recentClosed = computed(() =>
    Object.values(sessions.value).filter((s) => s.exit_ts).sort((a, b) => (b.exit_ts ?? 0) - (a.exit_ts ?? 0)).slice(0, 8))
  const allTimers = computed(() =>
    Object.entries(timers.value).flatMap(([cid, list]) => list.map((t) => ({ ...t, camera_id: Number(cid) }))))

  function zoneById(id: number | null | undefined): Zone | undefined {
    if (id == null) return undefined
    for (const list of Object.values(zones.value)) {
      const z = list.find((x) => x.id === id)
      if (z) return z
    }
    return undefined
  }

  async function loadCameras(): Promise<void> {
    loading.value = true
    error.value = null
    try {
      const [cams, grps] = await Promise.all([api.listCameras(), api.groups()])
      cameras.value = cams
      groups.value = grps
      loaded.value = true
      await Promise.all(cams.map((c) => loadZones(c.id)))
    } catch (e) {
      error.value = errorText(e)
    } finally {
      loading.value = false
    }
  }

  async function loadZones(cameraId: number): Promise<void> {
    try {
      const list = await api.getZones(cameraId)
      zones.value = { ...zones.value, [cameraId]: list }
    } catch {
      /* the tile simply shows no zones; the editor reports the error itself */
    }
  }

  async function loadPending(): Promise<void> {
    pendingLoading.value = true
    pendingError.value = null
    try {
      pending.value = (await api.violations({ status: 'pending' })).items
    } catch (e) {
      pendingError.value = errorText(e)
    } finally {
      pendingLoading.value = false
    }
  }

  function setHealth(cameraId: number, health: Health): void {
    const cam = cameras.value.find((c) => c.id === cameraId)
    if (cam) cam.health = health
  }

  async function start(): Promise<void> {
    if (socket) return
    socket = api.socket()
    socketStatus.value = socket.status.value
    const s = socket
    const poll = window.setInterval(() => (socketStatus.value = s.status.value), 500)
    offs.push(() => window.clearInterval(poll))
    offs.push(s.on('tracks', (m) => (tracks.value = { ...tracks.value, [m.camera_id]: m.tracks })))
    offs.push(s.on('yl_timers', (m) => (timers.value = { ...timers.value, [m.camera_id]: m.items })))
    offs.push(s.on('camera_health', (m) => setHealth(m.camera_id, m.health)))
    offs.push(s.on('pk_sessions', (m) => {
      const next = { ...sessions.value }
      for (const it of m.items) next[it.id] = it
      sessions.value = next
    }))
    offs.push(s.on('event', (e) => {
      events.value = [e, ...events.value].slice(0, 80)
      if (e.type === 'violation_candidate') {
        violationTick.value++
        void loadPending()
      }
      if (e.type === 'camera_offline' || e.type === 'camera_online') void loadCameras()
    }))
    await Promise.all([loadCameras(), loadPending(), loadLive()])
  }

  async function loadLive(): Promise<void> {
    try {
      const l = await api.live()
      const tr: Record<number, TrackDTO[]> = {}
      for (const c of l.cameras) tr[c.id] = c.tracks
      tracks.value = tr
      const pk = l.modules.parking as { sessions?: SessionDTO[] } | undefined
      if (pk?.sessions) {
        const next: Record<number, SessionDTO> = {}
        for (const s of pk.sessions) next[s.id] = s
        sessions.value = next
      }
    } catch {
      /* the socket fills these in within a second */
    }
  }

  function stop(): void {
    offs.splice(0).forEach((f) => f())
    socket?.close()
    socket = null
    socketStatus.value = 'closed'
  }

  return {
    cameras, groups, loading, error, loaded, zones, tracks, timers, sessions, events, pending, pendingError,
    pendingLoading, violationTick, socketStatus, byId, openSessions, recentClosed, allTimers,
    zoneById, loadCameras, loadZones, loadPending, start, stop,
  }
})
