"""PDF tactical handbook generator (reportlab, Chinese font via Microsoft YaHei)."""
from __future__ import annotations

import os
from datetime import datetime

from reportlab.lib import colors
from reportlab.lib.enums import TA_CENTER, TA_LEFT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle, getSampleStyleSheet
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import (Flowable, KeepTogether, PageBreak, Paragraph,
                                SimpleDocTemplate, Spacer, Table, TableStyle)

from . import data_store
from .services import lineup, opponent, players, simulation
from .services.features import POSITION_LABELS

_FONT = "MSYH"
_FONT_BOLD = "MSYH-Bold"
_registered = False


def _register_fonts() -> None:
    global _registered, _FONT, _FONT_BOLD
    if _registered:
        return
    candidates = [
        (r"C:\Windows\Fonts\msyh.ttc", 0),
        (r"C:\Windows\Fonts\simhei.ttf", None),
        (r"C:\Windows\Fonts\Deng.ttf", None),
        (r"/usr/share/fonts/opentype/noto/NotoSansCJK-Regular.ttc", 0),
        (r"/usr/share/fonts/truetype/noto/NotoSansCJK-Regular.ttc", 0),
        (r"/usr/share/fonts/truetype/wqy/wqy-microhei.ttc", 0),
        (r"/usr/share/fonts/truetype/wqy/wqy-zenhei.ttc", 0),
    ]
    bold_candidates = [
        (r"C:\Windows\Fonts\msyhbd.ttc", 0),
        (r"C:\Windows\Fonts\simhei.ttf", None),
        (r"/usr/share/fonts/opentype/noto/NotoSansCJK-Bold.ttc", 0),
        (r"/usr/share/fonts/truetype/noto/NotoSansCJK-Bold.ttc", 0),
    ]
    for path, idx in candidates:
        if os.path.exists(path):
            try:
                if idx is None:
                    pdfmetrics.registerFont(TTFont(_FONT, path))
                else:
                    pdfmetrics.registerFont(TTFont(_FONT, path, subfontIndex=idx))
                break
            except Exception:  # noqa: BLE001
                continue
    for path, idx in bold_candidates:
        if os.path.exists(path):
            try:
                if idx is None:
                    pdfmetrics.registerFont(TTFont(_FONT_BOLD, path))
                else:
                    pdfmetrics.registerFont(TTFont(_FONT_BOLD, path, subfontIndex=idx))
                break
            except Exception:  # noqa: BLE001
                continue
    # Last resort: ReportLab's built-in CJK CID font (no font file needed, works on any OS).
    if _FONT not in pdfmetrics.getRegisteredFontNames():
        try:
            from reportlab.pdfbase.cidfonts import UnicodeCIDFont
            pdfmetrics.registerFont(UnicodeCIDFont("STSong-Light"))
            _FONT = "STSong-Light"
            _FONT_BOLD = "STSong-Light"
        except Exception:  # noqa: BLE001
            pass
    _registered = True


# ---- palette ----
NAVY = colors.HexColor("#0B1F3A")
NAVY2 = colors.HexColor("#12325A")
GREEN = colors.HexColor("#12A150")
GREEN_DARK = colors.HexColor("#0C7A3C")
PITCH = colors.HexColor("#14532D")
PITCH_LINE = colors.HexColor("#3FA36B")
LIGHT = colors.HexColor("#F1F5F9")
GREY = colors.HexColor("#64748B")
AMBER = colors.HexColor("#D97706")
RED = colors.HexColor("#B91C1C")


