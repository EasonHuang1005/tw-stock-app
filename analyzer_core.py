#!/usr/bin/env python3
# -*- coding: utf-8 -*-
"""
台股個股全方位分析核心模組 (Cloud / Streamlit 版 v2)
整合：
- 證交所 / 櫃買中心官方即時行情 API (mis.twse.com.tw)：取得今日即時／收盤價與官方中文股名
- Yahoo Finance (.TW / .TWO)：取得歷史日線，並自動銜接「興櫃轉上市／上櫃」歷史資料
- FinMind Open API：取得官方中文名稱、產業別、月營收、PE、三大法人、融資融券
- Google News RSS：台灣繁中 + 國外英文外媒新聞與多空情緒評分
"""

from __future__ import annotations

import datetime as dt
import math
import re
import urllib.parse
import xml.etree.ElementTree as ET
from typing import Any

import numpy as np
import pandas as pd
import requests
import yfinance as yf

KNOWN_STOCKS: dict[str, tuple[str, str, str]] = {
    "2330": ("台積電", "TSMC", "TSMC Taiwan Semiconductor"),
    "2454": ("聯發科", "MediaTek", "MediaTek"),
    "2317": ("鴻海", "Foxconn", "Foxconn Hon Hai"),
    "2308": ("台達電", "Delta Electronics", "Delta Electronics"),
    "2382": ("廣達", "Quanta Computer", "Quanta Computer AI server"),
    "3711": ("日月光投控", "ASE Technology", "ASE Technology Holding"),
    "2303": ("聯電", "UMC", "United Microelectronics UMC"),
    "2881": ("富邦金", "Fubon Financial", "Fubon Financial Taiwan"),
    "2882": ("國泰金", "Cathay Financial", "Cathay Financial Taiwan"),
    "2357": ("華碩", "ASUS", "ASUSTeK ASUS"),
    "3231": ("緯創", "Wistron", "Wistron AI server"),
    "6669": ("緯穎", "Wiwynn", "Wiwynn"),
    "2345": ("智邦", "Accton", "Accton Technology"),
    "3034": ("聯詠", "Novatek", "Novatek Microelectronics"),
    "2379": ("瑞昱", "Realtek", "Realtek Semiconductor"),
    "3008": ("大立光", "Largan Precision", "Largan Precision"),
    "2603": ("長榮", "Evergreen Marine", "Evergreen Marine shipping"),
    "0050": ("元大台灣50", "Yuanta Taiwan Top 50 ETF", "Taiwan stock market TAIEX"),
    "7861": ("貝爾威勒", "Bellwether Electronic", "Bellwether Electronic 7861"),
}

BULLISH_KW = [
    "新高", "大增", "調升", "上修", "看好", "買進", "強彈", "突破", "擴產", "訂單", "優於預期", "成長", "受惠", "大漲", "掛牌", "強勁",
    "surge", "beat", "upgrade", "raises target", "record", "expansion", "strong demand", "outperform", "rally", "growth", "bullish",
]
BEARISH_KW = [
    "下探", "重挫", "下修", "降評", "賣超", "縮減", "承壓", "衰退", "虧損", "警示", "低於預期", "跌破", "利空", "大跌",
    "drop", "plunge", "downgrade", "cut", "warning", "risk", "slowdown", "miss", "weak", "slump", "bearish", "tariff",
]


def _safe_float(val: Any) -> float | None:
    if val is None:
        return None
    s = str(val).strip().replace(",", "")
    if not s or s in ("-", "--", "N/A", "nan", "None"):
        return None
    try:
        v = float(s)
        return None if math.isnan(v) else v
    except Exception:
        return None


def finmind_get(dataset: str, data_id: str, start_date: str = "", token: str = "") -> pd.DataFrame:
    url = "https://api.finmindtrade.com/api/v4/data"
    params: dict[str, str] = {"dataset": dataset, "data_id": data_id}
    if start_date:
        params["start_date"] = start_date
    if token:
        params["token"] = token
    try:
        resp = requests.get(url, params=params, timeout=15)
        resp.raise_for_status()
        payload = resp.json()
        if payload.get("status") == 200 and payload.get("data"):
            return pd.DataFrame(payload["data"])
    except Exception:
        pass
    return pd.DataFrame()


