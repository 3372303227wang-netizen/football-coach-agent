import { useEffect, useMemo, useRef, useState } from 'react'

/* ---------------- lightweight SVG charts (no external deps) ---------------- */

export function RadarChart({ values, size = 260, color = '#12a150', compare = null, labels = null }) {
  const entries = Object.entries(values)
  const n = entries.length
  const cx = size / 2, cy = size / 2
  const r = size * 0.34
  const angle = (i) => (Math.PI * 2 * i) / n - Math.PI / 2
  const point = (i, ratio) => [cx + Math.cos(angle(i)) * r * ratio, cy + Math.sin(angle(i)) * r * ratio]
  const rings = [0.25, 0.5, 0.75, 1]
  const poly = (vals) => vals.map((v, i) => point(i, Math.max(0, Math.min(100, v)) / 100).join(',')).join(' ')
  const vals = entries.map(([, v]) => Number(v) || 0)
  return (
    <svg width={size} height={size} viewBox={`0 0 ${size} ${size}`} style={{ display: 'block', margin: '0 auto' }}>
      {rings.map((g) => (
        <polygon key={g} points={Array.from({ length: n }, (_, i) => point(i, g).join(',')).join(' ')}
          fill="none" stroke="#e2e8f0" strokeWidth="1" />
      ))}
      {entries.map((_, i) => {
        const [x, y] = point(i, 1)
        return <line key={i} x1={cx} y1={cy} x2={x} y2={y} stroke="#e2e8f0" strokeWidth="1" />
      })}
      {compare && (
        <polygon points={poly(Object.values(compare))} fill="rgba(100,116,139,0.12)" stroke="#94a3b8"
          strokeWidth="1.5" strokeDasharray="4 3" />
      )}
      <polygon points={poly(vals)} fill={`${color}2e`} stroke={color} strokeWidth="2" />
      {vals.map((v, i) => {
        const [x, y] = point(i, Math.max(0, Math.min(100, v)) / 100)
        return <circle key={i} cx={x} cy={y} r="3" fill={color} />
      })}
      {entries.map(([k], i) => {
        const [x, y] = point(i, 1.22)
        const label = (labels && labels[i]) || k
        return (
          <text key={k} x={x} y={y} textAnchor="middle" dominantBaseline="middle"
            fontSize="11" fill="#475569" fontWeight="600">{label}</text>
        )
      })}
    </svg>
  )
}

export function BarChart({ data, height = 180, color = '#12a150', horizontal = false, format = (v) => v }) {
  const max = Math.max(...data.map((d) => d.value), 1)
  if (horizontal) {
    return (
      <div>
        {data.map((d, i) => (
          <div key={i} style={{ marginBottom: 9 }}>
            <div style={{ display: 'flex', justifyContent: 'space-between', fontSize: 12, marginBottom: 3 }}>
              <span style={{ color: '#334155' }}>{d.label}</span>
              <span style={{ fontWeight: 700 }}>{format(d.value)}</span>
            </div>
            <div className="progress" style={{ height: 9 }}>
              <span style={{ width: `${(d.value / max) * 100}%`, background: d.color || color }} />
            </div>
          </div>
        ))}
      </div>
    )
  }
  const w = 100 / Math.max(data.length, 1)
  return (
    <svg viewBox={`0 0 100 ${height}`} width="100%" height={height} preserveAspectRatio="none" style={{ display: 'block' }}>
      {data.map((d, i) => {
        const h = (d.value / max) * (height - 30)
        return (
          <g key={i}>
            <rect x={i * w + w * 0.22} y={height - 22 - h} width={w * 0.56} height={h} rx="1.5"
              fill={d.color || color} />
            <text x={i * w + w / 2} y={height - 8} textAnchor="middle" fontSize="7.5" fill="#64748b">{d.label}</text>
            <text x={i * w + w / 2} y={height - 26 - h} textAnchor="middle" fontSize="8" fill="#334155" fontWeight="700">{format(d.value)}</text>
          </g>
        )
      })}
    </svg>
  )
}

export function LineChart({ data, height = 180, color = '#12a150', format = (v) => v }) {
  // data: [{label, value}]
  const w = 320, h = height, pad = { l: 30, r: 12, t: 14, b: 22 }
  const max = Math.max(...data.map((d) => d.value), 1)
  const min = Math.min(0, ...data.map((d) => d.value))
  const xs = (i) => pad.l + (i / Math.max(data.length - 1, 1)) * (w - pad.l - pad.r)
  const ys = (v) => pad.t + (1 - (v - min) / (max - min || 1)) * (h - pad.t - pad.b)
  const pts = data.map((d, i) => `${xs(i)},${ys(d.value)}`).join(' ')
  const area = `${pad.l},${h - pad.b} ${pts} ${w - pad.r},${h - pad.b}`
  return (
    <svg viewBox={`0 0 ${w} ${h}`} width="100%" height={h} style={{ display: 'block' }}>
      {[0, 0.5, 1].map((g) => (
        <g key={g}>
          <line x1={pad.l} y1={ys(min + (max - min) * g)} x2={w - pad.r} y2={ys(min + (max - min) * g)}
            stroke="#eef2f7" strokeWidth="1" />
          <text x={4} y={ys(min + (max - min) * g) + 3} fontSize="8" fill="#94a3b8">
            {format(min + (max - min) * g)}
          </text>
        </g>
      ))}
      <polygon points={area} fill={`${color}1f`} />
      <polyline points={pts} fill="none" stroke={color} strokeWidth="2" strokeLinejoin="round" />
      {data.map((d, i) => (
        <g key={i}>
          <circle cx={xs(i)} cy={ys(d.value)} r="3" fill="#fff" stroke={color} strokeWidth="2" />
          {data.length <= 10 && <text x={xs(i)} y={h - 6} textAnchor="middle" fontSize="8" fill="#64748b">{d.label}</text>}
        </g>
      ))}
    </svg>
  )
}

