/* Browser-side engine for the pure-static (GitHub Pages) build.
 *
 * It mirrors the FastAPI backend (backend/app) one-for-one:
 *   - opponent scouting / weaknesses            -> scout()
 *   - player list, profile, potential ranking   -> players(), player(), potential()
 *   - recruitment fit + squad needs             -> recruit()
 *   - formation auto-pick + lineup evaluation   -> lineupAuto(), lineupEval()
 *   - Poisson + Dixon-Coles Monte Carlo         -> simulate()
 *   - in-game MCTS                              -> tactical()
 *   - printable tactical handbook               -> buildReport(), reports()
 *
 * Everything is pre-computed by scripts/export_static.py into data.json; this
 * module only does the light-weight maths that used to run in Python.
 */

const BASE = import.meta.env.BASE_URL || '/'
const PREFS_KEY = 'fca_prefs'
const REPORTS_KEY = 'fca_reports'

let dataPromise = null

export function loadData() {
  if (!dataPromise) {
    dataPromise = fetch(`${BASE}data.json`).then((r) => {
      if (!r.ok) throw new Error(`数据加载失败 (${r.status})`)
      return r.json()
    }).catch((e) => { dataPromise = null; throw e })
  }
  return dataPromise
}

// ---------------------------------------------------------------------------
// small helpers
// ---------------------------------------------------------------------------
const round = (v, d = 0) => { const p = 10 ** d; return Math.round(v * p) / p }
const sum = (arr, f = (x) => x) => arr.reduce((a, x) => a + f(x), 0)
const mean = (arr) => (arr.length ? sum(arr) / arr.length : 0)

function mulberry32(seed) {
  let a = seed >>> 0
  return () => {
    a |= 0; a = (a + 0x6D2B79F5) | 0
    let t = Math.imul(a ^ (a >>> 15), 1 | a)
    t = (t + Math.imul(t ^ (t >>> 7), 61 | t)) ^ t
    return ((t ^ (t >>> 14)) >>> 0) / 4294967296
  }
}

const POSITION_LABELS = { GKP: '门将', DEF: '后卫', MID: '中场', FWD: '前锋' }
const posLabel = (p) => POSITION_LABELS[p] || p

const STYLE_LABELS = { possession: '传控', counter: '防守反击', pressing: '高位逼抢', balanced: '均衡' }
const STYLE_KEYS = ['possession', 'counter', 'pressing', 'balanced']

const RADAR_DIMS = [
  ['attack', '进攻威胁'],
  ['finishing', '终结效率'],
  ['creativity', '组织创造'],
  ['defense', '防守贡献'],
  ['availability', '出勤稳定'],
  ['potential', '成长潜力'],
]

const STYLE_WEIGHTS = {
  possession: { attack: 0.20, finishing: 0.15, creativity: 0.25, defense: 0.10, availability: 0.15, potential: 0.15 },
  counter: { attack: 0.25, finishing: 0.25, creativity: 0.10, defense: 0.15, availability: 0.10, potential: 0.15 },
  pressing: { attack: 0.15, finishing: 0.10, creativity: 0.10, defense: 0.30, availability: 0.20, potential: 0.15 },
  balanced: { attack: 0.20, finishing: 0.15, creativity: 0.15, defense: 0.20, availability: 0.15, potential: 0.15 },
}

// ---------------------------------------------------------------------------
// preferences (localStorage replaces the in-memory backend profile)
// ---------------------------------------------------------------------------
function readPrefs() {
  try {
    const raw = localStorage.getItem(PREFS_KEY)
    if (raw) {
      const p = JSON.parse(raw)
      if (p && p.team && p.style) return { team: p.team, style: p.style }
    }
  } catch (e) { /* ignore */ }
  return { team: 'Arsenal', style: 'balanced' }
}

function writePrefs(p) {
  try { localStorage.setItem(PREFS_KEY, JSON.stringify(p)) } catch (e) { /* ignore */ }
  return p
}

// ---------------------------------------------------------------------------
// meta
// ---------------------------------------------------------------------------
async function meta() {
  const d = await loadData()
  return {
    season: d.meta.season,
    teams: d.meta.teams,
    formations: d.meta.formations,
    styles: d.meta.styles,
    positions: d.meta.positions,
    matches_played: d.meta.matches_played,
    max_matchweek: d.meta.max_matchweek,
    next_matchweek: d.meta.next_matchweek,
    last_match_date: d.meta.last_match_date,
    prefs: readPrefs(),
  }
}

async function prefs() { return readPrefs() }

async function savePrefs(p) {
  const d = await loadData()
  if (!STYLE_KEYS.includes(p.style)) throw new Error('未知的战术风格')
  if (!d.meta.teams.includes(p.team)) throw new Error('未知的球队')
  return writePrefs({ team: p.team, style: p.style })
}

// ---------------------------------------------------------------------------
// opponent scouting (mirrors services/opponent.py)
// ---------------------------------------------------------------------------
function teamGames(d, team) {
  const rows = []
  for (const r of d.matches) {
    if (r.home_team !== team && r.away_team !== team) continue
    const home = r.home_team === team
    const gf = home ? r.home_goals : r.away_goals
    const ga = home ? r.away_goals : r.home_goals
    rows.push({
      match_id: r.match_id,
      date: r.date,
      opponent: home ? r.away_team : r.home_team,
      home,
      gf, ga,
      result: gf > ga ? 'W' : (gf === ga ? 'D' : 'L'),
      points: gf > ga ? 3 : (gf === ga ? 1 : 0),
      xg_for: home ? r.home_xg : r.away_xg,
      xg_against: home ? r.away_xg : r.home_xg,
      shots: home ? r.home_shots : r.away_shots,
      shots_against: home ? r.away_shots : r.home_shots,
      sot: home ? r.home_shots_on_target : r.away_shots_on_target,
      sot_against: home ? r.away_shots_on_target : r.home_shots_on_target,
      corners: home ? r.home_corners : r.away_corners,
      corners_against: home ? r.away_corners : r.home_corners,
      matchweek: r.matchweek,
    })
  }
  rows.sort((a, b) => (a.date < b.date ? -1 : a.date > b.date ? 1 : 0))
  return rows
}

function last5Summary(games) {
  const last = games.slice(-5)
  return {
    matches: last,
    wins: last.filter((m) => m.result === 'W').length,
    draws: last.filter((m) => m.result === 'D').length,
    losses: last.filter((m) => m.result === 'L').length,
    points: sum(last, (m) => m.points),
    gf: sum(last, (m) => m.gf),
    ga: sum(last, (m) => m.ga),
    xg_for: round(sum(last, (m) => m.xg_for), 2),
    xg_against: round(sum(last, (m) => m.xg_against), 2),
    form_string: last.map((m) => m.result).join(''),
  }
}

function styleProfile(d, team) {
  const row = d.team_style.find((r) => r.team === team)
  if (!row) return {}
  return {
    goals_for_pg: round(row.goals_for_pg, 2),
    goals_against_pg: round(row.goals_against_pg, 2),
    shots_pg: round(row.shots_pg, 2),
    shots_against_pg: round(row.shots_against_pg, 2),
    sot_pg: round(row.sot_pg, 2),
    sot_against_pg: round(row.sot_against_pg, 2),
    corners_pg: round(row.corners_pg, 2),
    corners_against_pg: round(row.corners_against_pg, 2),
    possession_proxy: round(row.possession_proxy, 3),
    conversion: round(row.conversion, 3),
  }
}

function leagueAvg(d) {
  const cols = ['goals_for_pg', 'goals_against_pg', 'shots_pg', 'shots_against_pg', 'sot_pg',
    'sot_against_pg', 'corners_pg', 'corners_against_pg', 'conversion', 'possession_proxy']
  const out = {}
  for (const c of cols) out[c] = mean(d.team_style.map((r) => r[c]))
  return out
}