class PitchDiagram(Flowable):
    """Formation diagram with 11 players on a vertical pitch."""

    def __init__(self, players_list: list[dict], width: float = 120 * mm, height: float = 150 * mm):
        super().__init__()
        self.players = players_list
        self.width = width
        self.height = height

    def draw(self) -> None:
        c = self.canv
        w, h = self.width, self.height
        # pitch background with rounded corners
        c.setFillColor(PITCH)
        c.roundRect(0, 0, w, h, 4 * mm, stroke=0, fill=1)
        c.setStrokeColor(PITCH_LINE)
        c.setLineWidth(1.0)
        # outer boundary
        m = 4 * mm
        c.rect(m, m, w - 2 * m, h - 2 * m, stroke=1, fill=0)
        # halfway line
        c.line(m, h / 2, w - m, h / 2)
        c.circle(w / 2, h / 2, 9 * mm, stroke=1, fill=0)
        # penalty areas (top = attack, bottom = own goal)
        pw, ph = w * 0.58, h * 0.16
        c.rect((w - pw) / 2, h - m - ph, pw, ph, stroke=1, fill=0)
        c.rect((w - pw) / 2, m, pw, ph, stroke=1, fill=0)
        gw = w * 0.28
        c.rect((w - gw) / 2, h - m - 3 * mm, gw, 3 * mm, stroke=1, fill=0)
        c.rect((w - gw) / 2, m, gw, 3 * mm, stroke=1, fill=0)
        # players: x 0..100 (own goal -> attack), y 0..100 (left -> right)
        for p in self.players:
            px = m + (p["x"] / 100.0) * (w - 2 * m)
            py = m + (p["y"] / 100.0) * (h - 2 * m)
            c.setFillColor(colors.white)
            c.circle(px, py, 7.5 * mm, stroke=0, fill=1)
            c.setStrokeColor(GREEN)
            c.setLineWidth(1.6)
            c.circle(px, py, 7.5 * mm, stroke=1, fill=0)
            name = (p.get("player") or {}).get("web_name") or p["role"]
            if len(name) > 9:
                name = name[:8] + "…"
            c.setFillColor(NAVY)
            c.setFont(_FONT, 7.2)
            c.drawCentredString(px, py - 1.2 * mm, name)
            c.setFillColor(GREY)
            c.setFont(_FONT, 5.6)
            c.drawCentredString(px, py - 5.0 * mm, p["role"])


def _styles() -> dict:
    _register_fonts()
    base = getSampleStyleSheet()
    return {
        "title": ParagraphStyle("t", parent=base["Title"], fontName=_FONT_BOLD, fontSize=30,
                                leading=38, textColor=colors.white, alignment=TA_CENTER),
        "subtitle": ParagraphStyle("st", parent=base["Normal"], fontName=_FONT, fontSize=13,
                                   leading=20, textColor=colors.HexColor("#CBD5E1"), alignment=TA_CENTER),
        "h1": ParagraphStyle("h1", parent=base["Heading1"], fontName=_FONT_BOLD, fontSize=17,
                             leading=24, textColor=NAVY, spaceBefore=4, spaceAfter=6),
        "h2": ParagraphStyle("h2", parent=base["Heading2"], fontName=_FONT_BOLD, fontSize=12.5,
                             leading=18, textColor=NAVY2, spaceBefore=8, spaceAfter=3),
        "body": ParagraphStyle("b", parent=base["Normal"], fontName=_FONT, fontSize=9.5,
                               leading=15, textColor=colors.HexColor("#1F2937")),
        "small": ParagraphStyle("s", parent=base["Normal"], fontName=_FONT, fontSize=8,
                                leading=12, textColor=GREY),
        "bullet": ParagraphStyle("bu", parent=base["Normal"], fontName=_FONT, fontSize=9.5,
                                 leading=15, textColor=colors.HexColor("#1F2937"),
                                 leftIndent=10, bulletIndent=2),
        "cell": ParagraphStyle("c", parent=base["Normal"], fontName=_FONT, fontSize=8.2,
                               leading=11, textColor=colors.HexColor("#1F2937")),
        "cell_white": ParagraphStyle("cw", parent=base["Normal"], fontName=_FONT_BOLD, fontSize=8.2,
                                     leading=11, textColor=colors.white),
    }


