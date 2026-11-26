// Formatting rules: ₸ with space thousands, DD.MM.YYYY, 24-hour time, all in Asia/Almaty.

export const TZ = 'Asia/Almaty'
const NBSP = ' '

const partsFmt = new Intl.DateTimeFormat('en-GB', {
  timeZone: TZ, year: 'numeric', month: '2-digit', day: '2-digit',
  hour: '2-digit', minute: '2-digit', second: '2-digit', hourCycle: 'h23',
})

export interface LocalParts { y: string; mo: string; d: string; h: string; mi: string; s: string }

export function localParts(ts: number): LocalParts {
  const out: Record<string, string> = {}
  for (const p of partsFmt.formatToParts(new Date(ts * 1000))) out[p.type] = p.value
  return { y: out.year, mo: out.month, d: out.day, h: out.hour === '24' ? '00' : out.hour, mi: out.minute, s: out.second }
}

export function formatDate(ts: number): string {
  const p = localParts(ts)
  return `${p.d}.${p.mo}.${p.y}`
}

export function formatTime(ts: number, seconds = false): string {
  const p = localParts(ts)
  return seconds ? `${p.h}:${p.mi}:${p.s}` : `${p.h}:${p.mi}`
}

export function formatDateTime(ts: number, seconds = false): string {
  return `${formatDate(ts)} ${formatTime(ts, seconds)}`
}

/** Groups digits in threes with a non-breaking space: 21625 → "21 625". */
export function groupDigits(n: number): string {
  const sign = n < 0 ? '-' : ''
  const s = String(Math.round(Math.abs(n)))
  return sign + s.replace(/\B(?=(\d{3})+(?!\d))/g, NBSP)
}

export function formatKzt(n: number): string {
  return `${groupDigits(n)}${NBSP}₸`
}

/** Timer style: 4:59, 12:05, 1:02:33. */
export function formatClock(totalSeconds: number): string {
  const t = Math.max(0, Math.floor(totalSeconds))
  const h = Math.floor(t / 3600)
  const m = Math.floor((t % 3600) / 60)
  const s = t % 60
  const ss = String(s).padStart(2, '0')
  return h ? `${h}:${String(m).padStart(2, '0')}:${ss}` : `${m}:${ss}`
}

/** Local "YYYY-MM-DD" for <input type=date>. */
export function isoDay(ts: number): string {
  const p = localParts(ts)
  return `${p.y}-${p.mo}-${p.d}`
}

/** Unix seconds of local midnight (Asia/Almaty, fixed UTC+5) for a "YYYY-MM-DD". */
export function dayStart(iso: string): number {
  const [y, m, d] = iso.split('-').map(Number)
  return Date.UTC(y, m - 1, d) / 1000 - 5 * 3600
}

export function startOfToday(now = Date.now() / 1000): number {
  return dayStart(isoDay(now))
}

export function nowS(): number {
  return Date.now() / 1000
}