function weaknesses(d, style) {
  const avg = leagueAvg(d)
  const flags = []
  const add = (metric, label, value, league, advice, severity) => {
    flags.push({
      metric, label, value: round(value, 2), league_avg: round(league, 2),
      severity: round(severity, 2), advice,
    })
  }
  if (style.shots_against_pg > avg.shots_against_pg * 1.08) {
    const sev = style.shots_against_pg / avg.shots_against_pg - 1
    add('shots_against_pg', '被射门偏多', style.shots_against_pg, avg.shots_against_pg,
      '对手每场被射门高于联赛均值，可增加禁区外远射和边路传中频率，压迫其防线出球。', sev)
  }
  if (style.sot_against_pg > avg.sot_against_pg * 1.08) {
    const sev = style.sot_against_pg / avg.sot_against_pg - 1
    add('sot_against_pg', '被射正偏多', style.sot_against_pg, avg.sot_against_pg,
      '被射正次数偏高说明禁区保护不足，建议安排一名后腰保护弧顶，减少对手在点球点附近的起脚。', sev)
  }
  if (style.goals_against_pg > avg.goals_against_pg * 1.1) {
    const sev = style.goals_against_pg / avg.goals_against_pg - 1
    add('goals_against_pg', '失球偏多', style.goals_against_pg, avg.goals_against_pg,
      '防线失球明显高于联赛平均，可针对性打其防线身后，利用速度型前锋冲击。', sev)
  }
  if (style.corners_against_pg > avg.corners_against_pg * 1.1) {
    const sev = style.corners_against_pg / avg.corners_against_pg - 1
    add('corners_against_pg', '被角球偏多', style.corners_against_pg, avg.corners_against_pg,
      '被角球偏多，可加强边路一对一突破制造定位球，并安排高中卫前插争顶。', sev)
  }
  if (style.possession_proxy > avg.possession_proxy * 1.06) {
    const sev = style.possession_proxy / avg.possession_proxy - 1
    add('possession_proxy', '控球倾向明显', style.possession_proxy, avg.possession_proxy,
      '对手喜欢控球推进，可主动让出球权、收缩中场，用快速反击打其压上后的空当。', sev)
  }
  if (style.conversion < avg.conversion * 0.9) {
    const sev = 1 - style.conversion / Math.max(avg.conversion, 1e-6)
    add('conversion', '进攻转化率偏低', style.conversion, avg.conversion,
      '对手把握机会能力偏弱，可适当提高防线站位，减少无谓犯规，避免送点。', sev)
  }
  flags.sort((a, b) => b.severity - a.severity)
  return flags.slice(0, 4)
}

async function scout(team) {
  const d = await loadData()
  const games = teamGames(d, team)
  if (!games.length) throw new Error(`球队不存在: ${team}`)
  const style = styleProfile(d, team)
  const last5 = last5Summary(games)
  const weak = weaknesses(d, style)
  const notes = []
  if ((style.possession_proxy ?? 0.5) > 0.52) notes.push('控球占优，习惯通过中场组织推进')
  else if ((style.possession_proxy ?? 0.5) < 0.46) notes.push('控球率偏低，更依赖转换进攻与定位球')
  if ((style.shots_pg ?? 0) > 14) notes.push('进攻端射门产量高，需要限制其禁区前沿的起脚')
  if ((style.sot_against_pg ?? 0) > 4.5) notes.push('防守端被射正较多，肋部与禁区保护存在漏洞')
  if (last5.xg_against > last5.xg_for) notes.push('近 5 场 xG 处于劣势，场面控制力下降')
  else notes.push('近 5 场 xG 占优，创造机会能力较强')
  const avg = leagueAvg(d)
  const league = {}
  for (const k of Object.keys(avg)) league[k] = round(avg[k], 2)
  return {
    team, found: true, season: d.meta.season, played: games.length,
    style, league_avg: league, last5, weaknesses: weak, notes,
    overall: {
      points: sum(games, (g) => g.points),
      gf: sum(games, (g) => g.gf),
      ga: sum(games, (g) => g.ga),
      xg_for: round(sum(games, (g) => g.xg_for), 1),
      xg_against: round(sum(games, (g) => g.xg_against), 1),
    },
    all_matches: games.map((g) => ({
      date: g.date, opponent: g.opponent, home: g.home,
      gf: g.gf, ga: g.ga, result: g.result, matchweek: g.matchweek,
    })),
  }
}

// ---------------------------------------------------------------------------
// dashboard (mirrors main.py /api/dashboard)
// ---------------------------------------------------------------------------
async function dashboard(team) {
  const d = await loadData()
  const teams = d.meta.teams
  if (!teams.includes(team)) throw new Error(`球队不存在: ${team}`)
  const cur = d.matches
  const rows = teams.map((t) => {
    const home = cur.filter((m) => m.home_team === t)
    const away = cur.filter((m) => m.away_team === t)
    const gf = sum(home, (m) => m.home_goals) + sum(away, (m) => m.away_goals)
    const ga = sum(home, (m) => m.away_goals) + sum(away, (m) => m.home_goals)
    const w = home.filter((m) => m.home_goals > m.away_goals).length + away.filter((m) => m.away_goals > m.home_goals).length
    const dr = home.filter((m) => m.home_goals === m.away_goals).length + away.filter((m) => m.away_goals === m.home_goals).length
    const l = home.length + away.length - w - dr
    return { team: t, played: home.length + away.length, w, d: dr, l, gf, ga, gd: gf - ga, pts: w * 3 + dr }
  })
  rows.sort((a, b) => (b.pts - a.pts) || (b.gd - a.gd) || (b.gf - a.gf))
  rows.forEach((r, i) => { r.rank = i + 1 })
  const my = rows.find((r) => r.team === team)
  const games = teamGames(d, team)
  const last5 = last5Summary(games)
  const heatmap = games.map((g) => ({
    matchweek: g.matchweek, opponent: g.opponent, home: g.home, result: g.result,
    gf: g.gf, ga: g.ga, xg_for: round(g.xg_for, 2), xg_against: round(g.xg_against, 2),
  }))
  const own = d.players.filter((p) => p.team === team)
  const top = [...own].sort((a, b) => b.potential_score - a.potential_score).slice(0, 5)
  const scorers = [...d.players].sort((a, b) => (b.goals - a.goals) || (b.assists - a.assists)).slice(0, 8)
  return {
    team, season: d.meta.season, table: rows, my_team: my,
    next_matchweek: d.meta.next_matchweek,
    fixtures: d.meta.upcoming_fixtures,
    last5, heatmap,
    squad: {
      size: own.length,
      avg_age: round(mean(own.map((p) => p.age)), 1),
      top_players: top.map((p) => ({
        player_id: p.player_id, web_name: p.web_name, position: p.position,
        position_label: posLabel(p.position), potential_score: p.potential_score, now_cost: p.now_cost,
      })),
    },
    league_top_scorers: scorers.map((p) => ({ web_name: p.web_name, team: p.team, goals: p.goals, assists: p.assists })),
  }
}

// ---------------------------------------------------------------------------
// players / potential / recruitment (mirrors services/players.py)
// ---------------------------------------------------------------------------
const SORT_COL = {
  potential: 'potential_score', points: 'total_points', goals: 'goals',
  assists: 'assists', price: 'now_cost', age: 'age',
}

