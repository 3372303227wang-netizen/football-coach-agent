import { useEffect, useState } from 'react'
import { api, IS_STATIC } from '../api.js'
import { Loading, ErrorBox, useToast } from '../charts.jsx'

function fmtTime(iso) {
  try {
    const d = new Date(iso)
    return d.toLocaleString('zh-CN', { month: '2-digit', day: '2-digit', hour: '2-digit', minute: '2-digit' })
  } catch { return iso }
}

export default function Reports({ team, styleKey, meta }) {
  const [opponent, setOpponent] = useState('')
  const [formation, setFormation] = useState('4-3-3')
  const [style, setStyle] = useState(styleKey || 'balanced')
  const [reports, setReports] = useState([])
  const [loading, setLoading] = useState(true)
  const [building, setBuilding] = useState(false)
  const [error, setError] = useState(null)
  const [built, setBuilt] = useState(null)
  const { show, node } = useToast()

  useEffect(() => { setStyle(styleKey || 'balanced') }, [styleKey])
  useEffect(() => {
    const others = (meta?.teams || []).filter((t) => t !== team)
    setOpponent(others.find((t) => t === 'Man City') || others[0] || '')
  }, [team, meta])

  const load = async () => {
    setLoading(true)
    setError(null)
    try {
      const r = await api.reports()
      setReports(r.reports || [])
    } catch (e) {
      setError(e.message)
    } finally {
      setLoading(false)
    }
  }

  useEffect(() => { load() }, [])

  const build = async () => {
    if (!opponent) return
    setBuilding(true)
    setError(null)
    try {
      const r = await api.buildReport({ team, opponent, formation, style })
      setBuilt(r)
      show('战术手册已生成')
      await load()
    } catch (e) {
      setError(e.message)
    } finally {
      setBuilding(false)
    }
  }

  return (
    <div>
      {node}
      <div className="card" style={{ marginBottom: 16 }}>
        <div className="card-title">生成战术手册 <span className="sub">{IS_STATIC
          ? '一键生成可打印手册（浏览器中另存为 PDF），含对手分析、推荐首发与比赛预测'
          : '一键生成 PDF，含对手分析、推荐首发与比赛预测'}</span></div>
        <div className="row">
          <label className="small muted">我方</label>
          <span className="chip blue">{team}</span>
          <label className="small muted">对手</label>
          <select className="select" value={opponent} onChange={(e) => setOpponent(e.target.value)}>
            {(meta?.teams || []).filter((t) => t !== team).map((t) => <option key={t} value={t}>{t}</option>)}
          </select>
          <label className="small muted">阵型</label>
          <select className="select" value={formation} onChange={(e) => setFormation(e.target.value)}>
            {(meta?.formations || []).map((f) => <option key={f} value={f}>{f}</option>)}
          </select>
          <label className="small muted">风格</label>
          <select className="select" value={style} onChange={(e) => setStyle(e.target.value)}>
            {(meta?.styles || []).map((s) => <option key={s.key} value={s.key}>{s.label}</option>)}
          </select>
          <button className="btn btn-primary" onClick={build} disabled={building || !opponent}>
            {building ? '生成中…' : '📕 一键生成战术手册'}
          </button>
        </div>
        <div className="small muted" style={{ marginTop: 10 }}>
          手册将包含：对手风格画像与弱点、推荐首发阵型图、比赛胜负概率、关键球员与临场调整建议。
        </div>
      </div>

      {error && <ErrorBox message={error} onRetry={load} />}
      {building && <Loading text={IS_STATIC ? '正在生成战术手册…' : '正在生成战术手册 PDF…'} />}

      {built && !building && (
        <div className="card" style={{ marginBottom: 16, borderColor: 'rgba(18,161,80,0.35)', background: 'linear-gradient(135deg, #f0fdf4, #fff)' }}>
          <div className="row">
            <div style={{ fontSize: 34 }}>📕</div>
            <div style={{ flex: 1 }}>
              <div className="bold" style={{ fontSize: 15 }}>{built.file}</div>
              <div className="small muted" style={{ marginTop: 3 }}>战术手册已生成，可直接下载或在浏览器中查看</div>
            </div>
            <a className="btn btn-primary" href={built.url} target="_blank" rel="noreferrer">
              {IS_STATIC ? '打开战术手册（可打印 / 另存为 PDF）' : '下载 / 查看 PDF'}
            </a>
          </div>
        </div>
      )}

      <div className="card">
        <div className="card-title">历史战术手册 <span className="sub">{reports.length} 份</span></div>
        {loading ? <Loading text="加载报告列表…" /> : (
          <table className="table">
            <thead><tr><th>文件</th><th>生成时间</th><th className="num">大小</th><th></th></tr></thead>
            <tbody>
              {reports.map((r) => (
                <tr key={r.file}>
                  <td className="bold">📕 {r.file}</td>
                  <td className="muted">{fmtTime(r.created)}</td>
                  <td className="num muted">{(r.size / 1024).toFixed(0)} KB</td>
                  <td style={{ textAlign: 'right' }}>
                    <a className="btn btn-sm" href={r.url} target="_blank" rel="noreferrer">{IS_STATIC ? '查看' : '查看 PDF'}</a>
                  </td>
                </tr>
              ))}
              {reports.length === 0 && <tr><td colSpan={4}><div className="empty">还没有生成过战术手册</div></td></tr>}
            </tbody>
          </table>
        )}
      </div>
    </div>
  )
}
