#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
台股個股全方位分析雲端網頁 App (Streamlit — 支援 iPhone / iPad / 電腦)
"""

from __future__ import annotations

import urllib.parse
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from analyzer_core import analyze_stock

st.set_page_config(
    page_title="台股個股全方位分析｜基本・技術・籌碼・國內外消息",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

# Mobile-friendly custom CSS (台股紅漲綠跌慣例)
st.markdown(
    """
    <style>
    .block-container { padding-top: 1.2rem; padding-bottom: 2.5rem; }
    .score-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 14px 16px;
        box-shadow: 0 1px 3px rgba(15, 23, 42, 0.05);
    }
    .badge-up { background: #fef2f2; color: #b91c1c; border: 1px solid #fecaca; padding: 3px 10px; border-radius: 999px; font-weight: 700; font-size: 0.85rem; }
    .badge-down { background: #f0fdf4; color: #15803d; border: 1px solid #bbf7d0; padding: 3px 10px; border-radius: 999px; font-weight: 700; font-size: 0.85rem; }
    .badge-flat { background: #f8fafc; color: #475569; border: 1px solid #cbd5e1; padding: 3px 10px; border-radius: 999px; font-weight: 700; font-size: 0.85rem; }
    .news-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 12px;
        padding: 12px 14px;
        margin-bottom: 10px;
    }
    </style>
    """,
    unsafe_allow_html=True,
)


@st.cache_data(ttl=900, show_spinner=False)
def cached_analyze(ticker: str, token: str) -> dict:
    return analyze_stock(ticker, token)


def get_default_token() -> str:
    try:
        return st.secrets.get("FINMIND_TOKEN", "")
    except Exception:
        return ""


def build_markdown_report(data: dict, horizon_key: str) -> str:
    m = data["meta"]
    s = data["scores"]
    h = data["horizons"][horizon_key]
    lines = [
        f"# {m['ticker']} {m['name']} 全方位分析結論 ({m['as_of']})",
        f"- 收盤價：{m['price']:,.2f} 元（{m['chg']:+.2f} / {m['chg_pct']:+.2f}%）｜本益比：{m['pe'] or 'N/A'}x｜季線乖離：{m['ma60_gap_pct']:+.2f}%",
        f"- 四大面向評分：基本面 {s['fundamental']} / 技術面 {s['technical']} / 籌碼面 {s['chips']} / 消息面 {s['news']}",
        f"\n## {h['label']} 結論：{h['rating']}（{h['score']}/100）",
        h["summary"],
        "\n### 核心偏多依據",
        *[f"- {p}" for p in data["bull_points"]],
        "\n### 核心風險與警示",
        *[f"- {p}" for p in data["bear_points"]],
        f"\n### 關鍵價位\n- 支撐：{m['support']:,.2f}｜季線：{m['ma60']:,.2f}｜壓力：{m['resist']:,.2f}",
    ]
    return "\n".join(lines)


# ==================== TOP CONTROLS (IPHONE FRIENDLY) ====================
st.title("📈 台股個股全方位分析")

if "ticker" not in st.session_state:
    st.session_state["ticker"] = "2330"

c_in, c_btn, c_hor = st.columns([2, 1, 2])
with c_in:
    ticker_input = st.text_input(
        "輸入台股代號（上市／上櫃皆可）",
        value=st.session_state["ticker"],
        placeholder="例如 2330、2454、2317、6488",
        label_visibility="collapsed",
    ).strip()
with c_btn:
    run_btn = st.button("🔍 立即分析", type="primary", use_container_width=True)
with c_hor:
    horizon_label = st.radio(
        "操作週期",
        ["短線 (1–10日)", "波段 (1–3月)", "長線 (6月+)"],
        index=1,
        horizontal=True,
        label_visibility="collapsed",
    )

# Quick tap presets
preset_cols = st.columns(5)
presets = [("2330", "2330 台積電"), ("2454", "2454 聯發科"), ("2317", "2317 鴻海"), ("2308", "2308 台達電"), ("0050", "0050 台灣50")]
for col, (code, label) in zip(preset_cols, presets):
    if col.button(label, use_container_width=True):
        st.session_state["ticker"] = code
        st.rerun()

if run_btn and ticker_input:
    st.session_state["ticker"] = ticker_input

with st.sidebar:
    st.subheader("⚙️ 進階設定")
    user_token = st.text_input("FinMind API Token（選填）", value=get_default_token(), type="password")
    if st.button("清除快取並重新抓取", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.caption("資料來源：Yahoo Finance、FinMind Open API、Google News 台灣與外媒 RSS。僅供研究參考，非投資建議。")

horizon_map = {"短線 (1–10日)": "short", "波段 (1–3月)": "swing", "長線 (6月+)": "long"}
horizon_key = horizon_map[horizon_label]
active_ticker = st.session_state["ticker"]

with st.spinner(f"正在即時抓取 {active_ticker} 基本面、技術面、籌碼面與國內外新聞..."):
    try:
        data = cached_analyze(active_ticker, user_token)
    except Exception as exc:
        st.error(f"無法載入 {active_ticker}：{exc}")
        st.stop()

m = data["meta"]
s = data["scores"]
h = data["horizons"][horizon_key]

# ==================== HEADER METRICS ====================
st.markdown(f"### {m['ticker']} {m['name']} `{m['english_name']}`")
st.caption(f"{m['market']}｜資料基準日：{m['as_of']}｜台股慣例：紅漲綠跌")

hm1, hm2, hm3, hm4 = st.columns(4)
hm1.metric("最新收盤價", f"{m['price']:,.2f}", f"{m['chg']:+.2f} ({m['chg_pct']:+.2f}%)", delta_color="inverse")
hm2.metric("季線 (60MA) 乖離", f"{m['ma60_gap_pct']:+.2f}%", f"季線 {m['ma60']:,.2f}", delta_color="off")
hm3.metric("本益比 (PE)", f"{m['pe']:.2f}x" if m["pe"] else "N/A", f"市值 {m['market_cap_b']/1000:.2f} 兆" if m["market_cap_b"] else "")
hm4.metric(f"{h['label']} 評分", f"{h['score']} / 100", h["rating"].split("｜")[0], delta_color="off")

# ==================== 5 TABS ====================
tab1, tab2, tab3, tab4, tab5 = st.tabs([
    "🎯 綜合結論",
    "📊 基本面與估值",
    "📈 技術面趨勢",
    "🏦 籌碼與法人",
    "🌍 國內外消息",
])

# -------------------- TAB 1: VERDICT --------------------
with tab1:
    p_cols = st.columns(4)
    pillars = [
        ("基本面", s["fundamental"], data["pillar_summaries"]["fundamental"]),
        ("技術面", s["technical"], data["pillar_summaries"]["technical"]),
        ("籌碼面", s["chips"], data["pillar_summaries"]["chips"]),
        ("國內外消息", s["news"], data["pillar_summaries"]["news"]),
    ]
    for col, (name, sc, summary) in zip(p_cols, pillars):
        color = "#dc2626" if sc >= 65 else ("#d97706" if sc >= 48 else "#16a34a")
        col.markdown(
            f"""
            <div class="score-card">
              <div style="font-size:0.85rem;color:#64748b;font-weight:600;">{name}</div>
              <div style="font-size:1.9rem;font-weight:800;color:{color};margin:2px 0;">{sc}<span style="font-size:0.85rem;color:#94a3b8;"> / 100</span></div>
              <div style="font-size:0.78rem;color:#475569;line-height:1.45;">{summary}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")
    vc1, vc2 = st.columns([3, 2])
    with vc1:
        badge_cls = "badge-up" if h["tone"] == "up" else ("badge-down" if h["tone"] == "down" else "badge-flat")
        st.markdown(f"#### {h['label']} 綜合評級：<span class='{badge_cls}'>{h['rating']}</span>", unsafe_allow_html=True)
        st.caption(f"權重配置：{h['weights']}")
        st.write(h["summary"])
        st.markdown("**操作觀察重點**")
        for b in h["bullets"]:
            st.markdown(f"- {b}")
        st.info(f"關鍵價位參考｜支撐：**{m['support']:,.2f}** ｜ 季線：**{m['ma60']:,.2f}** ｜ 壓力：**{m['resist']:,.2f}**")
        st.download_button(
            "📥 下載完整分析結論 (.md)",
            data=build_markdown_report(data, horizon_key),
            file_name=f"{m['ticker']}_{m['as_of']}_analysis.md",
            mime="text/markdown",
        )

    with vc2:
        radar = go.Figure(
            data=go.Scatterpolar(
                r=[s["fundamental"], s["technical"], s["chips"], s["news"], s["fundamental"]],
                theta=["基本面", "技術面", "籌碼面", "消息面", "基本面"],
                fill="toself",
                fillcolor="rgba(30, 58, 138, 0.2)",
                line=dict(color="#1e3a8a", width=2.5),
            )
        )
        radar.update_layout(
            polar=dict(radialaxis=dict(visible=True, range=[0, 100])),
            showlegend=False,
            height=300,
            margin=dict(l=30, r=30, t=20, b=20),
        )
        st.plotly_chart(radar, use_container_width=True)

    b1, b2 = st.columns(2)
    with b1:
        st.markdown("##### 🔴 核心偏多依據（→ 為什麼看多）")
        for pt in data["bull_points"]:
            st.success(pt)
    with b2:
        st.markdown("##### 🟢 核心風險與偏空警示（→ 為什麼需警戒）")
        for pt in data["bear_points"]:
            st.warning(pt)

# -------------------- TAB 2: FUNDAMENTALS --------------------
with tab2:
    f = data["fundamentals"]
    fk1, fk2, fk3, fk4 = st.columns(4)
    fk1.metric("最新月營收", f"{f['latest_rev_b']:,.2f} 億" if f["latest_rev_b"] else "N/A", f"YoY {f['latest_rev_yoy']:+.1f}%" if f["latest_rev_yoy"] is not None else "", delta_color="inverse")
    fk2.metric("毛利率 / 營益率", f"{f['gross_m']}%" if f["gross_m"] is not None else "N/A", f"營益 {f['op_m']}%" if f["op_m"] is not None else "", delta_color="off")
    fk3.metric("淨利率 / ROE", f"{f['net_m']}%" if f["net_m"] is not None else "N/A", f"ROE {f['roe']}%" if f["roe"] is not None else "", delta_color="off")
    fk4.metric("現金殖利率", f"{f['div_yield']}%" if f["div_yield"] is not None else "N/A", f"PE {m['pe']}x" if m["pe"] else "", delta_color="off")

    fc1, fc2 = st.columns(2)
    with fc1:
        st.markdown("##### 近 12 個月營收與年增率 (YoY%)")
        if f["monthly_revenue"]:
            rdf = pd.DataFrame(f["monthly_revenue"])
            fig_rev = make_subplots(specs=[[{"secondary_y": True}]])
            fig_rev.add_trace(go.Bar(x=rdf["month"], y=rdf["rev_b"], name="營收 (億元)", marker_color="#1e3a8a"), secondary_y=False)
            fig_rev.add_trace(go.Scatter(x=rdf["month"], y=rdf["yoy"], name="YoY (%)", line=dict(color="#dc2626", width=2.5)), secondary_y=True)
            fig_rev.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10), legend=dict(orientation="h", y=1.12))
            st.plotly_chart(fig_rev, use_container_width=True)
        else:
            st.info("FinMind 暫無此檔月營收資料（ETF 或額度限制時會略過）。")

    with fc2:
        st.markdown("##### 本益比 (PE) 歷史走勢")
        if f["pe_history"]:
            pdf = pd.DataFrame(f["pe_history"])
            fig_pe = go.Figure(go.Scatter(x=pdf["date"], y=pdf["pe"], mode="lines", fill="tozeroy", line=dict(color="#7c3aed", width=2)))
            fig_pe.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10), yaxis_title="PE (x)")
            st.plotly_chart(fig_pe, use_container_width=True)
        else:
            st.info("暫無歷史 PE 序列資料。")

