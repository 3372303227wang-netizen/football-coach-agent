import { useEffect, useState } from 'react'
import { api, pct } from '../api.js'
import { Loading, ErrorBox, RadarChart, BarChart, Heatmap, Gauge, LineChart } from '../charts.jsx'

const STYLE_METRICS = [
  ['goals_for_pg', '场均进球', 'higher'],
  ['goals_against_pg', '场均失球', 'lower'],
  ['shots_pg', '场均射门', 'higher'],
  ['shots_against_pg', '场均被射门', 'lower'],
  ['sot_pg', '场均射正', 'higher'],
  ['sot_against_pg', '场均被射正', 'lower'],
  ['corners_pg', '场均角球', 'higher'],
  ['corners_against_pg', '场均被角球', 'lower'],
  ['conversion', '射门转化率', 'higher'],
  ['possession_proxy', '控球倾向', 'higher'],
]

export default function Scout({ team, meta }) {
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState(team)

  useEffect(() => { setSelected(team) }, [team])

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const d = await api.scout(selected)
      setData(d)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [selected])

  if (loading) return <Loading text="正在分析对手数据…" />
  if (error) return <ErrorBox message={error} onRetry={load} />
  if (!data) return null

  const st = data.style
  const avg = data.league_avg
  const radarValues = {
    '进攻火力': Math.min(100, (st.goals_for_pg / 3) * 100),
    '射门产量': Math.min(100, (st.shots_pg / 20) * 100),
    '射正效率': Math.min(100, (st.sot_pg / 8) * 100),
    '防守稳固': Math.max(0, 100 - (st.goals_against_pg / 3) * 100),
    '控球能力': Math.min(100, st.possession_proxy * 100),
    '定位球': Math.min(100, (st.corners_pg / 10) * 100),
  }
  const avgRadar = {
    '进攻火力': Math.min(100, (avg.goals_for_pg / 3) * 100),
    '射门产量': Math.min(100, (avg.shots_pg / 20) * 100),
    '射正效率': Math.min(100, (avg.sot_pg / 8) * 100),
    '防守稳固': Math.max(0, 100 - (avg.goals_against_pg / 3) * 100),
    '控球能力': Math.min(100, avg.possession_proxy * 100),
    '定位球': Math.min(100, (avg.corners_pg / 10) * 100),
  }
  const bars = STYLE_METRICS.map(([k, label, dir]) => ({
    label,
    value: Math.max(0, dir === 'higher' ? (st[k] / Math.max(avg[k], 0.01)) * 50 : (avg[k] / Math.max(st[k], 0.01)) * 50),
    color: '#1b4478',
  }))
  const heat = data.last5.matches.map((m) => ({
    matchweek: m.matchweek, opponent: m.opponent, home: m.home, result: m.result,
    gf: m.gf, ga: m.ga, xg_for: m.xg_for, xg_against: m.xg_against,
  }))

  return (
    <div>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="scout-hero">
          <div className="team-badge">{data.team.slice(0, 3).toUpperCase()}</div>
          <div style={{ flex: 1 }}>
            <div className="row" style={{ gap: 10, marginBottom: 4 }}>
              <h2 style={{ margin: 0, fontSize: 21 }}>{data.team}</h2>
              <span className="chip blue">英超 {data.season}</span>
              <span className="chip">已赛 {data.played} 轮</span>
              <span className="chip green">{data.overall.points} 分</span>
            </div>
            <div className="small muted" style={{ lineHeight: 1.7 }}>
              {data.notes.join('；')}。
            </div>
          </div>
          <div className="row">
            <label className="small muted">选择对手</label>
            <select className="select" value={selected} onChange={(e) => setSelected(e.target.value)}>
              <option value={team}>{team}（我的球队）</option>
              {(meta?.teams || []).filter((t) => t !== team).map((t) => <option key={t} value={t}>{t}</option>)}
            </select>
          </div>
        </div>
      </div>

      <div className="grid grid-4" style={{ marginBottom: 16 }}>
        <div className="card stat-card">
          <div className="label">近 5 场战绩</div>
          <div className="row" style={{ gap: 6, marginBottom: 4 }}>
            {data.last5.matches.map((m, i) => (
              <div key={i} className="form-dot" title={`${m.home ? '主' : '客'} vs ${m.opponent} ${m.gf}-${m.ga}`}
                style={{ background: m.result === 'W' ? '#12A150' : m.result === 'D' ? '#94a3b8' : '#ef4444' }}>{m.result}</div>
            ))}
          </div>
          <div className="foot">{data.last5.points} 分 · 进 {data.last5.gf} 失 {data.last5.ga}</div>
        </div>
        <div className="card stat-card">
          <div className="label">近 5 场 xG 对比</div>
          <div className="value" style={{ color: data.last5.xg_for >= data.last5.xg_against ? '#12a150' : '#dc2626' }}>
            {data.last5.xg_for} <span className="muted" style={{ fontSize: 15 }}>vs</span> {data.last5.xg_against}
          </div>
          <div className="foot">进攻期望 / 防守期望</div>
        </div>
        <div className="card stat-card">
          <div className="label">场均进球 / 失球</div>
          <div className="value">{st.goals_for_pg.toFixed(2)} <span className="muted" style={{ fontSize: 15 }}>/</span> {st.goals_against_pg.toFixed(2)}</div>
          <div className="foot">联赛均值 {avg.goals_for_pg.toFixed(2)} / {avg.goals_against_pg.toFixed(2)}</div>
        </div>
        <div className="card stat-card">
          <div className="label">控球倾向（代理指标）</div>
          <div className="value">{pct(st.possession_proxy)}</div>
          <div className="foot">联赛均值 {pct(avg.possession_proxy)}</div>
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: '1fr 1fr 1fr', marginBottom: 16 }}>
        <div className="card">
          <div className="card-title">风格雷达 <span className="sub">虚线 = 联赛均值</span></div>
          <RadarChart values={radarValues} compare={avgRadar} size={270} />
        </div>
        <div className="card">
          <div className="card-title">攻防风格指标 <span className="sub">相对联赛均值</span></div>
          <BarChart data={bars} horizontal format={(v) => v.toFixed(0)} color="#1b4478" />
        </div>
        <div className="card">
          <div className="card-title">近 5 场 xG 热力图</div>
          <Heatmap rows={heat} />
          <div className="card-title" style={{ marginTop: 16 }}>近期 xG 走势</div>
          <LineChart data={data.all_matches.slice(-8).map((m, i) => ({ label: `R${m.matchweek ?? i + 1}`, value: m.gf }))}
            height={110} color="#12a150" format={(v) => v.toFixed(0)} />
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
        <div className="card">
          <div className="card-title">防守弱点识别 <span className="sub">基于联赛均值对比</span></div>
          {data.weaknesses.length === 0 && <div className="empty">未发现明显短板，对手各项指标均在联赛均值附近</div>}
          {data.weaknesses.map((w, i) => (
            <div className="weakness" key={i}>
              <div className="t">
                <span style={{ color: '#b45309' }}>⚠</span> {w.label}
                <span className="chip amber" style={{ marginLeft: 'auto' }}>偏离 {Math.round(w.severity * 100)}%</span>
              </div>
              <div className="a">
                <span className="bold">数值 {w.value} vs 联赛均值 {w.league_avg}</span><br />
                {w.advice}
              </div>
              <div className="sev-bar"><span style={{ width: `${Math.min(100, w.severity * 180)}%` }} /></div>
            </div>
          ))}
        </div>

        <div className="card">
          <div className="card-title">针对性战术建议</div>
          {data.weaknesses.length === 0 ? (
            <div className="empty">对手较为均衡，建议以我为主、按常规战术执行</div>
          ) : (
            <table className="table">
              <thead><tr><th>对手弱点</th><th>我方策略</th></tr></thead>
              <tbody>
                {data.weaknesses.map((w, i) => (
                  <tr key={i}>
                    <td className="bold" style={{ whiteSpace: 'nowrap' }}>{w.label}</td>
                    <td className="small" style={{ lineHeight: 1.6 }}>{w.advice}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          )}
          <div className="card-title" style={{ marginTop: 18 }}>最近 5 场明细</div>
          <table className="table">
            <thead><tr><th>轮次</th><th>主客</th><th>对手</th><th className="num">比分</th><th className="num">xG</th><th className="num">被 xG</th></tr></thead>
            <tbody>
              {data.last5.matches.map((m, i) => (
                <tr key={i}>
                  <td>{m.matchweek ?? '—'}</td>
                  <td>{m.home ? '主' : '客'}</td>
                  <td>{m.opponent}</td>
                  <td className="num bold" style={{ color: m.result === 'W' ? '#12a150' : m.result === 'D' ? '#64748b' : '#dc2626' }}>{m.gf}-{m.ga}</td>
                  <td className="num">{m.xg_for.toFixed(2)}</td>
                  <td className="num">{m.xg_against.toFixed(2)}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </div>
    </div>
  )
}
