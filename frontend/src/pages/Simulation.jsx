import { useEffect, useState } from 'react'
import { api, pct } from '../api.js'
import { Loading, ErrorBox, BarChart } from '../charts.jsx'

const ACTION_LABELS = {
  tempo_up: '加快节奏', keep_shape: '保持阵型', high_press: '高位逼抢',
  all_out: '全线压上', low_block: '低位防守', sub_defender: '换上防守球员',
}

export default function Simulation({ team, meta }) {
  const teams = (meta?.teams || []).filter((t) => t !== team)
  const [home, setHome] = useState(team)
  const [away, setAway] = useState(teams.find((t) => t === 'Man City') || teams[0] || 'Liverpool')
  const [nSims, setNSims] = useState(10000)
  const [homeBoost, setHomeBoost] = useState(1.0)
  const [awayBoost, setAwayBoost] = useState(1.0)
  const [sim, setSim] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(false)

  const [minute, setMinute] = useState(60)
  const [scoreDiff, setScoreDiff] = useState(0)
  const [tact, setTact] = useState(null)
  const [tactErr, setTactErr] = useState(null)
  const [tactLoading, setTactLoading] = useState(false)

  useEffect(() => {
    setHome(team)
    setAway((prev) => (prev === team ? (teams.find((t) => t === 'Liverpool') || teams[0]) : prev))
  }, [team])

  const runSim = async () => {
    setLoading(true)
    setError(null)
    try {
      const r = await api.simulate({ home, away, n_sims: nSims, home_boost: homeBoost, away_boost: awayBoost })
      setSim(r)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  const runTact = async () => {
    setTactLoading(true)
    setTactErr(null)
    try {
      const r = await api.tactical({ home, away, minute, score_diff: scoreDiff })
      setTact(r)
    } catch (e) {
      setTactErr(e.message)
    } finally {
      setTactLoading(false)
    }
  }

  useEffect(() => { runSim() }, [home, away])

  const pr = sim?.probabilities
  const xg = sim?.expected_goals

  return (
    <div>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="row">
          <div>
            <div className="bold" style={{ fontSize: 16 }}>赛前比赛模拟</div>
            <div className="small muted" style={{ marginTop: 3 }}>基于球队近况、xG、Elo 与泊松模型，蒙特卡洛推演比赛走势</div>
          </div>
          <div className="spacer" />
          <select className="select" value={home} onChange={(e) => setHome(e.target.value)}>
            {(meta?.teams || []).map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <span className="muted bold">VS</span>
          <select className="select" value={away} onChange={(e) => setAway(e.target.value)}>
            {(meta?.teams || []).map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <select className="select" value={nSims} onChange={(e) => setNSims(Number(e.target.value))}>
            <option value={2000}>2,000 次</option><option value={5000}>5,000 次</option>
            <option value={10000}>10,000 次</option><option value={20000}>20,000 次</option>
          </select>
          <button className="btn btn-primary" onClick={runSim} disabled={loading}>{loading ? '推演中…' : '▶ 开始模拟'}</button>
        </div>
        <div className="grid grid-2" style={{ marginTop: 14 }}>
          <div className="slider-row">
            <label>{home} 状态系数</label>
            <input type="range" min="0.6" max="1.5" step="0.05" value={homeBoost}
              onChange={(e) => setHomeBoost(Number(e.target.value))} />
            <span className="val">{homeBoost.toFixed(2)}</span>
          </div>
          <div className="slider-row">
            <label>{away} 状态系数</label>
            <input type="range" min="0.6" max="1.5" step="0.05" value={awayBoost}
              onChange={(e) => setAwayBoost(Number(e.target.value))} />
            <span className="val">{awayBoost.toFixed(2)}</span>
          </div>
        </div>
      </div>

      {error && <ErrorBox message={error} onRetry={runSim} />}
      {loading && !sim && <Loading text="正在进行蒙特卡洛推演…" />}

      {sim && (
        <>
          <div className="grid" style={{ gridTemplateColumns: '1.2fr 1fr', marginBottom: 16 }}>
            <div className="card">
              <div className="card-title">胜负概率 <span className="sub">{sim.n_sims.toLocaleString()} 次模拟</span></div>
              <div className="row" style={{ justifyContent: 'space-between', marginBottom: 4 }}>
                <span className="bold">{sim.home}</span>
                <span className="muted small">期望进球 {xg.home} : {xg.away}</span>
                <span className="bold">{sim.away}</span>
              </div>
              <div className="prob-bar">
                <div style={{ width: `${pr.home_win * 100}%`, background: '#12A150' }}>{pct(pr.home_win)}</div>
                <div style={{ width: `${pr.draw * 100}%`, background: '#94a3b8' }}>{pct(pr.draw)}</div>
                <div style={{ width: `${pr.away_win * 100}%`, background: '#ef4444' }}>{pct(pr.away_win)}</div>
              </div>
              <div className="prob-labels">
                <span>主胜</span><span>平局</span><span>客胜</span>
              </div>
              <div className="grid grid-3" style={{ marginTop: 14 }}>
                <div className="card stat-card" style={{ boxShadow: 'none', background: '#f8fafc' }}>
                  <div className="label">大于 2.5 球</div>
                  <div className="value" style={{ fontSize: 20 }}>{pct(sim.over_2_5)}</div>
                </div>
                <div className="card stat-card" style={{ boxShadow: 'none', background: '#f8fafc' }}>
                  <div className="label">双方都进球</div>
                  <div className="value" style={{ fontSize: 20 }}>{pct(sim.btts)}</div>
                </div>
                <div className="card stat-card" style={{ boxShadow: 'none', background: '#f8fafc' }}>
                  <div className="label">期望积分</div>
                  <div className="value" style={{ fontSize: 20 }}>{sim.expected_points.home} : {sim.expected_points.away}</div>
                </div>
              </div>
              {sim.xgboost_probabilities && (
                <div className="small muted" style={{ marginTop: 10 }}>
                  XGBoost 赛果模型交叉验证：主胜 {pct(sim.xgboost_probabilities.home_win)} / 平 {pct(sim.xgboost_probabilities.draw)} / 客胜 {pct(sim.xgboost_probabilities.away_win)}
                </div>
              )}
            </div>

            <div className="card">
              <div className="card-title">最可能比分 <span className="sub">Top 8</span></div>
              <div className="score-grid">
                {(sim.top_scores || []).slice(0, 8).map((s, i) => (
                  <div className="score-cell" key={i}>
                    <div className="s">{s.home} : {s.away}</div>
                    <div className="p">{pct(s.prob)}</div>
                  </div>
                ))}
              </div>
            </div>
          </div>

          <div className="card" style={{ marginBottom: 16 }}>
            <div className="card-title">关键实力对比 <span className="sub">Elo 与近况特征</span></div>
            <div className="grid grid-4">
              {[
                ['Elo 评分', sim.features.home_elo?.toFixed(0), sim.features.away_elo?.toFixed(0)],
                ['近期场均积分', sim.features.h_pts?.toFixed(2), sim.features.a_pts?.toFixed(2)],
                ['近期场均进球', sim.features.h_gf?.toFixed(2), sim.features.a_gf?.toFixed(2)],
                ['近期场均 xG', sim.features.h_xgf?.toFixed(2), sim.features.a_xgf?.toFixed(2)],
              ].map(([label, h, a]) => (
                <div key={label} className="card stat-card" style={{ boxShadow: 'none', background: '#f8fafc' }}>
                  <div className="label">{label}</div>
                  <div className="row" style={{ justifyContent: 'space-between', fontWeight: 700, fontSize: 16 }}>
                    <span style={{ color: Number(h) >= Number(a) ? '#12a150' : '#334155' }}>{h}</span>
                    <span className="muted" style={{ fontSize: 11 }}>vs</span>
                    <span style={{ color: Number(a) >= Number(h) ? '#12a150' : '#334155' }}>{a}</span>
                  </div>
                </div>
              ))}
            </div>
          </div>
        </>
      )}

      <div className="card">
        <div className="card-title">赛中实时调整（MCTS 战术推演） <span className="sub">蒙特卡洛树搜索 · 期望积分最大化</span></div>
        <div className="row" style={{ marginBottom: 14 }}>
          <label className="small muted">比赛分钟</label>
          <input type="range" min="15" max="90" step="5" value={minute}
            onChange={(e) => setMinute(Number(e.target.value))} style={{ width: 200, accentColor: '#12a150' }} />
          <span className="bold" style={{ width: 44 }}>{minute}'</span>
          <label className="small muted" style={{ marginLeft: 12 }}>比分差（主队视角）</label>
          <select className="select" value={scoreDiff} onChange={(e) => setScoreDiff(Number(e.target.value))}>
            {[-3, -2, -1, 0, 1, 2, 3].map((d) => <option key={d} value={d}>{d > 0 ? `领先 ${d} 球` : d < 0 ? `落后 ${-d} 球` : '平局'}</option>)}
          </select>
          <button className="btn btn-navy" onClick={runTact} disabled={tactLoading}>{tactLoading ? '推演中…' : '⚡ 推演最佳调整'}</button>
        </div>
        {tactErr && <ErrorBox message={tactErr} />}
        {tact && (
          <div className="grid" style={{ gridTemplateColumns: '1fr 1fr' }}>
            <div>
              <div className="card-title">各战术动作期望积分 <span className="sub">越高越优</span></div>
              <BarChart horizontal
                data={Object.entries(tact.action_values).map(([k, v]) => ({
                  label: k, value: v, color: k === tact.best_action ? '#12a150' : '#94a3b8',
                }))}
                format={(v) => v.toFixed(2)} />
              <div className="small muted" style={{ marginTop: 8 }}>基准赛果：主胜 {pct(tact.base_probabilities.home_win)} / 平 {pct(tact.base_probabilities.draw)} / 客胜 {pct(tact.base_probabilities.away_win)}</div>
            </div>
            <div>
              <div className="card-title">推荐战术调整</div>
              <div style={{ background: 'linear-gradient(135deg, #0b1f3a, #0e5a3a)', color: '#fff', borderRadius: 14, padding: '18px 20px', marginBottom: 12 }}>
                <div style={{ fontSize: 12, color: '#9fb4cd', marginBottom: 4 }}>{minute}' · {scoreDiff > 0 ? `领先 ${scoreDiff} 球` : scoreDiff < 0 ? `落后 ${-scoreDiff} 球` : '平局'}</div>
                <div style={{ fontSize: 24, fontWeight: 800 }}>{tact.best_action}</div>
                <div style={{ fontSize: 12.5, color: '#cbd5e1', marginTop: 6 }}>
                  期望积分 {tact.action_values[tact.best_action]?.toFixed(2)}，相对基准 {pct(tact.base_probabilities.home_win)} 主胜概率
                </div>
              </div>
              <table className="table">
                <thead><tr><th>候选动作</th><th className="num">期望积分</th><th className="num">搜索访问次数</th></tr></thead>
                <tbody>
                  {Object.entries(tact.action_values).sort((a, b) => b[1] - a[1]).map(([k, v]) => (
                    <tr key={k}>
                      <td className="bold">{k}</td>
                      <td className="num">{v.toFixed(3)}</td>
                      <td className="num">{tact.visits[k]}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </div>
        )}
        {!tact && !tactErr && (
          <div className="empty">选择比赛分钟与比分差，点击「推演最佳调整」查看 MCTS 推荐的临场战术</div>
        )}
      </div>
    </div>
  )
}