function playerRecord(p) {
  return {
    player_id: p.player_id, name: p.name, web_name: p.web_name, team: p.team, team_short: p.team_short,
    position: p.position, position_label: posLabel(p.position), age: p.age, now_cost: p.now_cost,
    total_points: p.total_points, minutes: p.minutes, starts: p.starts, goals: p.goals, assists: p.assists,
    xg: round(p.xg, 2), xa: round(p.xa, 2), xgi: round(p.xgi, 2),
    predicted_points: p.predicted_points, potential_score: p.potential_score,
    status: p.status, chance_of_playing: null, news: p.news,
  }
}

async function players(params = {}) {
  const d = await loadData()
  const { team, position, min_minutes = 0, sort = 'potential', limit = 50 } = params
  let list = d.players.slice()
  if (team) list = list.filter((p) => p.team === team)
  if (position) list = list.filter((p) => p.position === position)
  if (min_minutes) list = list.filter((p) => p.minutes >= Number(min_minutes))
  const col = SORT_COL[sort] || 'potential_score'
  const asc = sort === 'age'
  list.sort((a, b) => (asc ? a[col] - b[col] : b[col] - a[col]))
  list = list.slice(0, Number(limit))
  return {
    total: list.length,
    players: list.map((p) => {
      const r = playerRecord(p)
      return {
        player_id: r.player_id, name: r.name, web_name: r.web_name, team: r.team, team_short: r.team_short,
        position: r.position, position_label: r.position_label, age: r.age, now_cost: r.now_cost,
        total_points: r.total_points, minutes: r.minutes, goals: r.goals, assists: r.assists,
        xg: r.xg, xa: r.xa, predicted_points: r.predicted_points,
        potential_score: r.potential_score, status: r.status,
      }
    }),
  }
}

function radarOf(p) {
  const out = {}
  for (const [key, label] of RADAR_DIMS) out[label] = round(p[key], 1)
  return out
}

async function player(id) {
  const d = await loadData()
  const p = d.players.find((x) => x.player_id === Number(id))
  if (!p) throw new Error('球员不存在')
  return {
    ...playerRecord(p),
    radar: radarOf(p),
    season_history: d.player_seasons[String(p.player_id)] || [],
    recent_matches: d.player_recent[String(p.player_id)] || [],
  }
}

async function potential(params = {}) {
  const d = await loadData()
  const { position, team, min_minutes = 180, limit = 30 } = params
  let list = d.players.filter((p) => p.minutes >= Number(min_minutes))
  if (position) list = list.filter((p) => p.position === position)
  if (team) list = list.filter((p) => p.team === team)
  list.sort((a, b) => b.potential_score - a.potential_score)
  list = list.slice(0, Number(limit))
  return {
    total: list.length,
    players: list.map((p) => ({
      player_id: p.player_id, web_name: p.web_name, team: p.team, position: p.position,
      position_label: posLabel(p.position), age: p.age, now_cost: p.now_cost,
      predicted_points: p.predicted_points, potential_score: p.potential_score,
      total_points: p.total_points, status: p.status,
    })),
  }
}

function styleFit(p, style) {
  const w = STYLE_WEIGHTS[style] || STYLE_WEIGHTS.balanced
  let s = 0
  for (const k of Object.keys(w)) s += p[k] * w[k]
  return s
}

function playerFit(p, style) {
  const base = styleFit(p, style)
  const penalty = { a: 0, d: 8, i: 18, s: 25, u: 25 }[p.status] ?? 10
  return {
    fit_score: round(Math.max(0, Math.min(100, base - penalty)), 1),
    style_fit: round(base, 1),
    status_penalty: penalty,
    radar: radarOf(p),
  }
}

async function recruit(params = {}) {
  const d = await loadData()
  const { team = 'Arsenal', style = 'balanced', position, budget, max_age, limit = 20 } = params
  if (!d.meta.teams.includes(team)) throw new Error(`球队不存在: ${team}`)
  let list = d.players.filter((p) => p.minutes >= 180 && p.team !== team)
  if (position && position !== 'ALL') list = list.filter((p) => p.position === position)
  if (budget !== undefined && budget !== null && budget !== '') list = list.filter((p) => p.now_cost <= Number(budget))
  if (max_age !== undefined && max_age !== null && max_age !== '') list = list.filter((p) => p.age <= Number(max_age))
  const rows = list.map((p) => {
    const fit = playerFit(p, style)
    const rec = playerRecord(p)
    return {
      ...rec,
      fit_score: fit.fit_score, style_fit: fit.style_fit,
      status_penalty: fit.status_penalty,
      radar: fit.radar,
      value_score: round(p.predicted_points / Math.max(p.now_cost, 0.5), 1),
    }
  })
  rows.sort((a, b) => (b.fit_score * 0.7 + b.potential_score * 0.3) - (a.fit_score * 0.7 + a.potential_score * 0.3))
  return {
    team, style, needs: teamNeeds(d, team),
    candidates: rows.slice(0, Number(limit)),
  }
}

function teamNeeds(d, team) {
  const own = d.players.filter((p) => p.team === team && p.minutes >= 180)
  const target = { GKP: 2, DEF: 7, MID: 7, FWD: 5 }
  return ['GKP', 'DEF', 'MID', 'FWD'].map((pos) => {
    const have = own.filter((p) => p.position === pos).length
    const need = Math.max(0, target[pos] - have)
    return {
      position: pos, label: POSITION_LABELS[pos], have, target: target[pos], need,
      need_label: need === 0 ? '充足' : (need <= 1 ? '需要补强' : '急需补强'),
    }
  })
}