# -------------------- TAB 3: TECHNICALS --------------------
with tab3:
    t = data["technicals"]
    rng = st.radio("顯示區間", ["近 3 個月", "近 6 個月", "近 1 年", "近 2 年"], index=1, horizontal=True)
    bars_map = {"近 3 個月": 65, "近 6 個月": 130, "近 1 年": 250, "近 2 年": 500}
    tdf = t["df"].tail(bars_map[rng])

    fig_k = make_subplots(rows=2, cols=1, shared_xaxes=True, vertical_spacing=0.06, row_heights=[0.74, 0.26])
    fig_k.add_trace(
        go.Candlestick(
            x=tdf["date_str"], open=tdf["Open"], high=tdf["High"], low=tdf["Low"], close=tdf["Close"],
            increasing_line_color="#dc2626", decreasing_line_color="#16a34a", name="K線",
        ),
        row=1, col=1,
    )
    fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf["ma20"], name="MA20 月線", line=dict(color="#f59e0b", width=1.6)), row=1, col=1)
    fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf["ma60"], name="MA60 季線", line=dict(color="#2563eb", width=1.8)), row=1, col=1)
    vol_colors = ["#dc2626" if c >= o else "#16a34a" for c, o in zip(tdf["Close"], tdf["Open"])]
    fig_k.add_trace(go.Bar(x=tdf["date_str"], y=tdf["Volume"] / 1000.0, name="成交量 (張)", marker_color=vol_colors), row=2, col=1)
    fig_k.update_layout(height=470, xaxis_rangeslider_visible=False, margin=dict(l=10, r=10, t=15, b=10), legend=dict(orientation="h", y=1.08))
    st.plotly_chart(fig_k, use_container_width=True)

    tk1, tk2, tk3, tk4 = st.columns(4)
    tk1.metric("RSI (14)", f"{t['rsi14']}")
    tk2.metric("KD (9,3,3)", f"K {t['k9']} / D {t['d9']}")
    tk3.metric("MACD 柱狀體", f"{t['macd_hist']:+.2f}")
    tk4.metric("ATR(14) / 量比", f"{t['atr14']} / {t['vol_ratio']}x")

    for note in t["notes"]:
        st.markdown(f"- {note}")

