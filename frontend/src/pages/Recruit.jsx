import { useEffect, useState } from 'react'
import { api, pct, money, POSITION_COLORS } from '../api.js'
import { Loading, ErrorBox, RadarChart, BarChart, Gauge } from '../charts.jsx'

const STYLE_HINT = {
  possession: '偏好控球推进，需要技术型、传球好的球员',
  counter: '偏好防守反击，需要速度快、终结强的球员',
  pressing: '偏好高位逼抢，需要跑动强、体能好的球员',
  balanced: '均衡打法，攻防两端兼顾',
}

function PlayerModal({ playerId, onClose }) {
  const [p, setP] = useState(null)
  const [err, setErr] = useState(null)

  useEffect(() => {
    let alive = true
    api.player(playerId).then((d) => alive && setP(d)).catch((e) => alive && setErr(e.message))
    return () => { alive = false }
  }, [playerId])

  return (
    <div className="modal-mask" onClick={onClose}>
      <div className="modal" onClick={(e) => e.stopPropagation()}>
        {err && <ErrorBox message={err} />}
        {!p && !err && <Loading text="加载球员档案…" />}
        {p && (
          <>
            <div className="modal-head">
              <div className="player-avatar" style={{ width: 54, height: 54, fontSize: 19, borderRadius: 15 }}>
                {p.web_name.slice(0, 2).toUpperCase()}
              </div>
              <div>
                <h3>{p.name} <span className="chip blue" style={{ marginLeft: 6 }}>{p.position_label}</span></h3>
                <div className="small muted">{p.team} · {p.age} 岁 · 身价 {money(p.now_cost)} · 状态 {p.status === 'a' ? '可出场' : p.status === 'd' ? '存疑' : p.status === 'i' ? '伤停' : '停赛'}</div>
              </div>
              <button className="modal-close" onClick={onClose}>✕</button>
            </div>

            <div className="grid" style={{ gridTemplateColumns: '1fr 1fr 1.15fr' }}>
              <div>
                <div className="card-title">能力雷达</div>
                <RadarChart values={p.radar} size={230} />
              </div>
              <div>
                <div className="card-title">赛季数据</div>
                <div className="kv"><span className="k">出场 / 首发</span><span className="bold">{p.starts} / {p.minutes} 分钟</span></div>
                <div className="kv"><span className="k">进球 / 助攻</span><span className="bold">{p.goals} / {p.assists}</span></div>
                <div className="kv"><span className="k">xG / xA</span><span className="bold">{p.xg.toFixed(2)} / {p.xa.toFixed(2)}</span></div>
                <div className="kv"><span className="k">总积分</span><span className="bold">{p.total_points.toFixed(0)}</span></div>
                <div className="kv"><span className="k">预测赛季积分</span><span className="bold" style={{ color: '#12a150' }}>{p.predicted_points.toFixed(0)}</span></div>
                <div className="kv"><span className="k">潜力评分</span><span className="bold">{p.potential_score.toFixed(1)}</span></div>
                {p.news && <div className="weakness" style={{ marginTop: 10 }}><div className="a">📰 {p.news}</div></div>}
              </div>
              <div>
                <div className="card-title">近 5 个赛季积分走势</div>
                <BarChart data={(p.season_history || []).map((s) => ({ label: s.season.slice(2), value: s.total_points }))}
                  height={170} color="#1b4478" format={(v) => v.toFixed(0)} />
                <div className="card-title" style={{ marginTop: 14 }}>最近 5 场表现</div>
                <table className="table">
                  <thead><tr><th>轮</th><th>对手</th><th className="num">分钟</th><th className="num">进球</th><th className="num">积分</th></tr></thead>
                  <tbody>
                    {(p.recent_matches || []).slice(-5).map((m, i) => (
                      <tr key={i}>
                        <td>{m.round}</td><td>{m.home ? '主' : '客'}</td>
                        <td className="num">{m.minutes}</td><td className="num">{m.goals}</td><td className="num bold">{m.points}</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            </div>
          </>
        )}
      </div>
    </div>
  )
}

export default function Recruit({ team, styleKey }) {
  const [needs, setNeeds] = useState(null)
  const [pos, setPos] = useState('')
  const [budget, setBudget] = useState('')
  const [maxAge, setMaxAge] = useState('')
  const [style, setStyle] = useState(styleKey || 'balanced')
  const [data, setData] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [detail, setDetail] = useState(null)

  useEffect(() => { setStyle(styleKey || 'balanced') }, [styleKey])

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const params = { team, style }
      if (pos) params.position = pos
      if (budget) params.budget = budget
      if (maxAge) params.max_age = maxAge
      const d = await api.recruit(params)
      setData(d)
      setNeeds(d.needs)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [team, style, pos, budget, maxAge])

  const cands = data?.candidates || []
  // Backend returns candidates sorted by a composite score; the "best fit"
  // highlight should use the player with the highest style fit among them.
  const top = cands.length ? [...cands].sort((a, b) => b.fit_score - a.fit_score)[0] : null
  const top8 = [...cands].sort((a, b) => b.fit_score - a.fit_score).slice(0, 8)

  return (
    <div>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="row" style={{ marginBottom: 12 }}>
          <div>
            <div className="bold" style={{ fontSize: 16 }}>{team} · 阵容需求诊断</div>
            <div className="small muted" style={{ marginTop: 3 }}>依据当前阵容人数与位置缺口自动识别引援优先级</div>
          </div>
          <div className="spacer" />
          <span className="chip green">战术风格：{STYLE_HINT[style]}</span>
        </div>
        <div className="grid grid-4">
          {(needs || []).map((n) => (
            <div key={n.position} style={{ border: '1px solid var(--line)', borderRadius: 11, padding: '11px 13px' }}>
              <div className="row" style={{ marginBottom: 6 }}>
                <span className="chip" style={{ background: `${POSITION_COLORS[n.position]}22`, color: POSITION_COLORS[n.position] }}>{n.label}</span>
                <span className="spacer" />
                <span className={`chip ${n.need > 0 ? (n.need >= 2 ? 'red' : 'amber') : 'green'}`}>{n.need_label}</span>
              </div>
              <div className="bold" style={{ fontSize: 18 }}>{n.have}<span className="muted" style={{ fontSize: 12 }}> / {n.target}</span></div>
              <div className="small muted">现有 {n.have} 人 · 目标 {n.target} 人{n.need > 0 ? ` · 缺口 ${n.need}` : ''}</div>
            </div>
          ))}
        </div>
      </div>

      <div className="card" style={{ marginBottom: 16 }}>
        <div className="row">
          <div className="bold">筛选条件</div>
          <div className="spacer" />
          <select className="select" value={pos} onChange={(e) => setPos(e.target.value)}>
            <option value="">全部位置</option>
            <option value="GKP">门将</option><option value="DEF">后卫</option>
            <option value="MID">中场</option><option value="FWD">前锋</option>
          </select>
          <select className="select" value={budget} onChange={(e) => setBudget(e.target.value)}>
            <option value="">不限身价</option>
            <option value="5">≤ £5M</option><option value="7">≤ £7M</option>
            <option value="10">≤ £10M</option><option value="15">≤ £15M</option>
          </select>
          <select className="select" value={maxAge} onChange={(e) => setMaxAge(e.target.value)}>
            <option value="">不限年龄</option>
            <option value="21">≤ 21 岁</option><option value="24">≤ 24 岁</option>
            <option value="27">≤ 27 岁</option><option value="30">≤ 30 岁</option>
          </select>
          <select className="select" value={style} onChange={(e) => setStyle(e.target.value)}>
            <option value="possession">传控</option><option value="counter">防守反击</option>
            <option value="pressing">高位逼抢</option><option value="balanced">均衡</option>
          </select>
        </div>
      </div>

      {loading && <Loading text="正在匹配候选球员…" />}
      {error && <ErrorBox message={error} onRetry={load} />}

      {!loading && !error && data && (
        <>
          <div className="grid grid-3" style={{ marginBottom: 16 }}>
            <div className="card">
              <div className="card-title">最佳适配候选</div>
              {top ? (
                <div style={{ textAlign: 'center' }}>
                  <div className="bold" style={{ fontSize: 18 }}>{top.name}</div>
                  <div className="small muted" style={{ marginBottom: 8 }}>{top.team} · {top.position_label} · {top.age} 岁 · {money(top.now_cost)}</div>
                  <Gauge value={Math.round(top.fit_score)} label="风格适配度" color="#12a150" />
                  <div className="row" style={{ justifyContent: 'center', marginTop: 8 }}>
                    <span className="chip blue">潜力 {top.potential_score.toFixed(0)}</span>
                    <span className="chip amber">性价比 {top.value_score.toFixed(0)}</span>
                    <button className="btn btn-sm" onClick={() => setDetail(top.player_id)}>球员档案</button>
                  </div>
                </div>
              ) : <div className="empty">没有符合条件的球员</div>}
            </div>
            <div className="card">
              <div className="card-title">候选球员能力雷达 <span className="sub">最佳候选</span></div>
              {top ? <RadarChart values={top.radar} size={230} /> : <div className="empty">—</div>}
            </div>
            <div className="card">
              <div className="card-title">候选适配度排行</div>
              <BarChart horizontal data={top8.map((c) => ({ label: c.web_name, value: c.fit_score }))}
                format={(v) => v.toFixed(0)} color="#12a150" />
            </div>
          </div>

          <div className="card">
            <div className="card-title">引援候选清单 <span className="sub">共 {cands.length} 人 · 点击查看球员档案</span></div>
            <table className="table">
              <thead>
                <tr>
                  <th>球员</th><th>球队</th><th>位置</th><th className="num">年龄</th><th className="num">身价</th>
                  <th className="num">进球</th><th className="num">助攻</th><th className="num">潜力</th>
                  <th className="num">适配度</th><th className="num">性价比</th><th></th>
                </tr>
              </thead>
              <tbody>
                {cands.map((c) => (
                  <tr key={c.player_id} onClick={() => setDetail(c.player_id)} style={{ cursor: 'pointer' }}>
                    <td className="bold">{c.web_name}<div className="small muted" style={{ fontWeight: 400 }}>{c.name}</div></td>
                    <td>{c.team}</td>
                    <td><span className="chip" style={{ background: `${POSITION_COLORS[c.position]}22`, color: POSITION_COLORS[c.position] }}>{c.position_label}</span></td>
                    <td className="num">{c.age.toFixed(0)}</td>
                    <td className="num">{money(c.now_cost)}</td>
                    <td className="num">{c.goals}</td>
                    <td className="num">{c.assists}</td>
                    <td className="num"><span className="bold" style={{ color: '#1b4478' }}>{c.potential_score.toFixed(0)}</span></td>
                    <td className="num"><span className="bold" style={{ color: '#12a150' }}>{c.fit_score.toFixed(0)}</span></td>
                    <td className="num">{c.value_score.toFixed(0)}</td>
                    <td><button className="btn btn-sm" onClick={(e) => { e.stopPropagation(); setDetail(c.player_id) }}>档案</button></td>
                  </tr>
                ))}
                {cands.length === 0 && <tr><td colSpan={11}><div className="empty">没有符合条件的候选球员，请放宽筛选条件</div></td></tr>}
              </tbody>
            </table>
          </div>
        </>
      )}

      {detail && <PlayerModal playerId={detail} onClose={() => setDetail(null)} />}
    </div>
  )
}