// ---------------------------------------------------------------------------
// lineup (mirrors services/lineup.py)
// ---------------------------------------------------------------------------
const FORMATIONS = {
  '4-3-3': [
    { role: 'GK', pos: 'GKP', x: 6, y: 50, label: '门将' },
    { role: 'LB', pos: 'DEF', x: 24, y: 14, label: '左后卫' },
    { role: 'CB', pos: 'DEF', x: 18, y: 38, label: '中卫' },
    { role: 'CB', pos: 'DEF', x: 18, y: 62, label: '中卫' },
    { role: 'RB', pos: 'DEF', x: 24, y: 86, label: '右后卫' },
    { role: 'DM', pos: 'MID', x: 42, y: 50, label: '后腰' },
    { role: 'CM', pos: 'MID', x: 55, y: 30, label: '中场' },
    { role: 'CM', pos: 'MID', x: 55, y: 70, label: '中场' },
    { role: 'LW', pos: 'FWD', x: 80, y: 16, label: '左边锋' },
    { role: 'ST', pos: 'FWD', x: 90, y: 50, label: '中锋' },
    { role: 'RW', pos: 'FWD', x: 80, y: 84, label: '右边锋' },
  ],
  '4-4-2': [
    { role: 'GK', pos: 'GKP', x: 6, y: 50, label: '门将' },
    { role: 'LB', pos: 'DEF', x: 24, y: 14, label: '左后卫' },
    { role: 'CB', pos: 'DEF', x: 18, y: 38, label: '中卫' },
    { role: 'CB', pos: 'DEF', x: 18, y: 62, label: '中卫' },
    { role: 'RB', pos: 'DEF', x: 24, y: 86, label: '右后卫' },
    { role: 'LM', pos: 'MID', x: 52, y: 12, label: '左前卫' },
    { role: 'CM', pos: 'MID', x: 48, y: 38, label: '中场' },
    { role: 'CM', pos: 'MID', x: 48, y: 62, label: '中场' },
    { role: 'RM', pos: 'MID', x: 52, y: 88, label: '右前卫' },
    { role: 'ST', pos: 'FWD', x: 86, y: 38, label: '前锋' },
    { role: 'ST', pos: 'FWD', x: 86, y: 62, label: '前锋' },
  ],
  '4-2-3-1': [
    { role: 'GK', pos: 'GKP', x: 6, y: 50, label: '门将' },
    { role: 'LB', pos: 'DEF', x: 24, y: 14, label: '左后卫' },
    { role: 'CB', pos: 'DEF', x: 18, y: 38, label: '中卫' },
    { role: 'CB', pos: 'DEF', x: 18, y: 62, label: '中卫' },
    { role: 'RB', pos: 'DEF', x: 24, y: 86, label: '右后卫' },
    { role: 'DM', pos: 'MID', x: 40, y: 34, label: '后腰' },
    { role: 'DM', pos: 'MID', x: 40, y: 66, label: '后腰' },
    { role: 'LW', pos: 'MID', x: 68, y: 14, label: '左边锋' },
    { role: 'AM', pos: 'MID', x: 68, y: 50, label: '前腰' },
    { role: 'RW', pos: 'MID', x: 68, y: 86, label: '右边锋' },
    { role: 'ST', pos: 'FWD', x: 90, y: 50, label: '中锋' },
  ],
  '3-5-2': [
    { role: 'GK', pos: 'GKP', x: 6, y: 50, label: '门将' },
    { role: 'CB', pos: 'DEF', x: 18, y: 26, label: '中卫' },
    { role: 'CB', pos: 'DEF', x: 16, y: 50, label: '中卫' },
    { role: 'CB', pos: 'DEF', x: 18, y: 74, label: '中卫' },
    { role: 'LWB', pos: 'MID', x: 50, y: 10, label: '左翼卫' },
    { role: 'CM', pos: 'MID', x: 46, y: 34, label: '中场' },
    { role: 'DM', pos: 'MID', x: 38, y: 50, label: '后腰' },
    { role: 'CM', pos: 'MID', x: 46, y: 66, label: '中场' },
    { role: 'RWB', pos: 'MID', x: 50, y: 90, label: '右翼卫' },
    { role: 'ST', pos: 'FWD', x: 86, y: 38, label: '前锋' },
    { role: 'ST', pos: 'FWD', x: 86, y: 62, label: '前锋' },
  ],
  '3-4-3': [
    { role: 'GK', pos: 'GKP', x: 6, y: 50, label: '门将' },
    { role: 'CB', pos: 'DEF', x: 18, y: 26, label: '中卫' },
    { role: 'CB', pos: 'DEF', x: 16, y: 50, label: '中卫' },
    { role: 'CB', pos: 'DEF', x: 18, y: 74, label: '中卫' },
    { role: 'LM', pos: 'MID', x: 52, y: 12, label: '左前卫' },
    { role: 'CM', pos: 'MID', x: 46, y: 38, label: '中场' },
    { role: 'CM', pos: 'MID', x: 46, y: 62, label: '中场' },
    { role: 'RM', pos: 'MID', x: 52, y: 88, label: '右前卫' },
    { role: 'LW', pos: 'FWD', x: 80, y: 20, label: '左边锋' },
    { role: 'ST', pos: 'FWD', x: 90, y: 50, label: '中锋' },
    { role: 'RW', pos: 'FWD', x: 80, y: 80, label: '右边锋' },
  ],
  '5-3-2': [
    { role: 'GK', pos: 'GKP', x: 6, y: 50, label: '门将' },
    { role: 'LWB', pos: 'DEF', x: 28, y: 10, label: '左翼卫' },
    { role: 'CB', pos: 'DEF', x: 16, y: 30, label: '中卫' },
    { role: 'CB', pos: 'DEF', x: 14, y: 50, label: '中卫' },
    { role: 'CB', pos: 'DEF', x: 16, y: 70, label: '中卫' },
    { role: 'RWB', pos: 'DEF', x: 28, y: 90, label: '右翼卫' },
    { role: 'CM', pos: 'MID', x: 48, y: 30, label: '中场' },
    { role: 'DM', pos: 'MID', x: 42, y: 50, label: '后腰' },
    { role: 'CM', pos: 'MID', x: 48, y: 70, label: '中场' },
    { role: 'ST', pos: 'FWD', x: 86, y: 38, label: '前锋' },
    { role: 'ST', pos: 'FWD', x: 86, y: 62, label: '前锋' },
  ],
}

const ROLE_WEIGHTS = {
  GK: { defense: 0.6, availability: 0.25, potential: 0.15 },
  CB: { defense: 0.55, availability: 0.2, potential: 0.15, attack: 0.1 },
  LB: { defense: 0.4, attack: 0.25, creativity: 0.15, availability: 0.1, potential: 0.1 },
  RB: { defense: 0.4, attack: 0.25, creativity: 0.15, availability: 0.1, potential: 0.1 },
  LWB: { defense: 0.35, attack: 0.3, creativity: 0.15, availability: 0.1, potential: 0.1 },
  RWB: { defense: 0.35, attack: 0.3, creativity: 0.15, availability: 0.1, potential: 0.1 },
  DM: { defense: 0.45, creativity: 0.2, availability: 0.2, potential: 0.15 },
  CM: { creativity: 0.3, attack: 0.2, defense: 0.2, availability: 0.15, potential: 0.15 },
  AM: { creativity: 0.4, attack: 0.3, finishing: 0.15, availability: 0.1, potential: 0.05 },
  LM: { creativity: 0.3, attack: 0.3, defense: 0.15, availability: 0.15, potential: 0.1 },
  RM: { creativity: 0.3, attack: 0.3, defense: 0.15, availability: 0.15, potential: 0.1 },
  LW: { attack: 0.4, finishing: 0.25, creativity: 0.2, availability: 0.1, potential: 0.05 },
  RW: { attack: 0.4, finishing: 0.25, creativity: 0.2, availability: 0.1, potential: 0.05 },
  ST: { attack: 0.4, finishing: 0.35, availability: 0.15, potential: 0.1 },
}

const SLOT_POSITION_PENALTY = {
  GKP: { GKP: 0.0 },
  DEF: { DEF: 0.0, MID: 12.0 },
  MID: { MID: 0.0, FWD: 12.0, DEF: 20.0 },
  FWD: { FWD: 0.0, MID: 8.0 },
}

function slotScore(p, slot, style) {
  const penalty = (SLOT_POSITION_PENALTY[slot.pos] || {})[p.position]
  if (penalty === undefined) return -1e9
  const w = ROLE_WEIGHTS[slot.role] || ROLE_WEIGHTS.CM
  let score = 0
  for (const k of Object.keys(w)) score += p[k] * w[k]
  const fit = playerFit(p, style)
  score += fit.style_fit * 0.15
  if (p.status !== 'a') score -= { d: 10, i: 25, s: 35, u: 35 }[p.status] ?? 15
  if (p.minutes < 90) score -= 10
  return score - penalty
}

function autoPick(d, team, formation, style) {
  const slots = FORMATIONS[formation]
  if (!slots) throw new Error(`未知阵型: ${formation}`)
  const pool = d.players.filter((p) => p.team === team)
  const used = new Set()
  const result = new Array(slots.length).fill(null)
  const order = slots.map((_, i) => i).sort((i, j) => {
    const si = slots[i], sj = slots[j]
    const a = (si.pos !== 'GKP') - (sj.pos !== 'GKP')
    if (a) return a
    const b = (si.pos !== 'FWD') - (sj.pos !== 'FWD')
    if (b) return b
    const c = (si.pos !== 'DEF') - (sj.pos !== 'DEF')
    if (c) return c
    return i - j
  })
  for (const pass of [1, 2]) {
    for (const i of order) {
      if (result[i] !== null) continue
      const slot = slots[i]
      let bestId = null
      let bestScore = -1e9
      for (const p of pool) {
        if (used.has(p.player_id)) continue
        if (pass === 1 && p.position !== slot.pos) continue
        const s = slotScore(p, slot, style)
        if (s > bestScore) { bestId = p.player_id; bestScore = s }
      }
      if (bestId === null || bestScore <= -1e8) continue
      used.add(bestId)
      result[i] = { slot: i, player_id: bestId, score: round(bestScore, 1) }
    }
  }
  for (let i = 0; i < result.length; i++) {
    if (result[i] === null) result[i] = { slot: i, player_id: null, score: 0 }
  }
  return result
}