def fetch_tw_official_quote(ticker: str) -> dict[str, Any]:
    """
    查詢證交所 / 櫃買中心官方即時行情 API (mis.twse.com.tw)
    可即時取得盤中／收盤最新價、今日日期與官方中文簡稱（包含剛轉上市的新股）。
    """
    url = f"https://mis.twse.com.tw/stock/api/getStockInfo.jsp?ex_ch=tse_{ticker}.tw|otc_{ticker}.tw&json=1&delay=0"
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=10)
        resp.raise_for_status()
        arr = resp.json().get("msgArray") or []
        for item in arr:
            name = (item.get("n") or "").strip()
            if not name:
                continue
            ex = (item.get("ex") or "").lower()
            market = "上市" if ex == "tse" else ("上櫃" if ex == "otc" else "台股")
            # z 為最新成交價；若盤中暫無成交則參考買賣價或昨收 y
            price = _safe_float(item.get("z"))
            prev_close = _safe_float(item.get("y"))
            open_p = _safe_float(item.get("o")) or price or prev_close
            high_p = _safe_float(item.get("h")) or price or prev_close
            low_p = _safe_float(item.get("l")) or price or prev_close
            vol_lots = _safe_float(item.get("v"))  # mis.twse 的 v 單位即為「張」
            raw_d = (item.get("d") or "").strip()  # YYYYMMDD
            date_str = f"{raw_d[:4]}-{raw_d[4:6]}-{raw_d[6:8]}" if len(raw_d) == 8 else None
            return {
                "name": name,
                "full_name": (item.get("nf") or "").strip(),
                "market": market,
                "date": date_str,
                "price": price,
                "prev_close": prev_close,
                "open": open_p,
                "high": high_p,
                "low": low_p,
                "volume_lots": int(round(vol_lots)) if vol_lots is not None else None,
            }
    except Exception:
        pass
    return {}


def fetch_finmind_stock_meta(ticker: str, token: str = "") -> dict[str, str]:
    """從 FinMind TaiwanStockInfo 取得官方中文股名、市場別與產業別。"""
    df = finmind_get("TaiwanStockInfo", ticker, "", token)
    if df.empty:
        return {}
    row = df.iloc[-1]
    t_raw = str(row.get("type") or "").lower()
    market_map = {"twse": "上市", "tpex": "上櫃", "rotc": "興櫃"}
    return {
        "name": str(row.get("stock_name") or "").strip(),
        "industry": str(row.get("industry_category") or "").strip(),
        "market": market_map.get(t_raw, ""),
    }


def _normalize_yf_df(hist: pd.DataFrame) -> pd.DataFrame:
    df = hist.copy().reset_index()
    date_col = "Date" if "Date" in df.columns else df.columns[0]
    df["date_str"] = pd.to_datetime(df[date_col]).dt.strftime("%Y-%m-%d")
    keep = ["date_str", "Open", "High", "Low", "Close", "Volume"]
    df = df[[c for c in keep if c in df.columns]].copy()
    for c in ["Open", "High", "Low", "Close", "Volume"]:
        df[c] = pd.to_numeric(df[c], errors="coerce")
    df = df.dropna(subset=["Close"]).drop_duplicates(subset=["date_str"], keep="last")
    return df.sort_values("date_str").reset_index(drop=True)