# -------------------- TAB 4: CHIPS --------------------
with tab4:
    c = data["chips"]
    ck1, ck2, ck3, ck4 = st.columns(4)
    ck1.metric("近 5 日外資", f"{c['foreign_5d']:+,} 張")
    ck2.metric("近 5 日投信", f"{c['trust_5d']:+,} 張")
    ck3.metric("最新融資餘額", f"{c['margin_bal']:,} 張" if c["margin_bal"] is not None else "N/A")
    ratio = f"{(c['short_bal'] / c['margin_bal'] * 100):.2f}%" if (c["margin_bal"] and c["short_bal"] is not None) else "N/A"
    ck4.metric("最新融券 / 券資比", f"{c['short_bal']:,} 張" if c["short_bal"] is not None else "N/A", f"券資比 {ratio}", delta_color="off")

    if c["daily_flows"]:
        cdf = pd.DataFrame(c["daily_flows"])
        fig_c = go.Figure()
        fig_c.add_trace(go.Bar(x=cdf["date"], y=cdf["foreign"], name="外資 (張)", marker_color=["#dc2626" if v >= 0 else "#16a34a" for v in cdf["foreign"]]))
        fig_c.add_trace(go.Bar(x=cdf["date"], y=cdf["trust"], name="投信 (張)", marker_color="#2563eb"))
        fig_c.add_trace(go.Bar(x=cdf["date"], y=cdf["dealer"], name="自營商 (張)", marker_color="#f59e0b"))
        fig_c.update_layout(barmode="group", height=350, margin=dict(l=10, r=10, t=20, b=10), legend=dict(orientation="h", y=1.12))
        st.plotly_chart(fig_c, use_container_width=True)
    else:
        st.info("FinMind 暫無此檔近期三大法人買賣超資料，建議點下方網站連結查詢。")

    st.markdown("##### 🔗 一鍵直達台股籌碼與財報專門站")
    tk = m["ticker"]
    ext_links = [
        ("股狗網 Stockdog", f"https://www.stockdog.com.tw/stockdog/index.php?m=overview&sid={tk}"),
        ("玩股網 WantGoo", f"https://www.wantgoo.com/stock/{tk}"),
        ("Goodinfo! 台灣股市", f"https://goodinfo.tw/tw/StockDetail.asp?STOCK_ID={tk}"),
        ("財報狗 StatementDog", f"https://statementdog.com/analysis/{tk}"),
        ("CMoney 籌碼K線", f"https://www.cmoney.tw/finance/{tk}/f00025"),
        ("神秘金字塔 大戶", f"https://norway.twsthr.info/StockHolders.aspx?stock={tk}"),
    ]
    lcols = st.columns(3)
    for idx, (label, url) in enumerate(ext_links):
        lcols[idx % 3].link_button(f"{label} ↗", url, use_container_width=True)