function evaluateLineup(d, team, formation, playerIds, style) {
  const slots = FORMATIONS[formation]
  if (!slots) throw new Error(`未知阵型: ${formation}`)
  const byId = new Map(d.players.map((p) => [p.player_id, p]))
  const playersOut = []
  const used = new Set()
  const warnings = []
  const dims = {}
  for (const [k] of RADAR_DIMS) dims[k] = []
  const fits = []
  let validPositions = 0
  for (let i = 0; i < slots.length; i++) {
    const slot = slots[i]
    const pid = playerIds && i < playerIds.length ? playerIds[i] : null
    const entry = {
      slot: i, role: slot.role, pos: slot.pos, label: slot.label, x: slot.x, y: slot.y, player: null,
    }
    if (pid !== null && pid !== undefined && byId.has(pid) && !used.has(pid)) {
      const p = byId.get(pid)
      used.add(pid)
      const fit = playerFit(p, style)
      entry.player = {
        player_id: p.player_id, web_name: p.web_name, name: p.name, team: p.team,
        position: p.position, position_label: posLabel(p.position),
        now_cost: p.now_cost, total_points: p.total_points, potential_score: p.potential_score,
        fit_score: fit.fit_score, status: p.status, radar: fit.radar,
      }
      if (p.position !== slot.pos) {
        if ((SLOT_POSITION_PENALTY[slot.pos] || {})[p.position] !== undefined) {
          warnings.push(`${p.web_name} 客串 ${slot.label}（${posLabel(p.position)}本位）`)
        } else {
          warnings.push(`${p.web_name} 被放在 ${slot.label}（位置不匹配）`)
        }
      } else {
        validPositions += 1
      }
      for (const [k] of RADAR_DIMS) dims[k].push(p[k])
      fits.push(fit.style_fit)
      if (p.status !== 'a') warnings.push(`${p.web_name} 状态为 ${p.status}，可能无法出场`)
    }
    playersOut.push(entry)
  }
  const filled = playersOut.filter((e) => e.player).length
  if (filled < slots.length) warnings.push(`阵容未填满（${filled}/${slots.length}）`)
  if (playersOut.some((e) => e.pos === 'GKP' && !e.player)) warnings.push('缺少门将')
  const ts = d.team_style.find((r) => r.team === team)
  const styleSync = ts ? ts.possession_proxy : 0.5
  const avg = (vals) => (vals.length ? round(sum(vals) / vals.length, 1) : 0.0)
  const evaluation = {
    attack: avg(dims.attack), finishing: avg(dims.finishing), defense: avg(dims.defense),
    creativity: avg(dims.creativity), availability: avg(dims.availability), potential: avg(dims.potential),
    style_alignment: avg(fits), valid_positions: validPositions, filled, total: slots.length,
    team_possession_proxy: round(styleSync, 3),
  }
  return { team, formation, style, players: playersOut, evaluation, warnings }
}

function benchAndAlternatives(d, team, formation, playerIds, style) {
  const used = new Set(playerIds.filter((p) => p !== null && p !== undefined))
  const pool = d.players.filter((p) => p.team === team && !used.has(p.player_id))
    .map((p) => ({ p, fit: playerFit(p, style).fit_score }))
  pool.sort((a, b) => b.fit - a.fit)
  return {
    bench: pool.slice(0, 7).map(({ p, fit }) => ({
      player_id: p.player_id, web_name: p.web_name, position: p.position,
      position_label: posLabel(p.position), fit_score: round(fit, 1),
      total_points: p.total_points, now_cost: p.now_cost, status: p.status,
    })),
  }
}

async function lineupAuto(body) {
  const d = await loadData()
  const { team, formation = '4-3-3', style = 'balanced' } = body
  if (!d.meta.teams.includes(team)) throw new Error(`球队不存在: ${team}`)
  if (!FORMATIONS[formation]) throw new Error(`未知阵型: ${formation}`)
  const picked = autoPick(d, team, formation, style)
  const ids = picked.map((p) => p.player_id)
  const res = evaluateLineup(d, team, formation, ids, style)
  res.bench = benchAndAlternatives(d, team, formation, ids, style).bench
  return res
}

async function lineupEval(body) {
  const d = await loadData()
  const { team, formation = '4-3-3', style = 'balanced', player_ids } = body
  if (!FORMATIONS[formation]) throw new Error(`未知阵型: ${formation}`)
  const ids = player_ids || new Array(FORMATIONS[formation].length).fill(null)
  const res = evaluateLineup(d, team, formation, ids, style)
  res.bench = benchAndAlternatives(d, team, formation, ids, style).bench
  return res
}

// ---------------------------------------------------------------------------
// match simulation (mirrors services/simulation.py)
// ---------------------------------------------------------------------------
function poissonPmf(lam, k) {
  let f = 1
  for (let i = 2; i <= k; i++) f *= i
  return Math.exp(-lam) * (lam ** k) / f
}

function scoreMatrix(lamH, lamA, maxGoals = 8, rho = -0.08) {
  const n = maxGoals + 1
  const m = new Array(n)
  for (let i = 0; i < n; i++) {
    m[i] = new Array(n)
    const ph = poissonPmf(lamH, i)
    for (let j = 0; j < n; j++) m[i][j] = ph * poissonPmf(lamA, j)
  }
  m[0][0] *= 1 - lamH * lamA * rho
  m[0][1] *= 1 + lamH * rho
  m[1][0] *= 1 + lamA * rho
  m[1][1] *= 1 - rho
  let total = 0
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) total += m[i][j]
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) m[i][j] /= total
  return m
}

function simulateMatch(d, home, away, opts = {}) {
  const nSims = opts.n_sims ?? 20000
  const seed = opts.seed ?? 42
  const pair = d.pair_model[`${home}|${away}`]
  if (!pair) throw new Error(`球队不存在: ${home} / ${away}`)
  const adj = opts.adjustments || {}
  let lamH = pair.xg_home * (adj.home_boost ?? 1.0)
  let lamA = pair.xg_away * (adj.away_boost ?? 1.0)
  const rho = adj.draw_rho ?? -0.08
  const mat = scoreMatrix(lamH, lamA, 8, rho)
  const n = mat.length
  const cdf = new Array(n * n)
  let acc = 0
  for (let i = 0; i < n; i++) for (let j = 0; j < n; j++) { acc += mat[i][j]; cdf[i * n + j] = acc }
  const rng = mulberry32(seed)
  let homeWin = 0, draw = 0, awayWin = 0, over25 = 0, btts = 0
  for (let s = 0; s < nSims; s++) {
    const u = rng()
    let lo = 0, hi = n * n - 1
    while (lo < hi) { const mid = (lo + hi) >> 1; if (cdf[mid] < u) lo = mid + 1; else hi = mid }
    const hg = Math.floor(lo / n), ag = lo % n
    if (hg > ag) homeWin++; else if (hg === ag) draw++; else awayWin++
    if (hg + ag > 2.5) over25++
    if (hg > 0 && ag > 0) btts++
  }
  const scores = []
  for (let i = 0; i < 5; i++) for (let j = 0; j < 5; j++) {
    scores.push({ home: i, away: j, prob: round(mat[i][j], 4) })
  }
  scores.sort((a, b) => b.prob - a.prob)
  const pHome = homeWin / nSims, pDraw = draw / nSims, pAway = awayWin / nSims
  const features = {}
  for (const k of Object.keys(pair.features)) features[k] = round(pair.features[k], 3)
  return {
    home, away,
    expected_goals: { home: round(lamH, 2), away: round(lamA, 2) },
    probabilities: { home_win: round(pHome, 4), draw: round(pDraw, 4), away_win: round(pAway, 4) },
    xgboost_probabilities: {
      home_win: round(pair.xgb[0], 4), draw: round(pair.xgb[1], 4), away_win: round(pair.xgb[2], 4),
    },
    over_2_5: round(over25 / nSims, 4),
    btts: round(btts / nSims, 4),
    expected_points: { home: round(pHome * 3 + pDraw, 2), away: round(pAway * 3 + pDraw, 2) },
    top_scores: scores.slice(0, 8),
    n_sims: nSims,
    features,
  }
}