def fetch_price_history(ticker: str, official_quote: dict[str, Any]) -> tuple[str, pd.DataFrame, dict[str, Any]]:
    """
    同時檢查 .TW 與 .TWO：
    - 若剛「興櫃轉上市」，會自動將 .TWO 舊歷史與 .TW 新掛牌資料銜接，避免抓到已終止交易的舊資料。
    - 若證交所／櫃買官方即時 API 有更新日期的今日報價，直接更新／附加最新今日 K 棒。
    """
    dfs: dict[str, pd.DataFrame] = {}
    infos: dict[str, dict[str, Any]] = {}
    for suffix in (".TW", ".TWO"):
        tk = yf.Ticker(f"{ticker}{suffix}")
        try:
            h = tk.history(period="2y", auto_adjust=False)
            if h is not None and not h.empty:
                dfs[suffix] = _normalize_yf_df(h)
                try:
                    infos[suffix] = tk.info or {}
                except Exception:
                    infos[suffix] = {}
        except Exception:
            pass

    if not dfs and not official_quote.get("price"):
        raise ValueError(f"查無 {ticker} 的行情資料，請確認台股代號是否正確。")

    # 決定市場別與合併歷史（優先 .TW；若 .TW 是剛轉上市的新股，把 .TWO 較早歷史接在前面）
    if ".TW" in dfs and ".TWO" in dfs:
        tw_df = dfs[".TW"]
        two_df = dfs[".TWO"]
        tw_first = tw_df["date_str"].iloc[0]
        older = two_df[two_df["date_str"] < tw_first]
        df = pd.concat([older, tw_df], ignore_index=True).drop_duplicates(subset=["date_str"], keep="last").sort_values("date_str").reset_index(drop=True)
        market_label = "上市"
        info = infos.get(".TW") or infos.get(".TWO") or {}
    elif ".TW" in dfs:
        df = dfs[".TW"]
        market_label = "上市"
        info = infos.get(".TW") or {}
    elif ".TWO" in dfs:
        df = dfs[".TWO"]
        market_label = "上櫃"
        info = infos.get(".TWO") or {}
    else:
        df = pd.DataFrame(columns=["date_str", "Open", "High", "Low", "Close", "Volume"])
        market_label = official_quote.get("market") or "台股"
        info = {}

    if official_quote.get("market"):
        market_label = official_quote["market"]

    # 用官方即時／收盤報價補齊或覆蓋今日最新一根 K 棒（解決 Yahoo 盤中與盤後延遲）
    oq_date = official_quote.get("date")
    oq_price = official_quote.get("price")
    if oq_date and oq_price is not None:
        oq_row = {
            "date_str": oq_date,
            "Open": official_quote.get("open") or oq_price,
            "High": official_quote.get("high") or oq_price,
            "Low": official_quote.get("low") or oq_price,
            "Close": oq_price,
            "Volume": (official_quote.get("volume_lots") or 0) * 1000.0,
        }
        if df.empty or oq_date > df["date_str"].iloc[-1]:
            df = pd.concat([df, pd.DataFrame([oq_row])], ignore_index=True)
        elif oq_date == df["date_str"].iloc[-1]:
            for k, v in oq_row.items():
                df.loc[df.index[-1], k] = v

    return market_label, df.sort_values("date_str").reset_index(drop=True), info


