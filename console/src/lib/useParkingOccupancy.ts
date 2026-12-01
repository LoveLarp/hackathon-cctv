import { computed, onBeforeUnmount } from 'vue'
import { api } from '../api'
import { useLive } from '../stores/live'
import { useAsync } from './useAsync'

export function useParkingOccupancy() {
  const live = useLive()
  const request = useAsync(() => api.occupancy())
  const poll = window.setInterval(() => void request.run(), 10000)
  onBeforeUnmount(() => window.clearInterval(poll))

  const lots = computed(() => (request.data.value?.by_camera ?? []).map((coverage) => {
    const cam = live.byId.get(coverage.camera_id)
    const sessions = live.camSessions(coverage.camera_id)
    const taken = new Set(sessions.map((session) => session.space_zone_id))
    const occupied = coverage.spaces.filter((space) => taken.has(space.zone_id) || space.state === 'occupied').length
    return {
      ...coverage, cam, sessions, occupied, total: coverage.spaces.length,
      owed: sessions.reduce((amount, session) => amount + session.amount_kzt, 0),
    }
  }))
  const totals = computed(() => {
    const total = lots.value.reduce((count, lot) => count + lot.total, 0)
    const occupied = lots.value.reduce((count, lot) => count + lot.occupied, 0)
    const owed = live.openSessions.reduce((amount, session) => amount + session.amount_kzt, 0)
    return { total, occupied, free: total - occupied, owed }
  })
  return { request, lots, totals }
}