async function simulate(body) {
  const d = await loadData()
  const { home, away, n_sims = 10000, home_boost = 1.0, away_boost = 1.0 } = body
  for (const t of [home, away]) {
    if (!d.meta.teams.includes(t)) throw new Error(`球队不存在: ${t}`)
  }
  if (home === away) throw new Error('主队与客队不能相同')
  return simulateMatch(d, home, away, {
    n_sims, adjustments: { home_boost, away_boost, draw_rho: -0.08 },
  })
}

async function fixturePredictions() {
  const d = await loadData()
  return d.fixture_predictions
}

// ---------------------------------------------------------------------------
// in-game MCTS (mirrors simulation.py MCTS)
// ---------------------------------------------------------------------------
const ACTIONS = {
  hold: { label: '保持阵型', att_boost: 0.0, def_boost: 0.0 },
  press: { label: '高位逼抢', att_boost: 0.18, def_boost: -0.12 },
  block: { label: '低位防守', att_boost: -0.15, def_boost: 0.22 },
  tempo_up: { label: '加快节奏', att_boost: 0.12, def_boost: -0.06 },
  sub_off: { label: '换上防守球员', att_boost: -0.08, def_boost: 0.15 },
  all_out: { label: '全线压上', att_boost: 0.30, def_boost: -0.28 },
}
const ACTION_KEYS = Object.keys(ACTIONS)
const NODE_MINUTES = [15, 30, 45, 60, 70, 80, 85, 90]

class MctsNode {
  constructor(minuteIdx, scoreDiff, parent = null) {
    this.minuteIdx = minuteIdx
    this.scoreDiff = scoreDiff
    this.visits = 0
    this.value = 0
    this.children = new Map()
    this.untried = ACTION_KEYS.slice()
    this.parent = parent
  }
}

function segmentGoalProbs(homeXg, awayXg, seg, act) {
  const ph = 1 - Math.exp(-homeXg * (seg / 90) * (1 + act.att_boost))
  const pa = 1 - Math.exp(-awayXg * (seg / 90) * (1 + act.def_boost))
  return [Math.min(Math.max(ph, 0), 0.95), Math.min(Math.max(pa, 0), 0.95)]
}

function rollout(homeXg, awayXg, minuteIdx, scoreDiff, rng) {
  let diff = scoreDiff
  for (let k = minuteIdx + 1; k < NODE_MINUTES.length; k++) {
    const seg = NODE_MINUTES[k] - NODE_MINUTES[k - 1]
    const act = ACTIONS[ACTION_KEYS[Math.floor(rng() * ACTION_KEYS.length)]]
    const [ph, pa] = segmentGoalProbs(homeXg, awayXg, seg, act)
    diff += (rng() < ph ? 1 : 0) - (rng() < pa ? 1 : 0)
  }
  return diff > 0 ? 3.0 : (diff === 0 ? 1.0 : 0.0)
}

class MCTS {
  constructor(homeXg, awayXg, simulations = 3000, seed = 7) {
    this.homeXg = homeXg
    this.awayXg = awayXg
    this.simulations = simulations
    this.rng = mulberry32(seed)
  }

  ucb(node, child, c = 1.4) {
    return child.value / child.visits + c * Math.sqrt(Math.log(node.visits) / child.visits)
  }

  expand(node) {
    const idx = Math.floor(this.rng() * node.untried.length)
    const action = node.untried.splice(idx, 1)[0]
    const act = ACTIONS[action]
    const nextIdx = Math.min(node.minuteIdx + 1, NODE_MINUTES.length - 1)
    const seg = NODE_MINUTES[nextIdx] - NODE_MINUTES[node.minuteIdx]
    const [ph, pa] = segmentGoalProbs(this.homeXg, this.awayXg, seg, act)
    let newDiff = node.scoreDiff
    if (this.rng() < ph) newDiff += 1
    if (this.rng() < pa) newDiff -= 1
    const key = `${action}|${newDiff}`
    let child = node.children.get(key)
    if (!child) {
      child = new MctsNode(nextIdx, newDiff, node)
      node.children.set(key, child)
    }
    return [child, action]
  }

  search(minuteIdx, scoreDiff) {
    const root = new MctsNode(minuteIdx, scoreDiff)
    for (let s = 0; s < this.simulations; s++) {
      let node = root
      while (!node.untried.length && node.children.size && node.minuteIdx < NODE_MINUTES.length - 1) {
        let best = null
        for (const ch of node.children.values()) {
          if (!best || this.ucb(node, ch) > this.ucb(node, best)) best = ch
        }
        node = best
      }
      if (node.untried.length && node.minuteIdx < NODE_MINUTES.length - 1) {
        const [child] = this.expand(node)
        node = child
      }
      const reward = rollout(this.homeXg, this.awayXg, node.minuteIdx, node.scoreDiff, this.rng)
      let cur = node
      while (cur) {
        cur.visits += 1
        cur.value += reward
        cur = cur.parent
      }
    }
    const agg = new Map()
    for (const [key, child] of root.children) {
      const action = key.split('|')[0]
      if (!agg.has(action)) agg.set(action, [])
      agg.get(action).push(child)
    }
    const ranked = [...agg.entries()].sort((a, b) =>
      sum(b[1], (c) => c.visits) - sum(a[1], (c) => c.visits))
    if (!ranked.length) {
      return {
        minute: NODE_MINUTES[minuteIdx], score_diff: scoreDiff,
        best_action: '保持阵型', best_action_key: 'hold', action_values: {}, visits: {},
      }
    }
    const bestKey = ranked[0][0]
    const actionValues = {}
    const visits = {}
    for (const [k, cs] of ranked) {
      actionValues[ACTIONS[k].label] = round(sum(cs, (c) => c.value) / Math.max(sum(cs, (c) => c.visits), 1), 3)
      visits[ACTIONS[k].label] = sum(cs, (c) => c.visits)
    }
    return {
      minute: NODE_MINUTES[minuteIdx], score_diff: scoreDiff,
      best_action: ACTIONS[bestKey].label, best_action_key: bestKey,
      action_values: actionValues, visits,
    }
  }
}

async function tactical(body) {
  const d = await loadData()
  const { home, away, minute = 60, score_diff = 0 } = body
  for (const t of [home, away]) {
    if (!d.meta.teams.includes(t)) throw new Error(`球队不存在: ${t}`)
  }
  if (home === away) throw new Error('主队与客队不能相同')
  const base = simulateMatch(d, home, away, { n_sims: 4000 })
  const hxg = base.expected_goals.home
  const axg = base.expected_goals.away
  let idx = 0
  for (let i = 1; i < NODE_MINUTES.length; i++) {
    if (Math.abs(NODE_MINUTES[i] - minute) < Math.abs(NODE_MINUTES[idx] - minute)) idx = i
  }
  const mcts = new MCTS(hxg, axg, 3000, 7)
  const result = mcts.search(idx, score_diff)
  result.home_xg = hxg
  result.away_xg = axg
  result.base_probabilities = base.probabilities
  return result
}