def compute_technicals(df_in: pd.DataFrame, official_quote: dict[str, Any]) -> dict[str, Any]:
    df = df_in.copy()
    close = df["Close"].astype(float)
    high = df["High"].astype(float)
    low = df["Low"].astype(float)
    vol = df["Volume"].astype(float)

    df["ma5"] = close.rolling(5).mean()
    df["ma20"] = close.rolling(20).mean()
    df["ma60"] = close.rolling(60).mean()
    df["ma120"] = close.rolling(120).mean()
    df["vol_ma20"] = vol.rolling(20).mean()

    delta = close.diff()
    gain = delta.clip(lower=0).rolling(14).mean()
    loss = (-delta.clip(upper=0)).rolling(14).mean()
    rs = gain / loss.replace(0, np.nan)
    df["rsi14"] = 100 - (100 / (1 + rs))

    low9 = low.rolling(9).min()
    high9 = high.rolling(9).max()
    rsv = (close - low9) / (high9 - low9).replace(0, np.nan) * 100
    k_vals, d_vals = [], []
    k_prev, d_prev = 50.0, 50.0
    for val in rsv.fillna(50.0):
        k_prev = (2 / 3) * k_prev + (1 / 3) * val
        d_prev = (2 / 3) * d_prev + (1 / 3) * k_prev
        k_vals.append(k_prev)
        d_vals.append(d_prev)
    df["k9"] = k_vals
    df["d9"] = d_vals

    ema12 = close.ewm(span=12, adjust=False).mean()
    ema26 = close.ewm(span=26, adjust=False).mean()
    df["dif"] = ema12 - ema26
    df["macd_sig"] = df["dif"].ewm(span=9, adjust=False).mean()
    df["macd_hist"] = df["dif"] - df["macd_sig"]

    tr = pd.concat([
        high - low,
        (high - close.shift(1)).abs(),
        (low - close.shift(1)).abs(),
    ], axis=1).max(axis=1)
    df["atr14"] = tr.rolling(14).mean()

    latest = df.iloc[-1]
    prev = df.iloc[-2] if len(df) >= 2 else latest
    price = float(latest["Close"])

    # 若官方報價有提供今日參考昨收 (y)（例如新掛牌首日承銷參考價），優先用官方昨收算日漲跌
    if official_quote.get("date") == latest["date_str"] and official_quote.get("prev_close"):
        prev_close = float(official_quote["prev_close"])
    else:
        prev_close = float(prev["Close"])

    chg = price - prev_close
    chg_pct = (chg / prev_close * 100) if prev_close else 0.0

    ma20 = float(latest["ma20"]) if pd.notna(latest["ma20"]) else price
    ma60 = float(latest["ma60"]) if pd.notna(latest["ma60"]) else None
    rsi14 = float(latest["rsi14"]) if pd.notna(latest["rsi14"]) else 50.0
    k9 = float(latest["k9"])
    d9 = float(latest["d9"])
    macd_hist = float(latest["macd_hist"])
    atr14 = float(latest["atr14"]) if pd.notna(latest["atr14"]) else 0.0
    vol_ratio = float(latest["Volume"] / latest["vol_ma20"]) if pd.notna(latest["vol_ma20"]) and latest["vol_ma20"] > 0 else 1.0
    ma60_gap = (price - ma60) / ma60 * 100 if ma60 else 0.0

    recent_60 = df.tail(min(60, len(df)))
    support = float(recent_60["Low"].min())
    resist = float(recent_60["High"].max())

    score = 50
    score += 10 if price > ma20 else -10
    if ma60 is not None:
        score += 12 if price > ma60 else -12
        score += 8 if ma20 > ma60 else -6
    score += 6 if k9 > d9 else -5
    score += 8 if macd_hist > 0 else -6
    if 45 <= rsi14 <= 70:
        score += 6
    elif rsi14 > 78:
        score -= 4
    elif rsi14 < 30:
        score += 2
    score = int(max(10, min(95, round(score))))

    ma60_text = f"季線（{ma60:,.2f}）{'之上' if price >= ma60 else '之下'}（季線乖離 {ma60_gap:+.2f}%）" if ma60 else "尚無完整 60 日季線資料"
    notes = [
        f"最新價 {price:,.2f} 元（日漲跌 {chg:+.2f} / {chg_pct:+.2f}%），位於月線（{ma20:,.2f}）{'之上' if price >= ma20 else '之下'}、{ma60_text}。",
        f"動能指標：RSI(14) = {rsi14:.1f}、KD(9,3,3) = ({k9:.1f} / {d9:.1f}) {'黃金交叉偏多' if k9 > d9 else '死叉整理'}、MACD 柱狀體 {macd_hist:+.2f}。",
        f"波動與量能：ATR(14) = {atr14:.2f} 元（單日波動約 {atr14 / price * 100 if price else 0:.1f}%），成交量為 20 日均量 {vol_ratio:.2f} 倍；近 60 日區間 {support:,.2f} ～ {resist:,.2f} 元。",
    ]

    return {
        "score": score,
        "price": round(price, 2),
        "chg": round(chg, 2),
        "chg_pct": round(chg_pct, 2),
        "volume_lots": int(round(float(latest["Volume"]) / 1000.0)),
        "ma20": round(ma20, 2),
        "ma60": round(ma60, 2) if ma60 is not None else round(ma20, 2),
        "has_ma60": ma60 is not None,
        "ma60_gap_pct": round(ma60_gap, 2),
        "rsi14": round(rsi14, 1),
        "k9": round(k9, 1),
        "d9": round(d9, 1),
        "macd_hist": round(macd_hist, 2),
        "atr14": round(atr14, 2),
        "vol_ratio": round(vol_ratio, 2),
        "support": round(support, 2),
        "resist": round(resist, 2),
        "as_of": str(latest["date_str"]),
        "notes": notes,
        "df": df,
    }


def score_sentiment(text: str) -> str:
    low = text.lower()
    b = sum(1 for w in BULLISH_KW if w in low)
    s = sum(1 for w in BEARISH_KW if w in low)
    if b > s:
        return "bullish"
    if s > b:
        return "bearish"
    return "neutral"


