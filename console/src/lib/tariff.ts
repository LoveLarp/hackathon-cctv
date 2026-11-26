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

// Mirrors modules/parking/tariff.py: free only while the stay is shorter than the grace period,
// the daily cap applies per Asia/Almaty calendar day, the category multiplier is applied last, round up.
export function estimateAmount(t: Tariff, entryTs: number, nowTs: number, category: string | null = null): number {
  const dur = nowTs - entryTs
  if (dur < t.grace_min * 60) return 0
  const start = t.charge_from === 'arrival' ? entryTs : entryTs + t.grace_min * 60
  const mult = category && category in t.category_rules ? t.category_rules[category] : 1
  if (mult === 0) return 0
  const cap = t.daily_cap || Infinity
  const perDay = new Map<string, number>()
  const add = (ts: number, amount: number) => {
    const p = localParts(ts)
    const key = `${p.y}-${p.mo}-${p.d}`
    perDay.set(key, Math.min(cap, (perDay.get(key) ?? 0) + amount))
  }
  if (t.unit === 'started_hour') {
    for (let cursor = start; cursor < nowTs; cursor += 3600) add(cursor, isNight(cursor, t) ? t.night_rate : t.day_rate)
  } else {
    for (let cursor = start; cursor < nowTs; cursor += 60) {
      const portion = Math.min(60, nowTs - cursor) / 3600
      add(cursor, (isNight(cursor, t) ? t.night_rate : t.day_rate) * portion)
    }
  }
  let total = 0
  for (const v of perDay.values()) total += v
  return Math.ceil(total * mult - 1e-9)
}