# -------------------- TAB 5: NEWS & FORUMS --------------------
with tab5:
    nf1, nf2 = st.columns([2, 2])
    with nf1:
        news_filter = st.radio("篩選來源與情緒", ["全部", "🌍 國外新聞", "🇹🇼 台灣新聞", "偏多", "偏空"], horizontal=True)
    with nf2:
        kw = st.text_input("關鍵字搜尋", placeholder="例如 AI、營收、target、Texas...")

    items = data["news"]
    filtered = []
    for n in items:
        if news_filter == "🌍 國外新聞" and n["region"] != "global":
            continue
        if news_filter == "🇹🇼 台灣新聞" and n["region"] != "taiwan":
            continue
        if news_filter == "偏多" and n["sentiment"] != "bullish":
            continue
        if news_filter == "偏空" and n["sentiment"] != "bearish":
            continue
        if kw and kw.lower() not in (n["title"] + " " + n["source"]).lower():
            continue
        filtered.append(n)

    if not filtered:
        st.info("查無符合條件的新聞消息。")
    else:
        for n in filtered:
            r_tag = "🌍 國外" if n["region"] == "global" else "🇹🇼 台灣"
            s_tag = "🔴 偏多" if n["sentiment"] == "bullish" else ("🟢 偏空" if n["sentiment"] == "bearish" else "⚪ 中性")
            st.markdown(
                f"""
                <div class="news-card">
                  <div style="font-size:0.78rem;color:#64748b;margin-bottom:4px;">{r_tag} ・ {s_tag} ・ {n['source']} ・ {n['date']}</div>
                  <a href="{n['url']}" target="_blank" style="font-size:0.95rem;font-weight:700;color:#0f172a;text-decoration:none;">{n['title']} ↗</a>
                </div>
                """,
                unsafe_allow_html=True,
            )

    st.markdown("##### 💬 大型股市論壇與外媒快捷查詢")
    zh_q = urllib.parse.quote(m["name"])
    en_q = urllib.parse.quote(m["english_name"])
    f_links = [
        ("PTT Stock 板", f"https://www.ptt.cc/bbs/Stock/search?q={zh_q}"),
        ("CMoney 爆料同學會", f"https://www.cmoney.tw/forum/stock/{m['ticker']}"),
        ("鉅亨網個股新聞", f"https://www.cnyes.com/twstock/{m['ticker']}/news"),
        ("Yahoo Finance Global", f"https://finance.yahoo.com/quote/{m['ticker']}.TW/news/"),
        ("Reuters 英文搜尋", f"https://www.reuters.com/site-search/?query={en_q}"),
        ("Google News (EN)", f"https://news.google.com/search?q={en_q}&hl=en-US&gl=US&ceid=US:en"),
    ]
    fcols = st.columns(3)
    for idx, (label, url) in enumerate(f_links):
        fcols[idx % 3].link_button(f"{label} ↗", url, use_container_width=True)