def fetch_google_news_rss(query: str, region: str, limit: int = 8) -> list[dict[str, Any]]:
    if region == "global":
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=en-US&gl=US&ceid=US:en"
    else:
        url = f"https://news.google.com/rss/search?q={urllib.parse.quote(query)}&hl=zh-TW&gl=TW&ceid=TW:zh-Hant"

    items: list[dict[str, Any]] = []
    try:
        resp = requests.get(url, headers={"User-Agent": "Mozilla/5.0"}, timeout=12)
        resp.raise_for_status()
        root = ET.fromstring(resp.text)
        for item in root.findall(".//item")[:limit]:
            title = (item.findtext("title") or "").strip()
            link = (item.findtext("link") or "").strip()
            pub = (item.findtext("pubDate") or "").strip()
            source_el = item.find("source")
            source = source_el.text.strip() if source_el is not None and source_el.text else ("Global News" if region == "global" else "台灣財經")
            date_str = pub[:16]
            try:
                parsed_dt = dt.datetime.strptime(pub[:25], "%a, %d %b %Y %H:%M:%S")
                date_str = parsed_dt.strftime("%Y-%m-%d")
            except Exception:
                pass
            items.append({
                "title": title,
                "source": source,
                "date": date_str,
                "region": region,
                "sentiment": score_sentiment(title),
                "url": link,
            })
    except Exception:
        pass
    return items


