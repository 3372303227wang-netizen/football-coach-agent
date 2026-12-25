import { useEffect, useMemo, useRef, useState } from 'react'
import { api, POSITION_COLORS } from '../api.js'
import { Loading, ErrorBox, RadarChart, BarChart, Gauge } from '../charts.jsx'

const EVAL_LABELS = {
  attack: '进攻能力', finishing: '终结效率', defense: '防守能力',
  creativity: '组织创造', availability: '出勤稳定', potential: '成长潜力',
  style_alignment: '风格契合',
}

export default function Lineup({ team, styleKey, meta }) {
  const [formation, setFormation] = useState('4-3-3')
  const [style, setStyle] = useState(styleKey || 'balanced')
  const [res, setRes] = useState(null)
  const [error, setError] = useState(null)
  const [loading, setLoading] = useState(true)
  const [selected, setSelected] = useState(null)   // slot index whose picker is open
  const [squad, setSquad] = useState([])
  const [squadLoading, setSquadLoading] = useState(false)
  const [dragFrom, setDragFrom] = useState(null)
  const [dragOver, setDragOver] = useState(null)

  useEffect(() => { setStyle(styleKey || 'balanced') }, [styleKey])

  const idsOf = (players) => players.map((p) => (p.player ? p.player.player_id : null))

  const evaluate = async (players, fm = formation, st = style) => {
    try {
      const r = await api.lineupEval({ team, formation: fm, style: st, player_ids: idsOf(players) })
      setRes(r)
    } catch (e) {
      setError(e.message)
    }
  }

  const autoPick = async (fm = formation, st = style) => {
    setLoading(true)
    setError(null)
    setSelected(null)
    try {
      const r = await api.lineupAuto({ team, formation: fm, style: st })
      setRes(r)
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { autoPick(formation, style) }, [team, formation, style])

  useEffect(() => {
    let alive = true
    setSquadLoading(true)
    api.players({ team, limit: 80 }).then((d) => {
      if (alive) setSquad(d.players || [])
    }).catch(() => {}).finally(() => alive && setSquadLoading(false))
    return () => { alive = false }
  }, [team])

  const assign = async (slotIdx, player) => {
    if (!res) return
    const players = res.players.map((p) => ({ ...p }))
    // if this player is already elsewhere in the XI, swap them
    const existing = players.findIndex((p) => p.player && p.player.player_id === player.player_id)
    if (existing >= 0 && existing !== slotIdx) {
      const tmp = players[existing].player
      players[existing].player = players[slotIdx].player
      players[slotIdx].player = tmp
    } else {
      players[slotIdx].player = player
    }
    setRes({ ...res, players })
    setSelected(null)
    await evaluate(players)
  }

  const swapSlots = async (a, b) => {
    if (!res || a === b) return
    const players = res.players.map((p) => ({ ...p }))
    const tmp = players[a].player
    players[a].player = players[b].player
    players[b].player = tmp
    setRes({ ...res, players })
    await evaluate(players)
  }

  const ev = res?.evaluation
  const radar = useMemo(() => {
    if (!ev) return {}
    return Object.fromEntries(Object.entries(EVAL_LABELS).map(([k, label]) => [label, ev[k] ?? 0]))
  }, [ev])

  const pickerPos = selected != null ? res.players[selected]?.pos : null
  const pickerPlayers = useMemo(() => {
    if (!pickerPos) return squad
    const own = squad.filter((p) => p.position === pickerPos)
    const others = squad.filter((p) => p.position !== pickerPos)
    return [...own, ...others]
  }, [squad, pickerPos])

  const inXI = new Set(res ? res.players.filter((p) => p.player).map((p) => p.player.player_id) : [])

  return (
    <div>
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="row">
          <div>
            <div className="bold" style={{ fontSize: 16 }}>{team} · 首发阵容模拟器</div>
            <div className="small muted" style={{ marginTop: 3 }}>拖拽球员交换位置，或点击球场上的位置挑选球员；阵容评分实时刷新</div>
          </div>
          <div className="spacer" />
          <label className="small muted">阵型</label>
          <select className="select" value={formation} onChange={(e) => setFormation(e.target.value)}>
            {(meta?.formations || ['4-3-3', '4-4-2', '4-2-3-1', '3-5-2', '5-3-2', '4-1-4-1']).map((f) => <option key={f} value={f}>{f}</option>)}
          </select>
          <label className="small muted">战术风格</label>
          <select className="select" value={style} onChange={(e) => setStyle(e.target.value)}>
            {(meta?.styles || []).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
          </select>
          <button className="btn btn-primary" onClick={() => autoPick(formation, style)}>⚡ 自动选人</button>
        </div>
      </div>

      {loading && <Loading text="正在生成首发阵容…" />}
      {error && <ErrorBox message={error} onRetry={() => autoPick(formation, style)} />}

      {!loading && !error && res && (
        <div className="lineup-wrap">
          <div>
            <div className="card" style={{ padding: 14 }}>
              <div className="pitch">
                <div className="pitch-lines" />
                <div className="pitch-box top" />
                <div className="pitch-box bottom" />
                {res.players.map((p, i) => (
                  <div key={i}
                    className={`slot ${selected === i ? 'selected' : ''} ${dragOver === i && dragFrom !== i ? 'drag-over' : ''}`}
                    style={{ left: `${p.y}%`, top: `${100 - p.x}%` }}
                    draggable={!!p.player}
                    onDragStart={() => setDragFrom(i)}
                    onDragEnd={() => { setDragFrom(null); setDragOver(null) }}
                    onDragOver={(e) => { e.preventDefault(); setDragOver(i) }}
                    onDrop={(e) => { e.preventDefault(); if (dragFrom != null) swapSlots(dragFrom, i); setDragFrom(null); setDragOver(null) }}
                    onClick={() => setSelected(selected === i ? null : i)}
                    title={p.player ? `${p.player.name} · ${p.player.position_label}` : p.label}
                  >
                    <div className={`slot-avatar ${p.player ? '' : 'empty'}`}
                      style={p.player ? { borderColor: POSITION_COLORS[p.player.position] } : undefined}>
                      {p.player ? p.player.web_name : '+'}
                    </div>
                    <div className="slot-name">{p.player ? p.player.web_name : p.label}</div>
                    <div className="slot-role">{p.role}</div>
                    {p.player && p.player.status && p.player.status !== 'a' && (
                      <span className="slot-status" title={
                        p.player.status === 'i' ? '伤停，可能无法出场'
                          : p.player.status === 'd' ? '出场存疑'
                            : p.player.status === 's' ? '停赛'
                              : p.player.status === 'u' ? '暂无出场资格，可能无法出场' : '状态未知'
                      }>
                        {p.player.status === 'i' ? '伤' : p.player.status === 'd' ? '疑' : p.player.status === 's' ? '停' : p.player.status === 'u' ? '缺' : '?'}
                      </span>
                    )}
                  </div>
                ))}
              </div>
              <div className="row small muted" style={{ marginTop: 10, justifyContent: 'space-between' }}>
                <span>🟢 圆环颜色 = 位置：{Object.entries({ GKP: '门将', DEF: '后卫', MID: '中场', FWD: '前锋' }).map(([k, v]) => (
                  <span key={k} style={{ marginLeft: 8 }}><span style={{ display: 'inline-block', width: 8, height: 8, borderRadius: 99, background: POSITION_COLORS[k], marginRight: 3 }} />{v}</span>
                ))}</span>
                <span>拖拽任意两名球员可交换位置</span>
              </div>
            </div>

            <div className="card" style={{ marginTop: 16 }}>
              <div className="card-title">替补席 <span className="sub">{res.bench?.length || 0} 人</span></div>
              <div className="grid grid-4">
                {(res.bench || []).map((b) => (
                  <div key={b.player_id} style={{ border: '1px solid var(--line)', borderRadius: 10, padding: '8px 10px' }}>
                    <div className="row">
                      <span className="chip" style={{ background: `${POSITION_COLORS[b.position]}22`, color: POSITION_COLORS[b.position] }}>{b.position_label}</span>
                      <span className="bold" style={{ fontSize: 12.5 }}>{b.web_name}</span>
                    </div>
                    <div className="small muted" style={{ marginTop: 4 }}>适配 {b.fit_score.toFixed(0)} · 积分 {b.total_points.toFixed(0)} · £{b.now_cost.toFixed(1)}M</div>
                  </div>
                ))}
                {(res.bench || []).length === 0 && <div className="empty">无可用替补</div>}
              </div>
            </div>
          </div>

          <div>
            {selected != null && (
              <div className="card" style={{ marginBottom: 16 }}>
                <div className="card-title">
                  选择 {res.players[selected].label}（{res.players[selected].role}）
                  <span className="sub"><button className="btn btn-sm" onClick={() => setSelected(null)}>收起</button></span>
                </div>
                {squadLoading && <Loading text="加载阵容…" />}
                <div className="picker">
                  {pickerPlayers.map((pl) => (
                    <div key={pl.player_id}
                      className={`picker-row ${inXI.has(pl.player_id) ? 'current' : ''}`}
                      onClick={() => assign(selected, pl)}>
                      <span className="picker-pos" style={{ background: POSITION_COLORS[pl.position] }}>{pl.position}</span>
                      <div style={{ flex: 1 }}>
                        <div className="bold" style={{ fontSize: 13 }}>{pl.web_name} {inXI.has(pl.player_id) && <span className="chip green" style={{ marginLeft: 4 }}>已在阵中</span>}</div>
                        <div className="small muted">{pl.age.toFixed(0)} 岁 · £{pl.now_cost.toFixed(1)}M · 积分 {pl.total_points.toFixed(0)}</div>
                      </div>
                      <span className="bold" style={{ color: '#12a150' }}>{pl.potential_score.toFixed(0)}</span>
                    </div>
                  ))}
                </div>
              </div>
            )}

            <div className="card" style={{ marginBottom: 16 }}>
              <div className="card-title">阵容评分 <span className="sub">{res.formation} · {res.style}</span></div>
              <div className="grid" style={{ gridTemplateColumns: '1fr 1fr', alignItems: 'center' }}>
                <RadarChart values={radar} size={215} />
                <div style={{ textAlign: 'center' }}>
                  <Gauge value={Math.round((ev.attack + ev.defense + ev.creativity + ev.style_alignment) / 4)} label="综合评分" color="#12a150" />
                  <div className="small muted" style={{ marginTop: 8 }}>位置合规 {ev.valid_positions}/{ev.total} · 已填 {ev.filled}/{ev.total}</div>
                  <div className="small muted">控球倾向 {pctSafe(ev.team_possession_proxy)}</div>
                </div>
              </div>
              <div style={{ marginTop: 12 }}>
                <BarChart horizontal data={Object.entries(EVAL_LABELS).map(([k, label]) => ({ label, value: ev[k] ?? 0 }))}
                  format={(v) => v.toFixed(0)} color="#1b4478" />
              </div>
            </div>

            <div className="card">
              <div className="card-title">教练提示</div>
              {res.warnings?.length ? res.warnings.map((w, i) => (
                <div key={i} className="weakness" style={{ marginBottom: 8 }}>
                  <div className="a" style={{ marginTop: 0 }}>⚠ {w}</div>
                </div>
              )) : <div className="small muted">阵容完整、位置匹配良好，无风险提示。</div>}
              <div className="small muted" style={{ marginTop: 10, lineHeight: 1.65 }}>
                评分基于球员赛季数据、潜力模型与战术风格权重综合计算，仅作为排兵参考。
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

function pctSafe(v) { return v == null ? '—' : `${(v * 100).toFixed(1)}%` }
