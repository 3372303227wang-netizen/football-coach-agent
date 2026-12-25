import { engine } from './engine/index.js'

const BASE = ''

// Vite 在 `--mode static` 构建时注入 VITE_STATIC=1；此时所有计算都在浏览器内完成，
// 不再请求 /api（GitHub Pages 只有静态文件）。
const STATIC = import.meta.env.VITE_STATIC === '1' || import.meta.env.MODE === 'static'

async function request(path, options = {}) {
  const res = await fetch(BASE + path, {
    headers: { 'Content-Type': 'application/json' },
    ...options,
  })
  if (!res.ok) {
    let msg = `请求失败 (${res.status})`
    try {
      const body = await res.json()
      if (body.detail) msg = typeof body.detail === 'string' ? body.detail : JSON.stringify(body.detail)
    } catch (e) { /* ignore */ }
    throw new Error(msg)
  }
  return res.json()
}

const remote = {
  meta: () => request('/api/meta'),
  prefs: () => request('/api/prefs'),
  savePrefs: (prefs) => request('/api/prefs', { method: 'PUT', body: JSON.stringify(prefs) }),
  dashboard: (team) => request(`/api/dashboard?team=${encodeURIComponent(team)}`),
  scout: (team) => request(`/api/scout/${encodeURIComponent(team)}`),
  players: (params = {}) => {
    const q = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') q.set(k, v) })
    return request(`/api/players?${q.toString()}`)
  },
  player: (id) => request(`/api/players/${id}`),
  potential: (params = {}) => {
    const q = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') q.set(k, v) })
    return request(`/api/potential?${q.toString()}`)
  },
  recruit: (params = {}) => {
    const q = new URLSearchParams()
    Object.entries(params).forEach(([k, v]) => { if (v !== undefined && v !== null && v !== '') q.set(k, v) })
    return request(`/api/recruit?${q.toString()}`)
  },
  lineupAuto: (body) => request('/api/lineup/auto', { method: 'POST', body: JSON.stringify(body) }),
  lineupEval: (body) => request('/api/lineup/evaluate', { method: 'POST', body: JSON.stringify(body) }),
  simulate: (body) => request('/api/simulate', { method: 'POST', body: JSON.stringify(body) }),
  tactical: (body) => request('/api/tactical', { method: 'POST', body: JSON.stringify(body) }),
  fixturePredictions: () => request('/api/fixtures/predictions'),
  buildReport: (body) => request('/api/report', { method: 'POST', body: JSON.stringify(body) }),
  reports: () => request('/api/reports'),
}

export const api = STATIC ? engine : remote

export function pct(v) { return `${(v * 100).toFixed(1)}%` }
export function money(v) { return `£${Number(v).toFixed(1)}M` }
export const POSITION_COLORS = { GKP: '#f59e0b', DEF: '#38bdf8', MID: '#a78bfa', FWD: '#34d399' }
export const RESULT_COLORS = { W: '#12A150', D: '#94a3b8', L: '#ef4444' }
export const IS_STATIC = STATIC