export function Heatmap({ rows }) {
  // rows: [{matchweek, opponent, home, result, gf, ga, xg_for, xg_against}]
  const maxXg = Math.max(3, ...rows.map((r) => Math.max(r.xg_for, r.xg_against)))
  const cell = (v, good) => {
    const t = Math.min(v / maxXg, 1)
    const base = good ? [18, 161, 80] : [220, 38, 38]
    return `rgba(${base[0]},${base[1]},${base[2]},${0.08 + t * 0.75})`
  }
  return (
    <div style={{ overflowX: 'auto' }}>
      <table style={{ borderCollapse: 'separate', borderSpacing: 3, fontSize: 11.5 }}>
        <thead>
          <tr>
            <th style={{ color: '#64748b', fontWeight: 600, textAlign: 'left', paddingRight: 6 }}>轮次</th>
            {rows.map((r) => (
              <th key={r.matchweek} style={{ color: '#64748b', fontWeight: 500, padding: '0 2px' }}>
                {r.home ? '主' : '客'}<br /><span style={{ fontSize: 10 }}>{r.opponent.slice(0, 7)}</span>
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          <tr>
            <td style={{ color: '#64748b', fontSize: 11 }}>xG 进攻</td>
            {rows.map((r) => (
              <td key={r.matchweek} style={{ textAlign: 'center', padding: '6px 5px', borderRadius: 6,
                background: cell(r.xg_for, true), color: '#fff', fontWeight: 700 }}>{r.xg_for.toFixed(1)}</td>
            ))}
          </tr>
          <tr>
            <td style={{ color: '#64748b', fontSize: 11 }}>xG 防守</td>
            {rows.map((r) => (
              <td key={r.matchweek} style={{ textAlign: 'center', padding: '6px 5px', borderRadius: 6,
                background: cell(r.xg_against, false), color: '#fff', fontWeight: 700 }}>{r.xg_against.toFixed(1)}</td>
            ))}
          </tr>
          <tr>
            <td style={{ color: '#64748b', fontSize: 11 }}>比分</td>
            {rows.map((r) => (
              <td key={r.matchweek} style={{ textAlign: 'center', fontWeight: 700, color: '#334155' }}>
                {r.gf}-{r.ga}
              </td>
            ))}
          </tr>
        </tbody>
      </table>
    </div>
  )
}

export function Gauge({ value, size = 150, color = '#12a150', label = '' }) {
  const r = size * 0.4, cx = size / 2, cy = size / 2
  const circ = 2 * Math.PI * r
  const dash = circ * Math.max(0, Math.min(100, value)) / 100
  return (
    <svg width={size} height={size} style={{ display: 'block', margin: '0 auto' }}>
      <circle cx={cx} cy={cy} r={r} fill="none" stroke="#eef2f7" strokeWidth="11" />
      <circle cx={cx} cy={cy} r={r} fill="none" stroke={color} strokeWidth="11" strokeLinecap="round"
        strokeDasharray={`${dash} ${circ}`} transform={`rotate(-90 ${cx} ${cy})`} />
      <text x={cx} y={cy - 3} textAnchor="middle" fontSize="26" fontWeight="800" fill="#0f172a">{value}</text>
      <text x={cx} y={cy + 16} textAnchor="middle" fontSize="10.5" fill="#64748b">{label}</text>
    </svg>
  )
}

export function useToast() {
  const [toast, setToast] = useState(null)
  const timer = useRef(null)
  const show = (msg, ms = 2200) => {
    setToast(msg)
    clearTimeout(timer.current)
    timer.current = setTimeout(() => setToast(null), ms)
  }
  useEffect(() => () => clearTimeout(timer.current), [])
  const node = toast ? <div className="toast">{toast}</div> : null
  return { show, node }
}

export function Loading({ text = '加载中…' }) {
  return (
    <div className="empty">
      <div className="spinner" />
      <div style={{ marginTop: 12 }}>{text}</div>
    </div>
  )
}

export function ErrorBox({ message, onRetry }) {
  return (
    <div className="card" style={{ borderColor: '#fecaca', background: '#fef2f2' }}>
      <div className="bold" style={{ color: '#991b1b' }}>出错了</div>
      <div className="small" style={{ color: '#7f1d1d', marginTop: 4 }}>{message}</div>
      {onRetry && <button className="btn btn-sm" style={{ marginTop: 10 }} onClick={onRetry}>重试</button>}
    </div>
  )
}