def _on_page(canvas, doc) -> None:
    _register_fonts()
    canvas.saveState()
    w, h = A4
    # top bar
    canvas.setFillColor(NAVY)
    canvas.rect(0, h - 12 * mm, w, 12 * mm, stroke=0, fill=1)
    canvas.setFillColor(colors.white)
    canvas.setFont(_FONT_BOLD, 8.5)
    canvas.drawString(15 * mm, h - 8 * mm, "足球教练智能助教 · 赛前战术手册")
    canvas.setFont(_FONT, 8)
    canvas.setFillColor(colors.HexColor("#CBD5E1"))
    canvas.drawRightString(w - 15 * mm, h - 8 * mm, f"Premier League {data_store.CURRENT_SEASON} · AI 辅助分析")
    # footer
    canvas.setStrokeColor(colors.HexColor("#CBD5E1"))
    canvas.setLineWidth(0.5)
    canvas.line(15 * mm, 13 * mm, w - 15 * mm, 13 * mm)
    canvas.setFillColor(GREY)
    canvas.setFont(_FONT, 7.5)
    canvas.drawString(
        15 * mm, 9 * mm,
        f"数据来源：FPL 官方 API · {data_store.CURRENT_SEASON} 赛季（截至 {data_store.last_match_date()}）",
    )
    canvas.drawRightString(w - 15 * mm, 9 * mm, f"第 {doc.page} 页")
    canvas.restoreState()


def _cover(team: str, opponent_team: str, formation: str, style: str) -> list:
    st = _styles()
    w, h = A4
    elems = []
    elems.append(Spacer(1, 55 * mm))
    elems.append(Paragraph("赛前战术手册", st["title"]))
    elems.append(Spacer(1, 8 * mm))
    elems.append(Paragraph(f"{team}  vs  {opponent_team}", st["subtitle"]))
    elems.append(Spacer(1, 4 * mm))
    elems.append(Paragraph(f"阵型 {formation} · 战术风格 {players.STYLE_LABELS.get(style, style)}",
                           st["subtitle"]))
    elems.append(Spacer(1, 30 * mm))
    elems.append(Paragraph(f"生成时间：{datetime.now().strftime('%Y-%m-%d %H:%M')}",
                           st["subtitle"]))
    elems.append(Spacer(1, 6 * mm))
    elems.append(Paragraph("本手册由足球教练智能助教 Agent 自动生成，仅供战术参考",
                           ParagraphStyle("note", parent=st["small"], alignment=TA_CENTER,
                                          textColor=colors.HexColor("#94A3B8"), fontSize=8.5)))
    elems.append(PageBreak())
    return elems


