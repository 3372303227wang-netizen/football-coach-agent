import { useEffect, useMemo, useState } from 'react'
import { api } from './api.js'
import { Loading, ErrorBox } from './charts.jsx'
import Dashboard from './pages/Dashboard.jsx'
import Scout from './pages/Scout.jsx'
import Recruit from './pages/Recruit.jsx'
import Lineup from './pages/Lineup.jsx'
import Simulation from './pages/Simulation.jsx'
import Reports from './pages/Reports.jsx'

const NAV = [
  { key: 'dashboard', label: '总览', icon: '📊', title: '球队总览', crumb: 'Dashboard' },
  { key: 'scout', label: '对手分析', icon: '🎯', title: '对手分析', crumb: 'Opponent Scouting' },
  { key: 'recruit', label: '引援辅助', icon: '🔍', title: '引援辅助', crumb: 'Recruitment' },
  { key: 'lineup', label: '排兵布阵', icon: '🧩', title: '排兵布阵', crumb: 'Lineup Builder' },
  { key: 'simulation', label: '比赛模拟', icon: '⚡', title: '比赛模拟', crumb: 'Match Simulation' },
  { key: 'reports', label: '战术手册', icon: '📕', title: '战术手册', crumb: 'Tactical Reports' },
]

export default function App() {
  const [page, setPage] = useState('dashboard')
  const [meta, setMeta] = useState(null)
  const [prefs, setPrefs] = useState({ team: 'Arsenal', style: 'balanced' })
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [navOpen, setNavOpen] = useState(false)

  useEffect(() => {
    let alive = true
    ;(async () => {
      try {
        const [m, p] = await Promise.all([api.meta(), api.prefs()])
        if (!alive) return
        setMeta(m)
        setPrefs(p)
      } catch (e) {
        if (alive) setError(e.message)
      } finally {
        if (alive) setLoading(false)
      }
    })()
    return () => { alive = false }
  }, [])

  const updatePrefs = async (patch) => {
    const next = { ...prefs, ...patch }
    setPrefs(next)
    try {
      const saved = await api.savePrefs(next)
      setPrefs(saved)
    } catch (e) {
      setError(e.message)
    }
  }

  const current = useMemo(() => NAV.find((n) => n.key === page) || NAV[0], [page])

  if (loading) return <div style={{ padding: 80 }}><Loading text="正在连接数据服务…" /></div>
  if (error) return <div style={{ padding: 40 }}><ErrorBox message={error} onRetry={() => window.location.reload()} /></div>

  return (
    <div className="app">
      {navOpen && <div className="nav-scrim" onClick={() => setNavOpen(false)} />}
      <aside className={`sidebar ${navOpen ? 'open' : ''}`}>
        <div className="brand">
          <div className="brand-logo">⚽</div>
          <div>
            <div className="brand-title">足球教练<br />智能助教 Agent</div>
            <div className="brand-sub">Premier League {meta?.season}</div>
          </div>
        </div>

        <div className="nav-group-label">工作台</div>
        {NAV.map((n) => (
          <button key={n.key} className={`nav-item ${page === n.key ? 'active' : ''}`}
            onClick={() => { setPage(n.key); setNavOpen(false) }}>
            <span className="nav-icon">{n.icon}</span>{n.label}
          </button>
        ))}

        <div className="nav-group-label">教练偏好</div>
        <div style={{ padding: '0 6px' }}>
          <div style={{ fontSize: 11, color: '#7f96b5', marginBottom: 4 }}>我的球队</div>
          <select className="select" style={{ width: '100%', marginBottom: 10, background: '#12294a', color: '#e2e8f0', borderColor: '#22406b' }}
            value={prefs.team} onChange={(e) => updatePrefs({ team: e.target.value })}>
            {(meta?.teams || []).map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <div style={{ fontSize: 11, color: '#7f96b5', marginBottom: 4 }}>战术风格</div>
          <select className="select" style={{ width: '100%', background: '#12294a', color: '#e2e8f0', borderColor: '#22406b' }}
            value={prefs.style} onChange={(e) => updatePrefs({ style: e.target.value })}>
            {(meta?.styles || []).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
          </select>
        </div>

        <div className="sidebar-foot">
          英超 {meta?.matches_played ?? 0} 场已赛 · 第 {meta?.max_matchweek ?? 0} 轮<br />
          数据截至 {meta?.last_match_date || '—'} · 模型 v1.0
        </div>
      </aside>

      <div className="main">
        <header className="topbar">
          <button className="nav-toggle" aria-label="打开导航" onClick={() => setNavOpen((v) => !v)}>
            {navOpen ? '✕' : '☰'}
          </button>
          <h1>{current.title}</h1>
          <span className="crumb">{current.crumb}</span>
          <div className="topbar-right">
            <span className="chip green">● 数据已同步</span>
            <span className="chip blue">{prefs.team}</span>
          </div>
        </header>
        <main className="content page-enter" key={page}>
          {page === 'dashboard' && <Dashboard team={prefs.team} meta={meta} />}
          {page === 'scout' && <Scout team={prefs.team} meta={meta} styleKey={prefs.style} />}
          {page === 'recruit' && <Recruit team={prefs.team} styleKey={prefs.style} meta={meta} />}
          {page === 'lineup' && <Lineup team={prefs.team} styleKey={prefs.style} meta={meta} />}
          {page === 'simulation' && <Simulation team={prefs.team} meta={meta} />}
          {page === 'reports' && <Reports team={prefs.team} styleKey={prefs.style} meta={meta} />}
        </main>
      </div>
    </div>
  )
}
