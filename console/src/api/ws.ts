import { ref } from 'vue'
import type { LiveSocket, SocketStatus } from './contract'
import { Emitter } from './emitter'
import { getToken } from './auth'
import type { WsType } from './types'

/** How long a connection must stay up before the reconnect backoff starts over. A server that accepts and
 *  then drops at once (or after its hello frames) keeps backing off instead of being hammered every second. */
const STABLE_MS = 10000

/** `/ws?token=` with exponential reconnect (1 s → 15 s). */
export class RealSocket extends Emitter implements LiveSocket {
  status = ref<SocketStatus>('connecting')
  private ws: WebSocket | null = null
  private attempt = 0
  private closed = false
  private timer: number | undefined
  private stableTimer: number | undefined

  constructor() {
    super()
    this.connect()
  }

  private connect(): void {
    if (this.closed) return
    const proto = location.protocol === 'https:' ? 'wss' : 'ws'
    const url = `${proto}://${location.host}/ws?token=${encodeURIComponent(getToken() ?? '')}`
    this.status.value = 'connecting'
    const ws = new WebSocket(url)
    this.ws = ws
    ws.onopen = () => {
      this.status.value = 'open'
      window.clearTimeout(this.stableTimer)
      this.stableTimer = window.setTimeout(() => (this.attempt = 0), STABLE_MS)
    }
    ws.onmessage = (ev) => {
      try {
        const msg = JSON.parse(String(ev.data)) as { type: WsType; data: never }
        this.emit(msg.type, msg.data)
      } catch {
        /* ignore frames that are not our JSON envelope */
      }
    }
    ws.onclose = () => {
      if (this.ws !== ws) return
      window.clearTimeout(this.stableTimer)
      this.status.value = 'closed'
      if (this.closed) return
      const delay = Math.min(15000, 1000 * 2 ** this.attempt++)
      this.timer = window.setTimeout(() => this.connect(), delay)
    }
  }

  close(): void {
    this.closed = true
    window.clearTimeout(this.timer)
    window.clearTimeout(this.stableTimer)
    this.ws?.close()
  }
}