def _section_opponent(team: str, opponent_team: str) -> list:
    st = _styles()
    data = opponent.analyze_opponent(opponent_team)
    style = data["style"]
    last5 = data["last5"]
    elems = [Paragraph(f"一、对手分析：{opponent_team}", st["h1"])]
    elems.append(Paragraph(
        f"本赛季已赛 {data['played']} 场，战绩 {last5['wins']} 胜 {last5['draws']} 平 {last5['losses']} 负（近 5 场），"
        f"近 5 场进 {last5['gf']} 球失 {last5['ga']} 球，xG {last5['xg_for']} : {last5['xg_against']}。",
        st["body"]))
    elems.append(Spacer(1, 3 * mm))

    # style metric table
    avg = data["league_avg"]
    rows = [
        ["指标", "对手", "联赛均值", "评价"],
        ["场均进球", f"{style['goals_for_pg']:.2f}", f"{avg['goals_for_pg']:.2f}",
         "偏强" if style["goals_for_pg"] > avg["goals_for_pg"] else "偏弱"],
        ["场均失球", f"{style['goals_against_pg']:.2f}", f"{avg['goals_against_pg']:.2f}",
         "偏多" if style["goals_against_pg"] > avg["goals_against_pg"] else "偏少"],
        ["场均射门", f"{style['shots_pg']:.2f}", f"{avg['shots_pg']:.2f}",
         "进攻活跃" if style["shots_pg"] > avg["shots_pg"] else "进攻一般"],
        ["场均被射门", f"{style['shots_against_pg']:.2f}", f"{avg['shots_against_pg']:.2f}",
         "防守压力大" if style["shots_against_pg"] > avg["shots_against_pg"] else "防守稳固"],
        ["场均射正", f"{style['sot_pg']:.2f}", f"{avg['sot_pg']:.2f}", ""],
        ["场均被射正", f"{style['sot_against_pg']:.2f}", f"{avg['sot_against_pg']:.2f}", ""],
        ["场均角球", f"{style['corners_pg']:.2f}", f"{avg['corners_pg']:.2f}", ""],
        ["控球倾向", f"{style['possession_proxy']:.3f}", f"{avg['possession_proxy']:.3f}",
         "控球型" if style["possession_proxy"] > avg["possession_proxy"] else "反击型"],
        ["射门转化率", f"{style['conversion']:.3f}", f"{avg['conversion']:.3f}", ""],
    ]
    t = Table(rows, colWidths=[32 * mm, 26 * mm, 26 * mm, 40 * mm], repeatRows=1)
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), _FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"),
        ("TOPPADDING", (0, 0), (-1, -1), 4),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 4),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
    ]))
    elems.append(t)
    elems.append(Spacer(1, 4 * mm))

    # weaknesses
    elems.append(Paragraph("可利用的弱点", st["h2"]))
    if not data["weaknesses"]:
        elems.append(Paragraph("对手各项数据与联赛均值接近，没有明显短板，建议按常规部署。", st["body"]))
    else:
        for w in data["weaknesses"]:
            elems.append(Paragraph(
                f"<b>{w['label']}</b>（{w['value']:.2f} vs 联赛均值 {w['league_avg']:.2f}）：{w['advice']}",
                st["bullet"], bulletText="•"))
    elems.append(Spacer(1, 3 * mm))
    elems.append(Paragraph("近 5 场走势", st["h2"]))
    l5rows = [["日期", "对手", "主客", "比分", "结果", "xG", "xGA"]]
    for m in last5["matches"]:
        l5rows.append([m["date"], m["opponent"], "主" if m["home"] else "客",
                       f"{m['gf']}-{m['ga']}", m["result"],
                       f"{m['xg_for']:.2f}", f"{m['xg_against']:.2f}"])
    t2 = Table(l5rows, colWidths=[22 * mm, 34 * mm, 14 * mm, 16 * mm, 14 * mm, 18 * mm, 18 * mm])
    t2.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), _FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8.2),
        ("BACKGROUND", (0, 0), (-1, 0), NAVY2),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ALIGN", (2, 1), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    elems.append(t2)
    elems.append(Spacer(1, 3 * mm))
    elems.append(Paragraph("战术判断：" + "；".join(data["notes"]), st["body"]))
    elems.append(PageBreak())
    return elems