def analyze_stock(ticker: str, finmind_token: str = "") -> dict[str, Any]:
    ticker = re.sub(r"\.(TW|TWO)$", "", ticker.strip().upper())
    today = dt.date.today()
    start_1y = (today - dt.timedelta(days=400)).strftime("%Y-%m-%d")
    start_2y = (today - dt.timedelta(days=760)).strftime("%Y-%m-%d")
    start_3m = (today - dt.timedelta(days=90)).strftime("%Y-%m-%d")

    # 1. 先抓官方即時報價與 FinMind 基本資料（確保中文股名、市場別、今日即時價正確）
    official_quote = fetch_tw_official_quote(ticker)
    fm_meta = fetch_finmind_stock_meta(ticker, finmind_token)
    market_label, hist_df, info = fetch_price_history(ticker, official_quote)
    tech = compute_technicals(hist_df, official_quote)

    known = KNOWN_STOCKS.get(ticker)
    zh_name = (
        (known[0] if known else "")
        or official_quote.get("name")
        or fm_meta.get("name")
        or info.get("shortName")
        or ticker
    )
    en_name = (
        (known[1] if known else "")
        or info.get("longName")
        or info.get("shortName")
        or ""
    )
    if en_name.strip().upper() in (ticker, zh_name.upper(), f"{ticker}.TW", f"{ticker}.TWO"):
        en_name = ""
    en_query = (known[2] if known else "") or en_name or f"{zh_name} Taiwan stock"
    sector = fm_meta.get("industry") or info.get("sector") or info.get("industry") or "台股個股"
    if not official_quote.get("market") and fm_meta.get("market"):
        market_label = fm_meta["market"]

    # 2. Fundamentals & Valuation
    rev_df = finmind_get("TaiwanStockMonthRevenue", ticker, start_2y, finmind_token)
    per_df = finmind_get("TaiwanStockPER", ticker, start_1y, finmind_token)

    monthly_revenue = []
    latest_rev_yoy = None
    latest_rev_b = None
    if not rev_df.empty and "revenue" in rev_df.columns:
        rev_df = rev_df.sort_values(["revenue_year", "revenue_month"])
        lookup = {
            (int(r["revenue_year"]), int(r["revenue_month"])): float(r["revenue"])
            for _, r in rev_df.iterrows()
        }
        for _, r in rev_df.tail(12).iterrows():
            y, m = int(r["revenue_year"]), int(r["revenue_month"])
            cur_v = float(r["revenue"])
            prev_v = lookup.get((y - 1, m))
            yoy = round((cur_v - prev_v) / prev_v * 100, 1) if prev_v and prev_v > 0 else 0.0
            monthly_revenue.append({"month": f"{y}/{m:02d}", "rev_b": round(cur_v / 1e8, 2), "yoy": yoy})
        if monthly_revenue:
            latest_rev_b = monthly_revenue[-1]["rev_b"]
            latest_rev_yoy = monthly_revenue[-1]["yoy"]

    pe_val = info.get("trailingPE") or info.get("forwardPE")
    pe_history = []
    if not per_df.empty and "PER" in per_df.columns:
        per_df = per_df.sort_values("date")
        if pe_val is None and pd.notna(per_df.iloc[-1]["PER"]) and float(per_df.iloc[-1]["PER"]) > 0:
            pe_val = float(per_df.iloc[-1]["PER"])
        for _, r in per_df.tail(180).iterrows():
            if pd.notna(r["PER"]) and not math.isnan(float(r["PER"])):
                pe_history.append({"date": str(r["date"]), "pe": round(float(r["PER"]), 2)})

    gross_m = info.get("grossMargins")
    op_m = info.get("operatingMargins")
    net_m = info.get("profitMargins")
    roe = info.get("returnOnEquity")
    div_yield = info.get("dividendYield")
    mcap = info.get("marketCap")

    f_score = 55
    if latest_rev_yoy is not None:
        if latest_rev_yoy >= 20:
            f_score += 18
        elif latest_rev_yoy >= 5:
            f_score += 10
        elif latest_rev_yoy < -10:
            f_score -= 15
    if gross_m is not None:
        if gross_m >= 0.40:
            f_score += 10
        elif gross_m >= 0.25:
            f_score += 5
    if roe is not None:
        if roe >= 0.15:
            f_score += 10
        elif roe < 0.05:
            f_score -= 8
    if pe_val is not None:
        if 8 <= pe_val <= 22:
            f_score += 7
        elif pe_val > 40:
            f_score -= 10
    f_score = int(max(15, min(96, round(f_score))))

    # 3. Chips
    inst_df = finmind_get("TaiwanStockInstitutionalInvestorsBuySell", ticker, start_3m, finmind_token)
    margin_df = finmind_get("TaiwanStockMarginPurchaseShortSale", ticker, start_3m, finmind_token)

    daily_flows = []
    foreign_5d, trust_5d, dealer_5d = 0, 0, 0
    if not inst_df.empty:
        inst_df["net"] = (inst_df["buy"].astype(float) - inst_df["sell"].astype(float)) / 1000.0
        piv = inst_df.pivot_table(index="date", columns="name", values="net", aggfunc="sum").fillna(0).sort_index()
        f_col = [c for c in piv.columns if "Foreign" in c]
        t_col = [c for c in piv.columns if "Investment_Trust" in c]
        d_col = [c for c in piv.columns if "Dealer" in c]
        for date_idx, row in piv.tail(20).iterrows():
            f_net = int(round(sum(row[c] for c in f_col))) if f_col else 0
            t_net = int(round(sum(row[c] for c in t_col))) if t_col else 0
            d_net = int(round(sum(row[c] for c in d_col))) if d_col else 0
            daily_flows.append({"date": str(date_idx)[5:], "foreign": f_net, "trust": t_net, "dealer": d_net})
        foreign_5d = sum(x["foreign"] for x in daily_flows[-5:])
        trust_5d = sum(x["trust"] for x in daily_flows[-5:])
        dealer_5d = sum(x["dealer"] for x in daily_flows[-5:])

    margin_bal, short_bal = None, None
    if not margin_df.empty:
        m_last = margin_df.sort_values("date").iloc[-1]
        margin_bal = int(round(float(m_last.get("MarginPurchaseTodayBalance", 0))))
        short_bal = int(round(float(m_last.get("ShortSaleTodayBalance", 0))))

    c_score = 50
    c_score += 18 if foreign_5d > 0 else (-15 if foreign_5d < 0 else 0)
    c_score += 15 if trust_5d > 0 else (-10 if trust_5d < 0 else 0)
    c_score = int(max(15, min(95, round(c_score))))

    # 4. News (Taiwan + Global)
    tw_news = fetch_google_news_rss(f"{ticker} {zh_name} 股價 營收", "taiwan", limit=8)
    gl_news = fetch_google_news_rss(f"{en_query} stock OR earnings OR AI OR Taiwan", "global", limit=8)
    all_news = gl_news + tw_news

    bull_n = sum(1 for n in all_news if n["sentiment"] == "bullish")
    bear_n = sum(1 for n in all_news if n["sentiment"] == "bearish")
    n_score = int(max(20, min(92, round(55 + (bull_n - bear_n) * 6))))

    def make_rating(sc: int) -> tuple[str, str]:
        if sc >= 72:
            return "強勢偏多｜順勢操作", "up"
        if sc >= 58:
            return "中性偏多｜逢回觀察", "up"
        if sc >= 45:
            return "中性觀望｜等待方向", "flat"
        return "偏空警戒｜嚴控風險", "down"

    short_sc = int(round(tech["score"] * 0.45 + c_score * 0.40 + n_score * 0.15))
    swing_sc = int(round(c_score * 0.30 + tech["score"] * 0.30 + f_score * 0.25 + n_score * 0.15))
    long_sc = int(round(f_score * 0.65 + c_score * 0.20 + n_score * 0.15))

    sr, st = make_rating(short_sc)
    wr, wt = make_rating(swing_sc)
    lr, lt = make_rating(long_sc)

    bull_pts, bear_pts = [], []
    if latest_rev_yoy is not None:
        if latest_rev_yoy > 0:
            bull_pts.append(f"最新單月營收 {latest_rev_b:,.2f} 億元，年增 +{latest_rev_yoy:.1f}%，營收動能強勁。")
        else:
            bear_pts.append(f"最新單月營收年增率為 {latest_rev_yoy:.1f}%，成長動能趨緩。")
    if gross_m is not None:
        (bull_pts if gross_m >= 0.25 else bear_pts).append(f"毛利率 {gross_m * 100:.1f}%、營益率 {(op_m or 0) * 100:.1f}%。")
    if tech["has_ma60"]:
        if tech["ma60_gap_pct"] >= 0:
            bull_pts.append(f"股價位於季線之上（季線乖離 {tech['ma60_gap_pct']:+.2f}%），中期趨勢偏多。")
        else:
            bear_pts.append(f"股價低於季線（季線乖離 {tech['ma60_gap_pct']:+.2f}%），上方仍有均線反壓。")
    if foreign_5d + trust_5d > 0:
        bull_pts.append(f"近 5 日外資（{foreign_5d:+,} 張）與投信（{trust_5d:+,} 張）合計買超，籌碼具支撐。")
    elif foreign_5d + trust_5d < 0:
        bear_pts.append(f"近 5 日外資（{foreign_5d:+,} 張）與投信（{trust_5d:+,} 張）合計賣超，短線籌碼偏弱。")
    if bull_n >= bear_n and all_news:
        bull_pts.append(f"近期國內外消息面偏多（偏多 {bull_n} 則 vs. 偏空 {bear_n} 則）。")
    elif bear_n > bull_n:
        bear_pts.append(f"近期國內外消息面雜音偏多（偏空 {bear_n} 則 vs. 偏多 {bull_n} 則）。")

    if not bull_pts:
        bull_pts.append("目前尚無顯著量化偏多訊號，建議搭配籌碼與法說會追蹤。")
    if not bear_pts:
        bear_pts.append("目前主要指標未見明顯異常，仍須留意大盤波動與停損紀律。")

    return {
        "meta": {
            "ticker": ticker,
            "name": zh_name,
            "english_name": en_name,
            "en_query": en_query,
            "market": f"{market_label}・{sector}",
            "as_of": tech["as_of"],
            "price_source": "證交所／櫃買官方即時行情" if official_quote.get("price") else "Yahoo Finance 收盤行情",
            "price": tech["price"],
            "chg": tech["chg"],
            "chg_pct": tech["chg_pct"],
            "volume_lots": tech["volume_lots"],
            "market_cap_b": round(mcap / 1e8, 1) if mcap else None,
            "pe": round(float(pe_val), 2) if pe_val else None,
            "ma60": tech["ma60"],
            "has_ma60": tech["has_ma60"],
            "ma60_gap_pct": tech["ma60_gap_pct"],
            "support": tech["support"],
            "resist": tech["resist"],
        },
        "scores": {
            "fundamental": f_score,
            "technical": tech["score"],
            "chips": c_score,
            "news": n_score,
        },
        "pillar_summaries": {
            "fundamental": f"月營收 YoY {f'{latest_rev_yoy:+.1f}%' if latest_rev_yoy is not None else 'N/A'}｜毛利率 {f'{gross_m*100:.1f}%' if gross_m else 'N/A'}｜PE {f'{pe_val:.1f}x' if pe_val else 'N/A'}",
            "technical": f"季線乖離 {tech['ma60_gap_pct']:+.2f}%｜RSI {tech['rsi14']}｜KD ({tech['k9']}/{tech['d9']})",
            "chips": f"近5日外資 {foreign_5d:+,} 張｜投信 {trust_5d:+,} 張｜自營 {dealer_5d:+,} 張",
            "news": f"國外 {len(gl_news)} 則・台灣 {len(tw_news)} 則｜偏多 {bull_n} / 偏空 {bear_n}",
        },
        "horizons": {
            "short": {
                "label": "短線 (1–10日)",
                "weights": "技術 45%・籌碼 40%・消息 15%",
                "score": short_sc,
                "rating": sr,
                "tone": st,
                "summary": f"短線綜合評分 {short_sc}/100。技術面（{tech['score']}）與近 5 日法人動向（{c_score}）主導短線節奏，防守位參考 {tech['support']:,.2f}、壓力參考 {tech['resist']:,.2f}。",
                "bullets": [
                    f"關鍵支撐：近 60 日低點 {tech['support']:,.2f} 元；跌破宜嚴守紀律。",
                    f"上方壓力：季線 {tech['ma60']:,.2f} 元與前高 {tech['resist']:,.2f} 元。",
                    f"籌碼觀察：追蹤外資（{foreign_5d:+,} 張）與投信（{trust_5d:+,} 張）是否轉向同步。",
                ],
            },
            "swing": {
                "label": "波段 (1–3月)",
                "weights": "籌碼 30%・技術 30%・基本 25%・消息 15%",
                "score": swing_sc,
                "rating": wr,
                "tone": wt,
                "summary": f"波段綜合評分 {swing_sc}/100。整合基本面（{f_score}）、季線位階（{tech['ma60_gap_pct']:+.2f}%）與法人籌碼，適合依趨勢分批進出。",
                "bullets": [
                    f"趨勢依據：站穩季線 {tech['ma60']:,.2f} 上方有利波段延續；季線下宜控管部位。",
                    "基本面追蹤：每月 10 日前檢視單月營收 YoY 是否維持成長動能。",
                    "國際連動：留意國外新聞與美股同業財報對台股估值影響。",
                ],
            },
            "long": {
                "label": "長線 (6月+)",
                "weights": "基本 65%・籌碼 20%・消息 15%",
                "score": long_sc,
                "rating": lr,
                "tone": lt,
                "summary": f"長線綜合評分 {long_sc}/100。以毛利率、ROE、營收成長與目前本益比（{f'{pe_val:.2f}x' if pe_val else 'N/A'}）為核心配置評估。",
                "bullets": [
                    f"獲利品質：毛利率 {f'{gross_m*100:.1f}%' if gross_m else 'N/A'}、ROE {f'{roe*100:.1f}%' if roe else 'N/A'}。",
                    f"估值與息收：PE {f'{pe_val:.2f}x' if pe_val else 'N/A'}、殖利率 {f'{div_yield*100:.2f}%' if div_yield else 'N/A'}。",
                    "長線紀律：每季財報確認毛利率與產業護城河是否維持原投資假設。",
                ],
            },
        },
        "bull_points": bull_pts,
        "bear_points": bear_pts,
        "fundamentals": {
            "latest_rev_b": latest_rev_b,
            "latest_rev_yoy": latest_rev_yoy,
            "gross_m": round(gross_m * 100, 1) if gross_m is not None else None,
            "op_m": round(op_m * 100, 1) if op_m is not None else None,
            "net_m": round(net_m * 100, 1) if net_m is not None else None,
            "roe": round(roe * 100, 1) if roe is not None else None,
            "div_yield": round(div_yield * 100, 2) if div_yield is not None else None,
            "monthly_revenue": monthly_revenue,
            "pe_history": pe_history,
        },
        "technicals": tech,
        "chips": {
            "foreign_5d": foreign_5d,
            "trust_5d": trust_5d,
            "dealer_5d": dealer_5d,
            "margin_bal": margin_bal,
            "short_bal": short_bal,
            "daily_flows": daily_flows,
        },
        "news": all_news,
    }
