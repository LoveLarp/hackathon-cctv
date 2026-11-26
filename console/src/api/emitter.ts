import type { WsMessages, WsType } from './types'

type Handler = (data: never) => void

/** Typed fan-out shared by the real socket and the mock one. */
export class Emitter {
  private handlers = new Map<WsType, Set<Handler>>()

  on<K extends WsType>(type: K, fn: (data: WsMessages[K]) => void): () => void {
    let set = this.handlers.get(type)
    if (!set) {
      set = new Set()
      this.handlers.set(type, set)
    }
    set.add(fn as Handler)
    return () => set!.delete(fn as Handler)
  }

  emit<K extends WsType>(type: K, data: WsMessages[K]): void {
    const set = this.handlers.get(type)
    if (!set) return
    for (const fn of set) (fn as (d: WsMessages[K]) => void)(data)
  }
}