def _section_lineup(team: str, formation: str, style: str) -> list:
    st = _styles()
    res = lineup.auto_lineup(team, formation, style)
    elems = [Paragraph("二、推荐首发阵容", st["h1"])]
    elems.append(Paragraph(
        f"{team} · {formation} · {players.STYLE_LABELS.get(style, style)}风格。"
        f"评分：进攻 {res['evaluation']['attack']} / 防守 {res['evaluation']['defense']} / "
        f"创造 {res['evaluation']['creativity']} / 出勤 {res['evaluation']['availability']} / "
        f"潜力 {res['evaluation']['potential']} / 风格契合 {res['evaluation']['style_alignment']}。",
        st["body"]))
    elems.append(Spacer(1, 4 * mm))
    elems.append(PitchDiagram(res["players"], width=118 * mm, height=140 * mm))
    elems.append(Spacer(1, 4 * mm))
    rows = [["位置", "球员", "球队", "潜力", "身价"]]
    for p in res["players"]:
        pl = p["player"]
        if pl:
            rows.append([p["label"], pl["web_name"], pl["team"],
                         f"{pl['potential_score']:.1f}", f"£{pl['now_cost']:.1f}M"])
        else:
            rows.append([p["label"], "—", "—", "—", "—"])
    t = Table(rows, colWidths=[30 * mm, 42 * mm, 42 * mm, 20 * mm, 20 * mm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), _FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8.3),
        ("BACKGROUND", (0, 0), (-1, 0), NAVY),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ALIGN", (3, 1), (-1, -1), "CENTER"),
        ("TOPPADDING", (0, 0), (-1, -1), 3),
        ("BOTTOMPADDING", (0, 0), (-1, -1), 3),
    ]))
    elems.append(t)
    if res["warnings"]:
        elems.append(Spacer(1, 2 * mm))
        for w in res["warnings"]:
            elems.append(Paragraph(f"提示：{w}", st["small"]))
    bench = lineup.bench_and_alternatives(
        team, formation, [p["player"]["player_id"] if p["player"] else None for p in res["players"]], style)["bench"]
    if bench:
        elems.append(Spacer(1, 2 * mm))
        elems.append(Paragraph("替补席建议：" + "、".join(b["web_name"] for b in bench), st["small"]))
    elems.append(PageBreak())
    return elems


def _section_tactics(team: str, opponent_team: str, style: str) -> list:
    st = _styles()
    sim = simulation.simulate_match(team, opponent_team, n_sims=6000, seed=42)
    tac = simulation.tactical_simulation(team, opponent_team, minute=60, score_diff=0)
    elems = [Paragraph("三、比赛预测与临场指挥", st["h1"])]
    probs = sim["probabilities"]
    elems.append(Paragraph(
        f"期望进球：{team} {sim['expected_goals']['home']:.2f} — {sim['expected_goals']['away']:.2f} {opponent_team}。"
        f"胜 / 平 / 负概率：{probs['home_win']*100:.1f}% / {probs['draw']*100:.1f}% / {probs['away_win']*100:.1f}%；"
        f"大 2.5 球概率 {sim['over_2_5']*100:.1f}%，双方进球概率 {sim['btts']*100:.1f}%。",
        st["body"]))
    elems.append(Spacer(1, 3 * mm))
    elems.append(Paragraph("最可能的比分", st["h2"]))
    rows = [["比分", "概率"]]
    for s in sim["top_scores"][:6]:
        rows.append([f"{s['home']}-{s['away']}", f"{s['prob']*100:.1f}%"])
    t = Table(rows, colWidths=[40 * mm, 30 * mm])
    t.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), _FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), NAVY2),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
    ]))
    elems.append(t)
    elems.append(Spacer(1, 4 * mm))
    elems.append(Paragraph("MCTS 临场决策（第 60 分钟，比分持平）", st["h2"]))
    elems.append(Paragraph(
        f"基于 3,000 次蒙特卡洛树搜索，当前局面最优战术：<b>{tac['best_action']}</b>。"
        f"各选项的期望积分如下（数值越高越好）：", st["body"]))
    rows2 = [["战术选项", "期望积分", "搜索访问次数"]]
    for label, val in tac["action_values"].items():
        rows2.append([label, f"{val:.3f}", str(tac["visits"].get(label, 0))])
    t2 = Table(rows2, colWidths=[45 * mm, 30 * mm, 35 * mm])
    t2.setStyle(TableStyle([
        ("FONTNAME", (0, 0), (-1, -1), _FONT),
        ("FONTSIZE", (0, 0), (-1, -1), 8.5),
        ("BACKGROUND", (0, 0), (-1, 0), NAVY2),
        ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
        ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
        ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
        ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
        ("ALIGN", (1, 1), (-1, -1), "CENTER"),
    ]))
    elems.append(t2)
    elems.append(Spacer(1, 4 * mm))
    advice = {
        "possession": "坚持传控思路：通过中场短传渗透拉开对手防线，边后卫适时套上，丢球后立即就地反抢。",
        "counter": "防守反击：中后场保持紧凑，抢断后第一时间找边路或前锋身后，争取 3 脚内完成射门。",
        "pressing": "高位逼抢：前锋线从对手中卫出球开始施压，中场同步前压，压缩其出球空间并就地反击。",
        "balanced": "攻守均衡：控球时稳步推进，失球后保持阵型完整，根据比分变化在 60 分钟后调整节奏。",
    }[style]
    elems.append(Paragraph("战术建议", st["h2"]))
    elems.append(Paragraph(advice, st["body"]))
    elems.append(PageBreak())
    return elems


