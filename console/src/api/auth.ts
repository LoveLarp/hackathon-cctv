import type { User } from './types'

const TOKEN_KEY = 'console.token'
const USER_KEY = 'console.user'

function read(key: string): string | null {
  try {
    return localStorage.getItem(key)
  } catch {
    return null
  }
}

function write(key: string, value: string | null): void {
  try {
    if (value === null) localStorage.removeItem(key)
    else localStorage.setItem(key, value)
  } catch {
    /* storage blocked: the session simply lasts until reload */
  }
}

let token: string | null = read(TOKEN_KEY)
let onUnauthorized: (() => void) | null = null

export function getToken(): string | null {
  return token
}

export function storedUser(): User | null {
  const raw = read(USER_KEY)
  if (!raw) return null
  try {
    return JSON.parse(raw) as User
  } catch {
    return null
  }
}

export function setSession(newToken: string | null, user: User | null): void {
  token = newToken
  write(TOKEN_KEY, newToken)
  write(USER_KEY, user ? JSON.stringify(user) : null)
}

export function setUnauthorizedHandler(fn: () => void): void {
  onUnauthorized = fn
}

export function unauthorized(): void {
  setSession(null, null)
  onUnauthorized?.()
}
