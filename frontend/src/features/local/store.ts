import { useEffect, useState } from 'react'
import type { LandUse, Draft } from '../project-form/useProjectInput'
import type { LngLat } from '../map/MapView'

/* What the user chooses to keep lives in this browser only (localStorage): saved analyses and the
   messages prepared for a specialist. Nothing here is sent to the server or to anyone else. */

const KEYS = { analyses: 'omran.analyses.v1', specialist: 'omran.specialist.v1' } as const
const EVENT = 'omran-local'

export interface SavedAnalysis {
  id: string
  savedAt: string
  parcelLabel: string
  district: string | null
  area_m2: number | null
  landUse: LandUse
  /** a demo parcel id, or the corners of a parcel drawn on the map */
  sampleId: string | null
  points: LngLat[] | null
  frontSide: string | null
  project: Partial<Draft> | null
  counts: { ok: number; bad: number; warn: number; ref: number } | null
  guides: string[]
}

export type FollowUp = 'ready' | 'sent' | 'replied'
export type ItemKind = 'conflict' | 'interpret' | 'general' | 'direct'

export interface SpecialistItem {
  id: string
  createdAt: string
  updatedAt: string
  parcelLabel: string
  item: string
  kind: ItemKind
  authority: string
  message: string
  status: FollowUp
  reply: string
}

function read<T>(key: string): T[] {
  try {
    const v = JSON.parse(localStorage.getItem(key) ?? '[]')
    return Array.isArray(v) ? v : []
  } catch { return [] }
}
function write<T>(key: string, list: T[]) {
  localStorage.setItem(key, JSON.stringify(list))
  window.dispatchEvent(new Event(EVENT))
}

export const newId = () => `${Date.now().toString(36)}${Math.random().toString(36).slice(2, 7)}`

export const analyses = {
  list: () => read<SavedAnalysis>(KEYS.analyses),
  add: (a: Omit<SavedAnalysis, 'id' | 'savedAt'>) => {
    const item: SavedAnalysis = { ...a, id: newId(), savedAt: new Date().toISOString() }
    write(KEYS.analyses, [item, ...analyses.list()])
    return item
  },
  remove: (id: string) => write(KEYS.analyses, analyses.list().filter((a) => a.id !== id)),
}

export const specialist = {
  list: () => read<SpecialistItem>(KEYS.specialist),
  add: (s: Omit<SpecialistItem, 'id' | 'createdAt' | 'updatedAt' | 'status' | 'reply'>) => {
    const now = new Date().toISOString()
    const item: SpecialistItem = { ...s, id: newId(), createdAt: now, updatedAt: now, status: 'ready', reply: '' }
    write(KEYS.specialist, [item, ...specialist.list()])
    return item
  },
  update: (id: string, patch: Partial<Pick<SpecialistItem, 'status' | 'reply' | 'message'>>) =>
    write(KEYS.specialist, specialist.list().map((s) => (s.id === id ? { ...s, ...patch, updatedAt: new Date().toISOString() } : s))),
  remove: (id: string) => write(KEYS.specialist, specialist.list().filter((s) => s.id !== id)),
}

/** Clears everything this site kept in the browser. */
export function clearAll() {
  for (const k of Object.keys(localStorage)) if (k.startsWith('omran.')) localStorage.removeItem(k)
  window.dispatchEvent(new Event(EVENT))
}

/** Re-reads a list whenever it changes here or in another tab. */
export function useLocal<T>(get: () => T): T {
  const [v, setV] = useState(get)
  useEffect(() => {
    const on = () => setV(get())
    window.addEventListener(EVENT, on)
    window.addEventListener('storage', on)
    return () => { window.removeEventListener(EVENT, on); window.removeEventListener('storage', on) }
  }, []) // eslint-disable-line react-hooks/exhaustive-deps
  return v
}

export const FOLLOW_UP: Record<FollowUp, string> = { ready: 'جاهز للإرسال', sent: 'أرسلته', replied: 'تم الرد' }
export const KIND: Record<ItemKind, { label: string; cls: 'ref' | 'warn' | 'plain' | 'info' }> = {
  conflict: { label: 'تعارض بين دليلين', cls: 'ref' },
  interpret: { label: 'يحتاج تفسير', cls: 'warn' },
  general: { label: 'استفسار عام', cls: 'plain' },
  direct: { label: 'سؤال مباشر', cls: 'info' },
}

export const dateAr = (iso: string) =>
  new Date(iso).toLocaleDateString('ar-SA-u-nu-latn-ca-gregory', { year: 'numeric', month: 'short', day: 'numeric' })