// ---------------------------------------------------------------------------
// printable tactical handbook (replaces the server-side ReportLab PDF)
// ---------------------------------------------------------------------------
const esc = (s) => String(s ?? '').replace(/[&<>"']/g, (c) => (
  { '&': '&amp;', '<': '&lt;', '>': '&gt;', '"': '&quot;', "'": '&#39;' }[c]
))
const pad2 = (n) => String(n).padStart(2, '0')
const pctStr = (v) => `${(v * 100).toFixed(1)}%`

function buildReportHtml(d, body) {
  const { team, opponent, formation = '4-3-3', style = 'balanced' } = body
  const now = new Date()
  const styleLabel = STYLE_LABELS[style] || style
  const opp = teamGames(d, opponent)
  const oppStyle = styleProfile(d, opponent)
  const oppWeak = weaknesses(d, oppStyle)
  const oppLast5 = last5Summary(opp)
  const avg = leagueAvg(d)
  const lineup = evaluateLineup(d, team, formation, autoPick(d, team, formation, style).map((p) => p.player_id), style)
  const bench = benchAndAlternatives(d, team, formation, lineup.players.map((p) => p.player?.player_id ?? null), style).bench
  const sim = simulateMatch(d, team, opponent, { n_sims: 6000, seed: 42 })
  const tact = (() => {
    const base = simulateMatch(d, team, opponent, { n_sims: 4000 })
    const mcts = new MCTS(base.expected_goals.home, base.expected_goals.away, 3000, 7)
    let idx = 0
    for (let i = 1; i < NODE_MINUTES.length; i++) {
      if (Math.abs(NODE_MINUTES[i] - 60) < Math.abs(NODE_MINUTES[idx] - 60)) idx = i
    }
    return mcts.search(idx, 0)
  })()
  const metricRows = [
    ['场均进球', 'goals_for_pg', '2'], ['场均失球', 'goals_against_pg', '2'],
    ['场均射门', 'shots_pg', '2'], ['场均被射门', 'shots_against_pg', '2'],
    ['场均射正', 'sot_pg', '2'], ['场均被射正', 'sot_against_pg', '2'],
    ['场均角球', 'corners_pg', '2'], ['场均被角球', 'corners_against_pg', '2'],
    ['射门转化率', 'conversion', '3'], ['控球倾向', 'possession_proxy', '3'],
  ]
  const topPlayers = (t) => d.players.filter((p) => p.team === t)
    .sort((a, b) => b.potential_score - a.potential_score).slice(0, 5)
  const advice = (() => {
    if (!oppWeak.length) return '对手各项指标接近联赛均值，没有明显短板。建议以我为主，按既定风格执行，同时关注临场比分变化及时调整。'
    const parts = oppWeak.map((w) => `针对「${w.label}」：${w.advice}`)
    parts.push(`整体建议：以 ${styleLabel} 打法为基调，在 ${tact.best_action} 等临场调整中优先保证阵型紧凑，减少无谓失误。`)
    return parts.join(' ')
  })()
  const scoreRows = sim.top_scores.slice(0, 6).map((s) =>
    `<tr><td>${s.home} : ${s.away}</td><td class="num">${pctStr(s.prob)}</td></tr>`).join('')
  const tactRows = Object.entries(tact.action_values)
    .sort((a, b) => b[1] - a[1])
    .map(([k, v]) => `<tr><td>${esc(k)}</td><td class="num">${v.toFixed(3)}</td><td class="num">${tact.visits[k]}</td></tr>`).join('')
  const keyRows = (t) => topPlayers(t).map((p) => `<tr><td>${esc(p.web_name)}</td><td>${esc(p.team)}</td><td>${posLabel(p.position)}</td><td class="num">${p.age.toFixed(1)}</td><td class="num">${p.potential_score.toFixed(1)}</td><td class="num">${p.now_cost.toFixed(1)}</td></tr>`).join('')
  const lineupRows = lineup.players.map((p) => `<tr><td>${esc(p.label)}</td><td>${esc(p.role)}</td><td>${p.player ? esc(p.player.web_name) : '—'}</td><td>${p.player ? esc(p.player.team) : '—'}</td><td class="num">${p.player ? p.player.potential_score.toFixed(0) : '—'}</td><td class="num">${p.player ? p.player.now_cost.toFixed(1) : '—'}</td></tr>`).join('')
  return `<!DOCTYPE html>
<html lang="zh-CN"><head><meta charset="utf-8">
<title>赛前战术手册 ${esc(team)} vs ${esc(opponent)}</title>
<style>
  *{box-sizing:border-box} body{font-family:"Microsoft YaHei","PingFang SC","Noto Sans SC",sans-serif;color:#1e293b;margin:0;padding:34px 46px;background:#fff}
  h1{font-size:22px;margin:0 0 4px} h2{font-size:15px;margin:26px 0 10px;padding-bottom:5px;border-bottom:2px solid #0b1f3a}
  .cover{text-align:center;padding:46px 0 30px;border-bottom:1px solid #cbd5e1;margin-bottom:8px}
  .cover .t{font-size:30px;font-weight:800;color:#0b1f3a;letter-spacing:2px}
  .cover .s{font-size:19px;margin:14px 0 6px} .cover .m{font-size:13px;color:#475569;margin-top:8px}
  table{width:100%;border-collapse:collapse;font-size:12.5px;margin:8px 0}
  th,td{border:1px solid #cbd5e1;padding:5px 8px;text-align:left} th{background:#f1f5f9}
  td.num,th.num{text-align:right} .muted{color:#64748b} .small{font-size:12px;color:#475569}
  .grid{display:grid;grid-template-columns:1fr 1fr;gap:14px} .box{border:1px solid #cbd5e1;border-radius:8px;padding:10px 12px}
  .big{font-size:20px;font-weight:800;color:#0b1f3a}
  @media print{body{padding:16px} h2{page-break-after:avoid} table{page-break-inside:avoid}}
</style></head><body>
<div class="cover">
  <div class="t">赛前战术手册</div>
  <div class="s">${esc(team)} &nbsp;vs&nbsp; ${esc(opponent)}</div>
  <div class="m">阵型 ${esc(formation)} · 战术风格 ${esc(styleLabel)} · 英超 ${esc(d.meta.season)}</div>
  <div class="m">生成时间：${now.getFullYear()}-${pad2(now.getMonth() + 1)}-${pad2(now.getDate())} ${pad2(now.getHours())}:${pad2(now.getMinutes())}</div>
  <div class="m">本手册由足球教练智能助教 Agent 自动生成，仅供战术参考</div>
</div>

<h2>一、对手分析：${esc(opponent)}</h2>
<p class="small">${esc(opponent)} 本赛季已赛 ${opp.length} 场，${esc(oppLast5.form_string)}（近 5 场 ${oppLast5.points} 分，进 ${oppLast5.gf} 失 ${oppLast5.ga}）。以下数据与联赛均值对比：</p>
<table><thead><tr><th>指标</th><th class="num">${esc(opponent)}</th><th class="num">联赛均值</th></tr></thead><tbody>
${metricRows.map(([label, key, dg]) => `<tr><td>${label}</td><td class="num">${oppStyle[key]?.toFixed(Number(dg)) ?? '—'}</td><td class="num">${avg[key].toFixed(Number(dg))}</td></tr>`).join('')}
</tbody></table>
<h3 style="font-size:13.5px;margin:14px 0 6px">可利用的弱点</h3>
${oppWeak.length ? oppWeak.map((w) => `<p class="small"><b>${esc(w.label)}</b>（数值 ${w.value} vs 联赛均值 ${w.league_avg}）：${esc(w.advice)}</p>`).join('') : '<p class="small">对手各项数据与联赛均值接近，没有明显短板，建议按常规部署。</p>'}
<h3 style="font-size:13.5px;margin:14px 0 6px">近 5 场走势</h3>
<table><thead><tr><th>轮次</th><th>主客</th><th>对手</th><th class="num">比分</th><th class="num">xG</th><th class="num">被 xG</th></tr></thead><tbody>
${oppLast5.matches.map((m) => `<tr><td>${m.matchweek ?? '—'}</td><td>${m.home ? '主' : '客'}</td><td>${esc(m.opponent)}</td><td class="num">${m.gf}-${m.ga}</td><td class="num">${m.xg_for.toFixed(2)}</td><td class="num">${m.xg_against.toFixed(2)}</td></tr>`).join('')}
</tbody></table>
<p class="small">战术判断：${esc(opp.notes ? '' : '')}${esc((() => { const notes = []; if ((oppStyle.possession_proxy ?? 0.5) > 0.52) notes.push('控球占优，习惯通过中场组织推进'); else if ((oppStyle.possession_proxy ?? 0.5) < 0.46) notes.push('控球率偏低，更依赖转换进攻与定位球'); if ((oppStyle.shots_pg ?? 0) > 14) notes.push('进攻端射门产量高，需要限制其禁区前沿的起脚'); if ((oppStyle.sot_against_pg ?? 0) > 4.5) notes.push('防守端被射正较多，肋部与禁区保护存在漏洞'); if (oppLast5.xg_against > oppLast5.xg_for) notes.push('近 5 场 xG 处于劣势，场面控制力下降'); else notes.push('近 5 场 xG 占优，创造机会能力较强'); return notes.join('；') })())}。</p>

<h2>二、推荐首发阵容</h2>
<p class="small">${esc(team)} · ${esc(formation)} · ${esc(styleLabel)} 风格自动选人；综合评分：进攻 ${lineup.evaluation.attack} / 防守 ${lineup.evaluation.defense} / 组织 ${lineup.evaluation.creativity} / 风格契合 ${lineup.evaluation.style_alignment}。</p>
<table><thead><tr><th>位置</th><th>角色</th><th>球员</th><th>球队</th><th class="num">潜力</th><th class="num">身价(£M)</th></tr></thead><tbody>
${lineupRows}
</tbody></table>
${lineup.warnings.length ? `<p class="small">提示：${lineup.warnings.map(esc).join('；')}</p>` : ''}
<p class="small">替补席建议：${bench.map((b) => esc(b.web_name)).join('、') || '—'}</p>

<h2>三、比赛预测与临场指挥</h2>
<div class="grid">
  <div class="box"><div class="small">期望进球（主 : 客）</div><div class="big">${sim.expected_goals.home} : ${sim.expected_goals.away}</div></div>
  <div class="box"><div class="small">胜 / 平 / 负概率（主队视角）</div><div class="big">${pctStr(sim.probabilities.home_win)} / ${pctStr(sim.probabilities.draw)} / ${pctStr(sim.probabilities.away_win)}</div></div>
  <div class="box"><div class="small">大于 2.5 球 · 双方都进球</div><div class="big">${pctStr(sim.over_2_5)} · ${pctStr(sim.btts)}</div></div>
  <div class="box"><div class="small">期望积分</div><div class="big">${sim.expected_points.home} : ${sim.expected_points.away}</div></div>
</div>
<h3 style="font-size:13.5px;margin:14px 0 6px">最可能的比分</h3>
<table style="width:60%"><thead><tr><th>比分（主 : 客）</th><th class="num">概率</th></tr></thead><tbody>${scoreRows}</tbody></table>
<h3 style="font-size:13.5px;margin:14px 0 6px">MCTS 临场决策（第 60 分钟，比分持平）</h3>
<p class="small">推荐动作：<b>${esc(tact.best_action)}</b>（蒙特卡洛树搜索 3,000 次推演，期望积分最大化）</p>
<table style="width:60%"><thead><tr><th>候选动作</th><th class="num">期望积分</th><th class="num">搜索访问次数</th></tr></thead><tbody>${tactRows}</tbody></table>
<h3 style="font-size:13.5px;margin:14px 0 6px">战术建议</h3>
<p class="small">${esc(advice)}</p>

<h2>四、关键球员</h2>
<h3 style="font-size:13.5px;margin:10px 0 6px">${esc(team)}</h3>
<table><thead><tr><th>球员</th><th>球队</th><th>位置</th><th class="num">年龄</th><th class="num">潜力</th><th class="num">身价(£M)</th></tr></thead><tbody>${keyRows(team)}</tbody></table>
<h3 style="font-size:13.5px;margin:10px 0 6px">${esc(opponent)}</h3>
<table><thead><tr><th>球员</th><th>球队</th><th>位置</th><th class="num">年龄</th><th class="num">潜力</th><th class="num">身价(£M)</th></tr></thead><tbody>${keyRows(opponent)}</tbody></table>
<p class="small" style="margin-top:22px">数据来源：FPL 官方 API · ${esc(d.meta.season)} 赛季（截至 ${esc(d.meta.last_match_date)}）。本手册为纯静态版本，可在浏览器中直接打印或另存为 PDF。</p>
</body></html>`
}