def _section_key_players(team: str, opponent_team: str) -> list:
    st = _styles()
    df = players.enriched_players()
    elems = [Paragraph("四、关键球员", st["h1"])]
    for tname in (team, opponent_team):
        elems.append(Paragraph(tname, st["h2"]))
        own = df[df["team"] == tname].sort_values("potential_score", ascending=False).head(5)
        rows = [["球员", "位置", "潜力评分", "预测积分", "进球/助攻", "身价"]]
        for _, r in own.iterrows():
            rows.append([r["web_name"], POSITION_LABELS.get(r["position"], r["position"]),
                         f"{r['potential_score']:.1f}", f"{r['predicted_points']:.1f}",
                         f"{int(r['goals'])}/{int(r['assists'])}", f"£{r['now_cost']:.1f}M"])
        t = Table(rows, colWidths=[34 * mm, 16 * mm, 22 * mm, 22 * mm, 24 * mm, 22 * mm])
        t.setStyle(TableStyle([
            ("FONTNAME", (0, 0), (-1, -1), _FONT),
            ("FONTSIZE", (0, 0), (-1, -1), 8.3),
            ("BACKGROUND", (0, 0), (-1, 0), NAVY),
            ("TEXTCOLOR", (0, 0), (-1, 0), colors.white),
            ("FONTNAME", (0, 0), (-1, 0), _FONT_BOLD),
            ("ROWBACKGROUNDS", (0, 1), (-1, -1), [colors.white, LIGHT]),
            ("GRID", (0, 0), (-1, -1), 0.4, colors.HexColor("#CBD5E1")),
            ("ALIGN", (2, 1), (-1, -1), "CENTER"),
        ]))
        elems.append(t)
        elems.append(Spacer(1, 4 * mm))
    elems.append(Paragraph(
        "说明：潜力评分为模型对本赛季后续表现的预测（0-100），结合了本赛季每 90 分钟数据、出场时间、"
        "年龄与历史积分；预测积分按 38 轮折算。数据仅供战术参考。", st["small"]))
    return elems


def build_tactical_report(team: str, opponent_team: str, formation: str = "4-3-3",
                          style: str = "balanced") -> str:
    _register_fonts()
    os.makedirs(data_store.OUTPUT_DIR, exist_ok=True)
    stamp = datetime.now().strftime("%Y%m%d_%H%M%S")
    safe = lambda s: s.replace(" ", "_").replace("/", "_").replace("'", "")
    filename = f"tactical_report_{safe(team)}_vs_{safe(opponent_team)}_{stamp}.pdf"
    path = os.path.join(data_store.OUTPUT_DIR, filename)
    doc = SimpleDocTemplate(
        path, pagesize=A4,
        leftMargin=18 * mm, rightMargin=18 * mm, topMargin=20 * mm, bottomMargin=20 * mm,
        title=f"{team} vs {opponent_team} 赛前战术手册",
        author="足球教练智能助教 Agent",
    )
    elems: list = []
    elems += _cover(team, opponent_team, formation, style)
    elems += _section_opponent(team, opponent_team)
    elems += _section_lineup(team, formation, style)
    elems += _section_tactics(team, opponent_team, style)
    elems += _section_key_players(team, opponent_team)
    doc.build(elems, onFirstPage=_on_page, onLaterPages=_on_page)
    return path
