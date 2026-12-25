import { useEffect, useState } from 'react'
import { api, pct } from '../api.js'
import { Loading, ErrorBox, Heatmap, LineChart } from '../charts.jsx'

export default function Dashboard({ team }) {
  const [data, setData] = useState(null)
  const [fx, setFx] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const [d, f] = await Promise.all([api.dashboard(team), api.fixturePredictions()])
      setData(d)
      setFx(f)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [team])

  if (loading) return <Loading />
  if (error) return <ErrorBox message={error} onRetry={load} />
  if (!data) return null

  const me = data.my_team
  const next = data.fixtures.find((f) => f.home_team === team || f.away_team === team)
  const nextPred = next && fx ? fx.fixtures.find((p) => p.match_id === next.match_id) : null
  const xgLine = data.heatmap.map((r) => ({ label: `R${r.matchweek}`, value: r.xg_for }))

  return (
    <div>
      <div className="hero">
        <div>
          <h2>{data.team} · 赛季总览</h2>
          <p>英超 {data.season} 赛季 · 已赛 {me.played} 轮 · 排名第 {me.rank} · {me.pts} 分</p>
        </div>
        <div className="hero-stats">
          <div className="hero-stat"><div className="v">{me.pts}</div><div className="k">积分</div></div>
          <div className="hero-stat"><div className="v">{me.w}/{me.d}/{me.l}</div><div className="k">胜/平/负</div></div>
          <div className="hero-stat"><div className="v">{me.gf}:{me.ga}</div><div className="k">进/失球</div></div>
          <div className="hero-stat"><div className="v">{me.gd > 0 ? '+' : ''}{me.gd}</div><div className="k">净胜球</div></div>
        </div>
      </div>

      <div className="grid grid-4" style={{ marginBottom: 16 }}>
        <div className="card stat-card">
          <div className="label">近 5 场状态</div>
          <div className="row" style={{ gap: 6, marginBottom: 6 }}>
            {data.last5.matches.map((m, i) => (
              <div key={i} className="form-dot"
                style={{ background: m.result === 'W' ? '#12A150' : m.result === 'D' ? '#94a3b8' : '#ef4444' }}>
                {m.result}
              </div>
            ))}
          </div>
          <div className="foot">{data.last5.points} 分 · 进 {data.last5.gf} 失 {data.last5.ga}</div>
        </div>
        <div className="card stat-card">
          <div className="label">近 5 场 xG</div>
          <div className="value" style={{ color: '#12a150' }}>{data.last5.xg_for}</div>
          <div className="foot">失球期望 {data.last5.xg_against} · {data.last5.xg_for > data.last5.xg_against ? '占优' : '劣势'}</div>
        </div>
        <div className="card stat-card">
          <div className="label">阵容规模</div>
          <div className="value">{data.squad.size}</div>
          <div className="foot">平均年龄 {data.squad.avg_age} 岁</div>
        </div>
        <div className="card stat-card">
          <div className="label">下一轮对手</div>
          <div className="value" style={{ fontSize: 19 }}>
            {next ? (next.home_team === team ? next.away_team : next.home_team) : '—'}
          </div>
          <div className="foot">{next ? `${next.date} · ${next.home_team === team ? '主场' : '客场'}` : '暂无赛程'}</div>
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: '1.35fr 1fr', marginBottom: 16 }}>
        <div className="card">
          <div className="card-title">英超积分榜 <span className="sub">{data.season} · 前 10 名</span></div>
          <table className="table">
            <thead>
              <tr><th>#</th><th>球队</th><th className="num">场</th><th className="num">胜</th><th className="num">平</th><th className="num">负</th><th className="num">进/失</th><th className="num">净胜</th><th className="num">积分</th></tr>
            </thead>
            <tbody>
              {data.table.slice(0, 10).map((r) => (
                <tr key={r.team} style={r.team === team ? { background: 'rgba(18,161,80,0.08)' } : undefined}>
                  <td className="bold">{r.rank}</td>
                  <td className="bold">{r.team} {r.team === team && <span className="chip green">我的球队</span>}</td>
                  <td className="num">{r.played}</td><td className="num">{r.w}</td><td className="num">{r.d}</td><td className="num">{r.l}</td>
                  <td className="num">{r.gf}/{r.ga}</td>
                  <td className="num">{r.gd > 0 ? '+' : ''}{r.gd}</td>
                  <td className="num bold">{r.pts}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>

        <div className="card">
          <div className="card-title">我的球队 · 潜力新星 <span className="sub">模型预测 0-100</span></div>
          {data.squad.top_players.map((p) => (
            <div key={p.player_id} className="kv">
              <span><span className="bold">{p.web_name}</span> <span className="chip" style={{ marginLeft: 4 }}>{p.position_label}</span></span>
              <span className="row" style={{ gap: 8 }}>
                <span className="muted small">£{p.now_cost.toFixed(1)}M</span>
                <span className="bold" style={{ color: '#12a150' }}>{p.potential_score.toFixed(0)}</span>
              </span>
            </div>
          ))}
          <div className="card-title" style={{ marginTop: 18 }}>联赛射手榜</div>
          {data.league_top_scorers.slice(0, 5).map((p, i) => (
            <div key={i} className="kv">
              <span><span className="bold">{i + 1}. {p.web_name}</span> <span className="muted small">· {p.team}</span></span>
              <span className="muted small">{p.goals} 球 / {p.assists} 助攻</span>
            </div>
          ))}
        </div>
      </div>

      <div className="grid" style={{ gridTemplateColumns: '1.1fr 1fr', marginBottom: 16 }}>
        <div className="card">
          <div className="card-title">近期 xG 走势 <span className="sub">每轮进攻期望进球</span></div>
          <LineChart data={xgLine} height={190} color="#12a150" format={(v) => v.toFixed(1)} />
        </div>
        <div className="card">
          <div className="card-title">近 5 场 xG 热力图 <span className="sub">绿=进攻 / 红=防守</span></div>
          <Heatmap rows={data.heatmap.slice(-5)} />
        </div>
      </div>

      <div className="card">
        <div className="card-title">下一轮赛程预测 <span className="sub">第 {fx?.matchweek} 轮 · 蒙特卡洛 3,000 次</span></div>
        <div className="grid grid-2">
          {(fx?.fixtures || []).map((f) => (
            <div key={f.match_id} style={{ border: '1px solid var(--line)', borderRadius: 12, padding: '12px 14px' }}>
              <div className="row" style={{ marginBottom: 8 }}>
                <span className="bold">{f.home}</span>
                <span className="muted small">vs</span>
                <span className="bold">{f.away}</span>
                <span className="spacer" />
                <span className="muted small">{f.date}</span>
              </div>
              <div className="prob-bar" style={{ height: 22, fontSize: 11 }}>
                <div style={{ width: `${f.probabilities.home_win * 100}%`, background: '#12A150' }}>{pct(f.probabilities.home_win)}</div>
                <div style={{ width: `${f.probabilities.draw * 100}%`, background: '#94a3b8' }}>{pct(f.probabilities.draw)}</div>
                <div style={{ width: `${f.probabilities.away_win * 100}%`, background: '#ef4444' }}>{pct(f.probabilities.away_win)}</div>
              </div>
              <div className="small muted">期望进球 {f.expected_goals.home} : {f.expected_goals.away}</div>
            </div>
          ))}
        </div>
      </div>
    </div>
  )
}