function reportFileName(team, opponent, date = new Date()) {
  const pad = (n) => String(n).padStart(2, '0')
  return `tactical_report_${team}_vs_${opponent}_${date.getFullYear()}${pad(date.getMonth() + 1)}${pad(date.getDate())}_${pad(date.getHours())}${pad(date.getMinutes())}${pad(date.getSeconds())}.html`
}

function readReportList() {
  try {
    const raw = localStorage.getItem(REPORTS_KEY)
    if (raw) {
      const list = JSON.parse(raw)
      if (Array.isArray(list)) return list
    }
  } catch (e) { /* ignore */ }
  return []
}

function writeReportList(list) {
  try { localStorage.setItem(REPORTS_KEY, JSON.stringify(list.slice(0, 20))) } catch (e) { /* ignore */ }
}

async function buildReport(body) {
  const d = await loadData()
  for (const t of [body.team, body.opponent]) {
    if (!d.meta.teams.includes(t)) throw new Error(`球队不存在: ${t}`)
  }
  if (body.team === body.opponent) throw new Error('对手不能是我方球队')
  const html = buildReportHtml(d, body)
  const file = reportFileName(body.team, body.opponent)
  const created = new Date().toISOString()
  const list = readReportList()
  list.unshift({ file, created, size: html.length, params: { ...body } })
  writeReportList(list)
  const url = URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' }))
  return { file, url, created }
}

async function reports() {
  const d = await loadData()
  return {
    reports: readReportList().map((r) => {
      let url = ''
      try {
        const html = buildReportHtml(d, r.params)
        url = URL.createObjectURL(new Blob([html], { type: 'text/html;charset=utf-8' }))
      } catch (e) { /* keep empty url */ }
      return { file: r.file, size: r.size, created: r.created, url }
    }),
  }
}

// ---------------------------------------------------------------------------
// public engine (same surface as the fetch-based api)
// ---------------------------------------------------------------------------
export const engine = {
  meta, prefs, savePrefs,
  dashboard, scout,
  players, player, potential,
  recruit,
  lineupAuto, lineupEval,
  simulate, tactical, fixturePredictions,
  buildReport, reports,
}

export { FORMATIONS }
