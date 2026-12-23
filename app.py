#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
台股個股全方位分析雲端網頁 App (Streamlit v8 — 支援 iPhone / iPad / 電腦)
升級重點：
- 移除上方多餘的短線／波段／長線切換按鈕
- 綜合結論頁直接給出整體「買進／分批買進／觀望／減碼／賣出」明確建議、參考防守／壓力價位
- 直接並排完整列出短線、波段、長線三個週期各自的操作建議與注意事項，一眼看完不用切換
"""

from __future__ import annotations

import urllib.parse
import pandas as pd
import plotly.graph_objects as go
from plotly.subplots import make_subplots
import streamlit as st

from analyzer_core import analyze_stock, fetch_all_tw_stocks, fetch_market_pe_snapshot, resolve_stock_query

st.set_page_config(
    page_title="Stock helper｜台股基本・技術・籌碼・國內外消息",
    page_icon="📈",
    layout="wide",
    initial_sidebar_state="collapsed",
)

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
        color: #0f172a;
    }
    .verdict-banner-up {
        background: linear-gradient(135deg, #fef2f2 0%, #fff1f2 100%);
        border: 2px solid #dc2626;
        border-radius: 16px;
        padding: 18px 20px;
        color: #0f172a;
    }
    .verdict-banner-down {
        background: linear-gradient(135deg, #f0fdf4 0%, #ecfdf5 100%);
        border: 2px solid #16a34a;
        border-radius: 16px;
        padding: 18px 20px;
        color: #0f172a;
    }
    .verdict-banner-flat {
        background: linear-gradient(135deg, #f8fafc 0%, #f1f5f9 100%);
        border: 2px solid #64748b;
        border-radius: 16px;
        padding: 18px 20px;
        color: #0f172a;
    }
    .horizon-card {
        background: #ffffff;
        border: 1px solid #e2e8f0;
        border-radius: 14px;
        padding: 16px;
        height: 100%;
        color: #0f172a;
    }
    .badge-up { background: #dc2626; color: #ffffff; padding: 3px 11px; border-radius: 999px; font-weight: 800; font-size: 0.85rem; display: inline-block; }
    .badge-down { background: #16a34a; color: #ffffff; padding: 3px 11px; border-radius: 999px; font-weight: 800; font-size: 0.85rem; display: inline-block; }
    .badge-flat { background: #475569; color: #ffffff; padding: 3px 11px; border-radius: 999px; font-weight: 800; font-size: 0.85rem; display: inline-block; }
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

HORIZON_EXPLAIN = {
    "short": "重點看技術動能（45%）＋近 5 日籌碼（40%），抓 1～2 週轉折與停損紀律。",
    "swing": "重點看籌碼（30%）＋季線趨勢（30%）＋營收（25%），抓 1～3 個月波段。",
    "long": "重點看毛利、ROE 與估值安全邊際（65%），評估半年以上長抱配置價值。",
}


@st.cache_data(ttl=86400, show_spinner=False)
def cached_catalog_v2(token: str) -> list[dict[str, str]]:
    return fetch_all_tw_stocks(token)


def get_market_pe_cached() -> dict[str, dict[str, float | None]]:
    """只在成功抓到資料時快取 6 小時，避免一次連線失敗就被鎖死 6 小時。"""
    import time as _time
    cache = st.session_state.get("_market_pe_cache")
    if cache and (_time.time() - cache["ts"] < 21600) and len(cache["data"]) >= 50:
        return cache["data"]
    fresh = fetch_market_pe_snapshot()
    if len(fresh) >= 50:
        st.session_state["_market_pe_cache"] = {"ts": _time.time(), "data": fresh}
    return fresh


@st.cache_data(ttl=300, show_spinner=False)
def cached_analyze(ticker: str, token: str, _catalog: list[dict[str, str]] | None = None, _market_pe: dict | None = None) -> dict:
    return analyze_stock(ticker, token, catalog=_catalog, market_pe=_market_pe)


def apply_crosshair(fig: go.Figure) -> go.Figure:
    fig.update_layout(
        hovermode="x unified",
        spikedistance=-1,
        hoverdistance=100,
        hoverlabel=dict(
            bgcolor="rgba(15, 23, 42, 0.94)",
            bordercolor="#64748b",
            font=dict(color="#f8fafc", size=12),
        ),
    )
    fig.update_xaxes(
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        spikecolor="#94a3b8",
        spikethickness=1.2,
        spikedash="dash",
    )
    fig.update_yaxes(
        showspikes=True,
        spikemode="across",
        spikesnap="cursor",
        spikecolor="#64748b",
        spikethickness=1.0,
        spikedash="dot",
    )
    return fig


def get_default_token() -> str:
    try:
        return st.secrets.get("FINMIND_TOKEN", "")
    except Exception:
        return ""


def build_full_markdown_report(data: dict) -> str:
    m = data["meta"]
    s = data["scores"]
    f = data["fundamentals"]
    t = data["technicals"]
    c = data["chips"]
    ov = data["overall"]
    hs = data["horizons"]

    title_name = f"{m['ticker']} {m['name']}" if m["name"] != m["ticker"] else m["ticker"]
    ma60_str = f"{m['ma60']:,.2f}（乖離 {m['ma60_gap_pct']:+.2f}%）" if m.get("has_ma60", True) else "尚無完整60日季線"
    rev_str = f"{f['latest_rev_b']:,.2f} 億元（YoY {f['latest_rev_yoy']:+.1f}%）" if f["latest_rev_b"] else "暫無月營收資料"
    margin_str = f"{c['margin_bal']:,} 張" if c["margin_bal"] is not None else "N/A"
    short_str = f"{c['short_bal']:,} 張" if c["short_bal"] is not None else "N/A"

    lines = [
        f"# {title_name} 全方位個股分析報告",
        f"- **整體操作建議**：**{ov['action']}（{ov['desc']}｜總分 {ov['score']}/100）**",
        f"- **資料基準日**：{m['as_of']}（{m.get('price_source', '即時行情')}）｜**市場別**：{m['market']}",
        f"- **最新價**：{m['price']:,.2f} 元（日漲跌 {m['chg']:+.2f} / {m['chg_pct']:+.2f}%）｜**成交量**：{m['volume_lots']:,} 張",
        f"- **關鍵價位**：短線防守 `{ov['stop_loss_short']:,.2f}` ｜ 波段防守 `{ov['stop_loss_swing']:,.2f}` ｜ 季線 `{ma60_str}` ｜ 壓力目標 `{ov['target_resist']:,.2f}`",
        "",
        "## 一、短線・波段・長線買賣建議與注意事項",
    ]
    for key in ["short", "swing", "long"]:
        hd = hs[key]
        lines.append(f"### {hd['label']}：**{hd['action']}**（{hd['score']}/100）")
        lines.append(hd["summary"])
        for b in hd["bullets"]:
            lines.append(f"- {b}")
        lines.append("")

    lines.extend([
        "## 二、四大面向逐項診斷",
        f"1. **基本面（{s['fundamental']}/100）**：最新月營收 {rev_str}；毛利率 {f['gross_m'] if f['gross_m'] is not None else 'N/A'}%、營益率 {f['op_m'] if f['op_m'] is not None else 'N/A'}%、淨利率 {f['net_m'] if f['net_m'] is not None else 'N/A'}%、ROE {f['roe'] if f['roe'] is not None else 'N/A'}%；本益比 {m['pe'] or 'N/A'}x、殖利率 {f['div_yield'] if f['div_yield'] is not None else 'N/A'}%。",
        f"   - **EPS 與 PE 合理股價**：近 4 季 EPS 總和 {f.get('valuation', {}).get('ttm_eps') if f.get('valuation', {}).get('ttm_eps') is not None else 'N/A'} 元；PE 合理價 {f.get('valuation', {}).get('fair_price') or 'N/A'} 元（便宜 {f.get('valuation', {}).get('cheap_price') or 'N/A'} ～ 昂貴 {f.get('valuation', {}).get('expensive_price') or 'N/A'} 元）；{f.get('industry_pe', {}).get('industry', '同產業')}平均 PE {f.get('industry_pe', {}).get('mean') or 'N/A'}x（中位數 {f.get('industry_pe', {}).get('median') or 'N/A'}x）。",
        f"2. **技術面（{s['technical']}/100）**：RSI(14) = {t['rsi14']}（{t['rsi_desc']}）、KD(9,3,3) = ({t['k9']}/{t['d9']}，{t['kd_desc']}）、MACD 柱狀體 {t['macd_hist']:+.2f}（{t['macd_desc']}）、ATR(14) = {t['atr14']} 元、量比 {t['vol_ratio']}x（{t['vol_desc']}）。",
        f"3. **籌碼面（{s['chips']}/100）**：近 5 日外資 {c['foreign_5d']:+,} 張、投信 {c['trust_5d']:+,} 張、自營商 {c['dealer_5d']:+,} 張；融資餘額 {margin_str}、融券餘額 {short_str}。",
        f"4. **國內外消息面（{s['news']}/100）**：{data['pillar_summaries']['news']}。",
        "",
        "## 三、核心偏多依據（→ 為什麼看多）",
        *[f"- {p}" for p in data["bull_points"]],
        "",
        "## 四、核心風險與偏空警示（→ 為什麼需警戒）",
        *[f"- {p}" for p in data["bear_points"]],
        "",
        "> 免責聲明：以上量化評分與買賣參考價位係依公開市場資料自動計算，僅供研究與決策輔助，非保證獲利之投資建議，請依個人風險承受度嚴守停損紀律。",
    ])
    return "\n".join(lines)


st.title("📈 Stock helper")

with st.sidebar:
    st.subheader("⚙️ 進階設定")
    user_token = st.text_input("FinMind API Token（選填）", value=get_default_token(), type="password")
    if st.button("清除快取並重新抓取", use_container_width=True):
        st.cache_data.clear()
        st.rerun()
    st.caption("資料來源：證交所／櫃買官方即時行情、Yahoo Finance、FinMind Open API、Google News 台灣與外媒 RSS。僅供研究參考，非投資建議。")

catalog = cached_catalog_v2(user_token)
market_pe = get_market_pe_cached()

if "ticker" not in st.session_state:
    st.session_state["ticker"] = ""
if "search_candidates" not in st.session_state:
    st.session_state["search_candidates"] = []

# 全寬搜尋表單（輸入股號或中文名後直接按 Enter 即可搜尋）
with st.form("stock_search_form", border=False):
    fc1, fc2 = st.columns([4, 1])
    with fc1:
        query_input = st.text_input(
            "輸入台股代號或中文股名",
            value=st.session_state["ticker"],
            placeholder="輸入股號或中文名後按 Enter（如 2330、台積電、貝爾威勒、聯發科）",
            label_visibility="collapsed",
        ).strip()
    with fc2:
        submitted = st.form_submit_button("🔍 搜尋", type="primary", use_container_width=True)

if submitted and query_input:
    resolved_id, candidates = resolve_stock_query(query_input, catalog)
    if resolved_id:
        st.session_state["ticker"] = resolved_id
        st.session_state["search_candidates"] = []
        st.rerun()
    elif candidates:
        st.session_state["search_candidates"] = candidates
    else:
        st.warning(f"找不到符合「{query_input}」的台股，請試試完整中文簡稱或 4 碼股號。")

if st.session_state["search_candidates"]:
    st.info("找到多檔符合的個股，請點選要分析的標的：")
    cand_list = st.session_state["search_candidates"]
    cand_cols = st.columns(min(4, len(cand_list)))
    for idx, item in enumerate(cand_list[:8]):
        if cand_cols[idx % len(cand_cols)].button(f"{item['id']} {item['name']}", key=f"cand_{item['id']}", use_container_width=True):
            st.session_state["ticker"] = item["id"]
            st.session_state["search_candidates"] = []
            st.rerun()

preset_cols = st.columns(5)
presets = [("2330", "2330 台積電"), ("2454", "2454 聯發科"), ("2317", "2317 鴻海"), ("2308", "2308 台達電"), ("0050", "0050 台灣50")]
for col, (code, label) in zip(preset_cols, presets):
    if col.button(label, use_container_width=True):
        st.session_state["ticker"] = code
        st.session_state["search_candidates"] = []
        st.rerun()

active_ticker = st.session_state["ticker"]

if not active_ticker:
    st.info("👆 請在上方搜尋框輸入台股代號或中文股名後按 Enter（例如 `2330`、`台積電`、`聯發科`），或直接點選上方熱門個股按鈕開始分析。")
    st.stop()

with st.spinner(f"正在即時抓取 {active_ticker} 基本面、EPS、同業本益比、技術面、籌碼面與國內外新聞..."):
    try:
        data = cached_analyze(active_ticker, user_token, _catalog=catalog, _market_pe=market_pe)
    except Exception as exc:
        st.error(f"無法載入 {active_ticker}：{exc}")
        st.stop()

m = data["meta"]
s = data["scores"]
ov = data["overall"]

title_parts = [m["ticker"]]
if m["name"] and m["name"] != m["ticker"]:
    title_parts.append(m["name"])
en_badge = f" `{m['english_name']}`" if m.get("english_name") else ""
st.markdown(f"### {' '.join(title_parts)}{en_badge}")
st.caption(f"{m['market']}｜資料基準日：{m['as_of']}（{m.get('price_source', '即時行情')}）｜台股慣例：紅漲綠跌")

hm1, hm2, hm3, hm4 = st.columns(4)
hm1.metric("最新成交／收盤價", f"{m['price']:,.2f}", f"{m['chg']:+.2f} ({m['chg_pct']:+.2f}%)", delta_color="inverse")
hm2.metric("季線 (60MA) 乖離", f"{m['ma60_gap_pct']:+.2f}%" if m.get("has_ma60", True) else "N/A", f"季線 {m['ma60']:,.2f}" if m.get("has_ma60", True) else "未滿60日", delta_color="off")
ind_pe_top = data["fundamentals"].get("industry_pe", {})
pe_delta_txt = f"同業平均 {ind_pe_top['mean']:.1f}x" if ind_pe_top.get("mean") else (f"PBR {m['pbr']}x" if m.get("pbr") else "")
hm3.metric("本益比 (PE)", f"{m['pe']:.2f}x" if m["pe"] else "N/A", pe_delta_txt, delta_color="off")
hm4.metric("整體操作建議", ov["action"], f"綜合評分 {ov['score']} / 100", delta_color="off")

tab1, tab2, tab3, tab4, tab5, tab6 = st.tabs([
    "🎯 綜合結論",
    "📝 完整分析報告",
    "📊 基本面與估值",
    "📈 技術面趨勢",
    "🏦 籌碼與法人",
    "🌍 國內外消息",
])

# ==================== TAB 1: OVERALL BUY/SELL VERDICT + ALL 3 HORIZONS ====================
with tab1:
    # 1. 整體買賣建議大橫幅
    banner_cls = "verdict-banner-up" if ov["tone"] == "up" else ("verdict-banner-down" if ov["tone"] == "down" else "verdict-banner-flat")
    badge_cls = "badge-up" if ov["tone"] == "up" else ("badge-down" if ov["tone"] == "down" else "badge-flat")
    st.markdown(
        f"""
        <div class="{banner_cls}">
          <div style="display:flex;flex-wrap:wrap;align-items:center;gap:12px;margin-bottom:8px;">
            <span class="{badge_cls}" style="font-size:1rem;padding:4px 14px;">{ov['action']}</span>
            <span style="font-size:1.15rem;font-weight:800;color:#0f172a;">{ov['desc']}（總分 {ov['score']} / 100）</span>
          </div>
          <div style="font-size:0.9rem;color:#334155;line-height:1.55;">{ov['summary']}</div>
          <div style="margin-top:10px;font-size:0.84rem;font-weight:700;color:#1e293b;">
            參考價位｜短線防守：<code>{ov['stop_loss_short']:,.2f}</code>　｜　波段防守：<code>{ov['stop_loss_swing']:,.2f}</code>　｜　季線：<code>{m['ma60']:,.2f}</code>　｜　壓力／停利參考：<code>{ov['target_resist']:,.2f}</code>
          </div>
        </div>
        """,
        unsafe_allow_html=True,
    )

    st.write("")

    # 1.5 EPS、PE 合理股價與同產業平均本益比速覽
    val = data["fundamentals"].get("valuation", {})
    ind_pe = data["fundamentals"].get("industry_pe", {})
    q_eps_list = data["fundamentals"].get("quarterly_eps", [])
    latest_q_str = f"最新 {q_eps_list[-1]['quarter']}：{q_eps_list[-1]['eps']} 元" if q_eps_list else val.get("ttm_eps_note", "")

    st.markdown("#### 💰 EPS 獲利與本益比 (PE) 合理股價速覽")
    vc1, vc2, vc3, vc4 = st.columns(4)
    ttm_eps_v = val.get("ttm_eps")
    vc1.metric(
        "近 4 季 EPS 總和（全年）",
        f"{ttm_eps_v:,.2f} 元" if ttm_eps_v is not None else "N/A",
        latest_q_str,
        delta_color="off",
    )
    fair_p = val.get("fair_price")
    fair_delta = (
        f"便宜 {val['cheap_price']:,.1f} ～ 昂貴 {val['expensive_price']:,.1f}（{val['upside_pct']:+.1f}%）"
        if (fair_p and val.get("cheap_price") and val.get("expensive_price") and val.get("upside_pct") is not None)
        else val.get("status", "")
    )
    vc2.metric(
        f"PE 合理股價（{val.get('ref_pe_mid', 15)}x）",
        f"{fair_p:,.2f} 元" if fair_p else "不適用",
        fair_delta,
        delta_color="off",
    )
    ind_mean = ind_pe.get("mean")
    ind_delta = f"{ind_pe.get('industry', '')}（{ind_pe.get('sample_count', 0)} 檔｜中位數 {ind_pe.get('median')}x）" if ind_mean else ind_pe.get("status", "")
    vc3.metric(
        "同產業平均 PE",
        f"{ind_mean:.2f}x" if ind_mean else "N/A",
        ind_delta,
        delta_color="off",
    )
    ind_fair_p = val.get("industry_fair_price")
    vc4.metric(
        "依同業平均 PE 合理價",
        f"{ind_fair_p:,.2f} 元" if ind_fair_p else "N/A",
        ind_pe.get("status", ""),
        delta_color="off",
    )

    st.write("")

    # 2. 直接並排展開「短線・波段・長線」三週期完整建議與注意事項（不需切換）
    st.markdown("#### ⏱️ 短線・波段・長線操作建議與注意事項")
    hc_cols = st.columns(3)
    for col, key in zip(hc_cols, ["short", "swing", "long"]):
        hd = data["horizons"][key]
        h_badge = "badge-up" if hd["tone"] == "up" else ("badge-down" if hd["tone"] == "down" else "badge-flat")
        bullets_html = "".join(f"<li style='margin-bottom:5px;'>{b}</li>" for b in hd["bullets"])
        col.markdown(
            f"""
            <div class="horizon-card">
              <div style="display:flex;align-items:center;justify-content:space-between;margin-bottom:6px;">
                <span style="font-size:1rem;font-weight:800;color:#0f172a;">{hd['label']}</span>
                <span class="{h_badge}">{hd['action']}</span>
              </div>
              <div style="font-size:0.76rem;color:#64748b;margin-bottom:8px;">{HORIZON_EXPLAIN[key]}</div>
              <div style="font-size:0.85rem;font-weight:700;color:#1e3a8a;margin-bottom:6px;">評分：{hd['score']} / 100（{hd['weights']}）</div>
              <ul style="font-size:0.8rem;color:#334155;padding-left:18px;margin:0;line-height:1.5;">
                {bullets_html}
              </ul>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")

    # 3. 四大面向分數卡 + 雷達圖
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
              <div style="font-size:1.85rem;font-weight:800;color:{color};margin:2px 0;">{sc}<span style="font-size:0.85rem;color:#94a3b8;"> / 100</span></div>
              <div style="font-size:0.78rem;color:#475569;line-height:1.45;">{summary}</div>
            </div>
            """,
            unsafe_allow_html=True,
        )

    st.write("")
    b1, b2, b3 = st.columns([2, 2, 2])
    with b1:
        st.markdown("##### 🔴 核心偏多依據（→ 為什麼看多）")
        for pt in data["bull_points"]:
            st.success(pt)
    with b2:
        st.markdown("##### 🟢 核心風險與警示（→ 為什麼需警戒）")
        for pt in data["bear_points"]:
            st.warning(pt)
    with b3:
        st.markdown("##### 🧭 四大面向雷達分佈")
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
            height=260,
            margin=dict(l=25, r=25, t=15, b=15),
        )
        st.plotly_chart(radar, use_container_width=True)

    st.caption("⚠️ 免責聲明：以上量化評分與買賣參考位係依公開數據自動推算，僅供投資研究輔助，請依個人風險承受度嚴守停損紀律。")

# ==================== TAB 2: DEDICATED FULL REPORT PAGE ====================
with tab2:
    full_md = build_full_markdown_report(data)
    st.markdown(full_md)
    with st.expander("📋 點此展開純文字版（右上角可一鍵複製貼到 LINE／備忘錄）"):
        st.code(full_md, language="markdown")

# ==================== TAB 3: FUNDAMENTALS ====================
with tab3:
    f = data["fundamentals"]
    fk1, fk2, fk3, fk4 = st.columns(4)
    fk1.metric("最新月營收", f"{f['latest_rev_b']:,.2f} 億" if f["latest_rev_b"] else "N/A", f"YoY {f['latest_rev_yoy']:+.1f}%" if f["latest_rev_yoy"] is not None else "", delta_color="inverse")
    fk2.metric("毛利率", f"{f['gross_m']}%" if f["gross_m"] is not None else "N/A", f"營益率 {f['op_m']}%" if f["op_m"] is not None else "", delta_color="off")
    fk3.metric("稅後淨利率", f"{f['net_m']}%" if f["net_m"] is not None else "N/A", f"年化 ROE {f['roe']}%" if f["roe"] is not None else "", delta_color="off")
    fk4.metric("現金殖利率", f"{f['div_yield']}%" if f["div_yield"] is not None else "N/A", f"PE {m['pe']}x / PB {f['pbr'] or 'N/A'}x" if m["pe"] else "", delta_color="off")

    # 每季 EPS + 全年總和 + PE 合理股價試算區
    val_t3 = f.get("valuation", {})
    ind_t3 = f.get("industry_pe", {})
    q_eps_t3 = f.get("quarterly_eps", [])

    st.markdown("#### 💰 每季 EPS 表現與本益比 (PE) 合理股價估算")
    ec1, ec2 = st.columns([3, 2])
    with ec1:
        if q_eps_t3:
            edf = pd.DataFrame(q_eps_t3)
            eps_colors = ["#dc2626" if v >= 0 else "#16a34a" for v in edf["eps"]]
            fig_eps = go.Figure(
                go.Bar(
                    x=edf["quarter"],
                    y=edf["eps"],
                    marker_color=eps_colors,
                    text=[f"{v:.2f}" for v in edf["eps"]],
                    textposition="outside",
                    name="單季 EPS (元)",
                )
            )
            fig_eps.update_layout(
                height=310,
                xaxis=dict(type="category"),
                yaxis_title="EPS (元)",
                margin=dict(l=10, r=10, t=28, b=20),
                showlegend=False,
            )
            st.plotly_chart(apply_crosshair(fig_eps), use_container_width=True)
            if val_t3.get("ttm_eps") is not None:
                st.caption(f"📌 **{val_t3.get('ttm_eps_note', '近 4 季合計')}**：**{val_t3['ttm_eps']:,.2f} 元**")
        else:
            st.info("FinMind 暫無此檔近 8 季單季 EPS 資料（可能為 ETF 或新掛牌標的）。")

    with ec2:
        ttm_v = val_t3.get("ttm_eps")
        if ttm_v is not None and ttm_v > 0:
            ind_line = (
                f"<li><b>{ind_t3['industry']}同業平均 PE</b>：<b>{ind_t3['mean']:.2f}x</b>（中位數 {ind_t3['median']:.2f}x，共 {ind_t3['sample_count']} 檔）→ 合理價 <b>{val_t3['industry_fair_price']:,.2f} 元</b></li>"
                if (ind_t3.get("mean") and val_t3.get("industry_fair_price"))
                else f"<li><b>同業平均 PE</b>：{ind_t3.get('status', '暫無資料')}</li>"
            )
            st.markdown(
                f"""
                <div class="score-card" style="margin-bottom:12px;">
                  <div style="font-size:0.95rem;font-weight:800;color:#0f172a;margin-bottom:6px;">📐 PE 合理股價區間（{val_t3.get('status', '')}）</div>
                  <div style="font-size:0.78rem;color:#64748b;margin-bottom:8px;">基準：{val_t3.get('ref_pe_source', '')}｜全年 TTM EPS = {ttm_v:,.2f} 元</div>
                  <ul style="font-size:0.84rem;color:#1e293b;padding-left:18px;margin:0;line-height:1.65;">
                    <li><b>便宜價（{val_t3['ref_pe_low']}x）</b>：<span style="color:#16a34a;font-weight:800;">{val_t3['cheap_price']:,.2f} 元</span></li>
                    <li><b>合理價（{val_t3['ref_pe_mid']}x）</b>：<span style="color:#2563eb;font-weight:800;">{val_t3['fair_price']:,.2f} 元</span>（相對現價 {val_t3['upside_pct']:+.1f}%）</li>
                    <li><b>昂貴價（{val_t3['ref_pe_high']}x）</b>：<span style="color:#dc2626;font-weight:800;">{val_t3['expensive_price']:,.2f} 元</span></li>
                    {ind_line}
                  </ul>
                </div>
                """,
                unsafe_allow_html=True,
            )
            default_slider_pe = float(min(60.0, max(5.0, round(val_t3.get("ref_pe_mid", 15.0) * 2) / 2)))
            custom_pe = st.slider(
                "🎛️ 自訂本益比 (PE) 試算合理股價",
                min_value=5.0,
                max_value=60.0,
                value=default_slider_pe,
                step=0.5,
                key=f"custom_pe_{m['ticker']}",
            )
            custom_fair = round(ttm_v * custom_pe, 2)
            custom_diff = round((custom_fair - m["price"]) / m["price"] * 100, 1) if m["price"] > 0 else 0.0
            st.success(f"若給 **{custom_pe:.1f}x PE** × EPS `{ttm_v:,.2f}` ＝ 合理價 **{custom_fair:,.2f} 元**（距現價 `{custom_diff:+.1f}%`）")
        else:
            st.warning(val_t3.get("status", "暫無足夠 EPS 資料進行 PE 估價。"))

    fc1, fc2 = st.columns(2)
    with fc1:
        st.markdown("##### 近 12 個月營收與年增率 (YoY%)")
        if f["monthly_revenue"]:
            rdf = pd.DataFrame(f["monthly_revenue"])
            fig_rev = make_subplots(specs=[[{"secondary_y": True}]])
            fig_rev.add_trace(go.Bar(x=rdf["month"], y=rdf["rev_b"], name="營收 (億元)", marker_color="#1e3a8a"), secondary_y=False)
            fig_rev.add_trace(go.Scatter(x=rdf["month"], y=rdf["yoy"], name="YoY (%)", line=dict(color="#dc2626", width=2.5)), secondary_y=True)
            fig_rev.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10), legend=dict(orientation="h", y=1.12))
            st.plotly_chart(apply_crosshair(fig_rev), use_container_width=True)
        else:
            st.info("FinMind 暫無此檔月營收資料（新掛牌／ETF 或額度限制時會略過）。")

    with fc2:
        st.markdown("##### 本益比 (PE) 歷史走勢")
        if f["pe_history"]:
            pdf = pd.DataFrame(f["pe_history"])
            fig_pe = go.Figure(go.Scatter(x=pdf["date"], y=pdf["pe"], mode="lines", fill="tozeroy", line=dict(color="#7c3aed", width=2)))
            if ind_t3.get("mean"):
                fig_pe.add_hline(
                    y=ind_t3["mean"],
                    line_dash="dash",
                    line_color="#f59e0b",
                    line_width=1.5,
                    annotation_text=f"{ind_t3['industry']}平均 {ind_t3['mean']}x",
                    annotation_position="top left",
                )
            fig_pe.update_layout(height=340, margin=dict(l=10, r=10, t=20, b=10), yaxis_title="PE (x)")
            st.plotly_chart(apply_crosshair(fig_pe), use_container_width=True)
        else:
            st.info("暫無歷史 PE 序列資料。")

# ==================== TAB 4: 4-ROW TECHNICAL CHARTS + GUIDE ====================
with tab4:
    t = data["technicals"]
    tc1, tc2 = st.columns([2, 3])
    with tc1:
        rng = st.radio("顯示區間", ["近 3 個月", "近 6 個月", "近 1 年", "近 2 年"], index=1, horizontal=True)
    with tc2:
        overlays = st.multiselect(
            "主圖均線與通道顯示",
            ["MA5 週線", "MA10 雙週線", "MA20 月線", "MA60 季線", "MA120 半年線", "MA240 年線", "布林通道"],
            default=["MA5 週線", "MA20 月線", "MA60 季線", "MA120 半年線"],
        )

    bars_map = {"近 3 個月": 65, "近 6 個月": 130, "近 1 年": 250, "近 2 年": 500}
    tdf = t["df"].tail(bars_map[rng])

    fig_k = make_subplots(
        rows=4,
        cols=1,
        shared_xaxes=False,
        vertical_spacing=0.06,
        row_heights=[0.46, 0.14, 0.20, 0.20],
        subplot_titles=("K線與均線系統", "成交量 (張) 與 20日均量", "KD (9,3,3) 與 RSI (14)", "MACD (12,26,9)"),
    )

    fig_k.add_trace(
        go.Candlestick(
            x=tdf["date_str"], open=tdf["Open"], high=tdf["High"], low=tdf["Low"], close=tdf["Close"],
            increasing_line_color="#dc2626", decreasing_line_color="#16a34a", name="K線",
        ),
        row=1, col=1,
    )
    ma_styles = {
        "MA5 週線": ("ma5", "#ec4899", 1.3),
        "MA10 雙週線": ("ma10", "#06b6d4", 1.3),
        "MA20 月線": ("ma20", "#f59e0b", 1.7),
        "MA60 季線": ("ma60", "#2563eb", 1.9),
        "MA120 半年線": ("ma120", "#7c3aed", 1.6),
        "MA240 年線": ("ma240", "#475569", 1.6),
    }
    for label in overlays:
        if label in ma_styles:
            col_name, color, width = ma_styles[label]
            if col_name in tdf.columns and tdf[col_name].notna().any():
                fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf[col_name], name=label, line=dict(color=color, width=width)), row=1, col=1)
    if "布林通道" in overlays and "bb_upper" in tdf.columns:
        fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf["bb_upper"], name="布林上軌", line=dict(color="#94a3b8", width=1, dash="dot")), row=1, col=1)
        fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf["bb_lower"], name="布林下軌", line=dict(color="#94a3b8", width=1, dash="dot"), fill="tonexty", fillcolor="rgba(148,163,184,0.10)"), row=1, col=1)

    # 隱藏輔助軌跡：滑鼠停在主圖 K 線區時，於同一個小圖框內一併顯示當日成交量、KD、RSI、MACD 詳細數值
    sub_hover_texts = []
    for _, r in tdf.iterrows():
        vol_v = f"{r['Volume'] / 1000.0:,.0f} 張" if pd.notna(r.get("Volume")) else "N/A"
        vma_v = f"{r['vol_ma20'] / 1000.0:,.0f} 張" if ("vol_ma20" in tdf.columns and pd.notna(r.get("vol_ma20"))) else "N/A"
        k_v = f"{r['k9']:.1f}" if pd.notna(r.get("k9")) else "N/A"
        d_v = f"{r['d9']:.1f}" if pd.notna(r.get("d9")) else "N/A"
        rsi_v = f"{r['rsi14']:.1f}" if pd.notna(r.get("rsi14")) else "N/A"
        hist_v = f"{r['macd_hist']:+.2f}" if pd.notna(r.get("macd_hist")) else "N/A"
        dif_v = f"{r['dif']:.2f}" if pd.notna(r.get("dif")) else "N/A"
        sig_v = f"{r['macd_sig']:.2f}" if pd.notna(r.get("macd_sig")) else "N/A"
        sub_hover_texts.append(
            f"────────────<br>"
            f"<b>成交量</b>: {vol_v}（20日均量 {vma_v}）<br>"
            f"<b>KD</b>: K {k_v} / D {d_v} ｜ <b>RSI(14)</b>: {rsi_v}<br>"
            f"<b>MACD</b>: 柱 {hist_v}（DIF {dif_v} / 慢線 {sig_v}）"
        )
    fig_k.add_trace(
        go.Scatter(
            x=tdf["date_str"],
            y=tdf["Close"],
            mode="lines",
            line=dict(width=0, color="rgba(0,0,0,0)"),
            name="",
            showlegend=False,
            text=sub_hover_texts,
            hovertemplate="%{text}<extra></extra>",
        ),
        row=1,
        col=1,
    )

    vol_colors = ["#dc2626" if c >= o else "#16a34a" for c, o in zip(tdf["Close"], tdf["Open"])]
    fig_k.add_trace(go.Bar(x=tdf["date_str"], y=tdf["Volume"] / 1000.0, name="成交量", marker_color=vol_colors, showlegend=False), row=2, col=1)
    if "vol_ma20" in tdf.columns:
        fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf["vol_ma20"] / 1000.0, name="20日均量", line=dict(color="#f59e0b", width=1.4), showlegend=False), row=2, col=1)

    fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf["k9"], name="K(9)", line=dict(color="#dc2626", width=1.6)), row=3, col=1)
    fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf["d9"], name="D(9)", line=dict(color="#2563eb", width=1.6)), row=3, col=1)
    fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf["rsi14"], name="RSI(14)", line=dict(color="#a855f7", width=1.4, dash="dot")), row=3, col=1)
    fig_k.add_shape(type="line", xref="paper", x0=0, x1=1, yref="y3", y0=80, y1=80, line=dict(dash="dash", color="#94a3b8", width=0.8))
    fig_k.add_shape(type="line", xref="paper", x0=0, x1=1, yref="y3", y0=20, y1=20, line=dict(dash="dash", color="#94a3b8", width=0.8))

    macd_colors = ["#dc2626" if v >= 0 else "#16a34a" for v in tdf["macd_hist"]]
    fig_k.add_trace(go.Bar(x=tdf["date_str"], y=tdf["macd_hist"], name="MACD 柱", marker_color=macd_colors, showlegend=False), row=4, col=1)
    fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf["dif"], name="DIF 快線", line=dict(color="#f59e0b", width=1.5)), row=4, col=1)
    fig_k.add_trace(go.Scatter(x=tdf["date_str"], y=tdf["macd_sig"], name="MACD 慢線", line=dict(color="#0ea5e9", width=1.5)), row=4, col=1)

    # 讓四層子圖共用底部單一主 X 軸 (x4)，使垂直十字準線貫穿全圖，且懸停一次連動顯示該日 K線＋量＋KD/RSI＋MACD
    # 使用 category 類別軸可徹底避免 Plotly 將空值/K線與柱狀圖混用時把時間軸拉回 1970 年，並自動去除週末休市空白
    fig_k.update_traces(xaxis="x4")
    fig_k.update_xaxes(rangeslider_visible=False)
    fig_k.update_layout(
        height=820,
        xaxis=dict(visible=False),
        xaxis2=dict(visible=False),
        xaxis3=dict(visible=False),
        xaxis4=dict(
            type="category",
            nticks=8,
            tickangle=0,
            rangeslider=dict(visible=False),
        ),
        margin=dict(l=10, r=10, t=42, b=110),
        legend=dict(
            orientation="h",
            yanchor="top",
            y=-0.06,
            xanchor="center",
            x=0.5,
            font=dict(size=11),
        ),
    )
    st.plotly_chart(apply_crosshair(fig_k), use_container_width=True)

    tk1, tk2, tk3, tk4 = st.columns(4)
    tk1.metric("RSI (14) 強弱指標", f"{t['rsi14']}", t["rsi_desc"], delta_color="off")
    tk2.metric("KD (9,3,3) 隨機指標", f"K {t['k9']} / D {t['d9']}", t["kd_desc"], delta_color="off")
    tk3.metric("MACD 柱狀體", f"{t['macd_hist']:+.2f}", t["macd_desc"], delta_color="off")
    tk4.metric("ATR(14) / 量比", f"{t['atr14']} 元 / {t['vol_ratio']}x", f"日均震幅 {t['atr_pct']}%・{t['vol_desc']}", delta_color="off")

    for note in t["notes"]:
        st.markdown(f"- {note}")

    with st.expander("📖 技術指標白話小百科（看不懂數字點這裡）"):
        st.markdown(
            """
            - **MA5／10／20／60／120／240 均線**：分別代表 1 週、2 週、1 月、1 季、半年、1 年的平均買進成本。均線由上到下多頭排列（短均在長均之上）代表趨勢強勢；**季線 (MA60)** 通常是波段生命線。
            - **布林通道 `(20, 2)`**：以 MA20 月線為中軌，上下各加減 2 倍標準差；碰上軌常代表短線偏熱、碰下軌常代表跌深或弱勢。
            - **RSI (14) 相對強弱指標（0～100）**：衡量買盤力道。**50 以上偏多、70 以上短線過熱（留意追高風險）、30 以下超賣（留意跌深反彈）**。
            - **KD (9,3,3) 隨機指標（0～100）**：短線轉折指標。**K 線 > D 線（黃金交叉）偏多、K 線 < D 線（死亡交叉）偏弱**；80 以上為高檔過熱區、20 以下為低檔超賣區。
            - **MACD (12,26,9)**：波段動能方向。**紅柱（>0）代表多頭趨勢延續、綠柱（<0）代表空頭修正**；DIF 向上穿過慢線、柱狀體由綠翻紅常是波段轉強訊號。
            - **ATR (14) 平均真實波幅**：代表這檔股票「平均一天會上下震盪幾元」，適合用來設定合理停損距離（例如 1.5～2 倍 ATR）。
            - **量比**：今日成交量 ÷ 過去 20 日均量。**> 1.5x 代表明顯放量**、**< 0.7x 代表量縮觀望**。
            """
        )

# ==================== TAB 5: CHIPS ====================
with tab5:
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
        fig_c.update_layout(
            barmode="group",
            height=360,
            xaxis=dict(type="category", tickangle=-30),
            margin=dict(l=10, r=10, t=24, b=40),
            legend=dict(orientation="h", y=1.12),
        )
        st.plotly_chart(apply_crosshair(fig_c), use_container_width=True)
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

# ==================== TAB 6: NEWS & FORUMS ====================
with tab6:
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
    en_q = urllib.parse.quote(m["english_name"] or m["name"])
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
