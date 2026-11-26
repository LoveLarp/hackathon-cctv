import type { Tariff } from '../api/types'
import { localParts } from './format'

// Client-side estimate of what a stay costs. The server's figure is authoritative; this powers
// the tariff editor's worked examples and the mock's running amounts.

function minutesOfDay(hhmm: string): number {
  const [h, m] = hhmm.split(':').map(Number)
  return h * 60 + (m || 0)
}

function isNight(ts: number, t: Tariff): boolean {
  const p = localParts(ts)
  const m = Number(p.h) * 60 + Number(p.mi)
  const from = minutesOfDay(t.night_from)
  const to = minutesOfDay(t.night_to)
  return from > to ? m >= from || m < to : m >= from && m < to
}

export function estimateAmount(t: Tariff, entryTs: number, nowTs: number, category: string | null = null): number {
  const dur = nowTs - entryTs
  if (dur <= t.grace_min * 60) return 0
  const start = t.charge_from === 'arrival' ? entryTs : entryTs + t.grace_min * 60
  const mult = category && category in t.category_rules ? t.category_rules[category] : 1
  if (mult === 0) return 0
  let total = 0
  let dayTotal = 0
  let dayIndex = 0
  for (let cursor = start; cursor < nowTs; cursor += 3600) {
    const block = Math.floor((cursor - start) / 86400)
    if (block !== dayIndex) {
      total += dayTotal
      dayTotal = 0
      dayIndex = block
    }
    const rate = isNight(cursor, t) ? t.night_rate : t.day_rate
    const portion = t.unit === 'started_hour' ? 1 : Math.min(1, (nowTs - cursor) / 3600)
    dayTotal = Math.min(t.daily_cap || Infinity, dayTotal + rate * portion)
  }
  total += dayTotal
  return Math.round(total * mult)
}
