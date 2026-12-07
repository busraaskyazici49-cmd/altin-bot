import os
import json
import requests
import yfinance as yf
import pandas as pd
import numpy as np
from datetime import datetime
import pytz

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
GEMINI_API_KEY = os.environ.get("GEMINI_API_KEY")
TWELVE_DATA_KEY = os.environ.get("TWELVE_DATA_KEY")

MAX_SL_DOLLAR = 10.0
STATE_FILE = "last_signal.json"
TR_TZ = pytz.timezone("Europe/Istanbul")

def send_telegram(message):
    base = "https://api." + "telegram." + "org/bot"
    url = f"{base}{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "Markdown"}
    requests.post(url, json=payload, timeout=15)

def load_last_signal():
    if os.path.exists(STATE_FILE):
        try:
            with open(STATE_FILE, "r") as f:
                return json.load(f).get("last_candle")
        except Exception:
            return None
    return None

def save_last_signal(candle_str):
    with open(STATE_FILE, "w") as f:
        json.dump({"last_candle": candle_str, "updated_at": str(datetime.now(TR_TZ))}, f)

def calculate_indicators(df):
    df["EMA20"] = df["Close"].ewm(span=20, adjust=False).mean()
    df["EMA50"] = df["Close"].ewm(span=50, adjust=False).mean()

    delta = df["Close"].diff()
    gain = (delta.where(delta > 0, 0)).rolling(window=14).mean()
    loss = (-delta.where(delta < 0, 0)).rolling(window=14).mean()
    rs = gain / loss
    df["RSI"] = 100 - (100 / (1 + rs))

    high = df["High"]
    low = df["Low"]
    close = df["Close"]
    plus_dm = high.diff()
    minus_dm = low.diff().abs()
    plus_dm[plus_dm < 0] = 0
    minus_dm[low.diff() > 0] = 0

    tr1 = high - low
    tr2 = (high - close.shift()).abs()
    tr3 = (low - close.shift()).abs()
    tr = pd.concat([tr1, tr2, tr3], axis=1).max(axis=1)
    df["ATR"] = tr.rolling(14).mean()

    plus_di = 100 * (plus_dm.rolling(14).mean() / df["ATR"])
    minus_di = 100 * (minus_dm.rolling(14).mean() / df["ATR"])
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    df["ADX"] = dx.rolling(14).mean()

    df["Body"] = (df["Close"] - df["Open"]).abs()
    df["AvgBody"] = df["Body"].rolling(10).mean()
    return df

def get_spot_xau(interval="15min", outputsize=100):
    if TWELVE_DATA_KEY:
        try:
            td_base = "https://api." + "twelvedata." + "com/time_series"
            url = f"{td_base}?symbol=XAU/USD&interval={interval}&outputsize={outputsize}&apikey={TWELVE_DATA_KEY}"
            r = requests.get(url, timeout=15).json()
            if "values" in r:
                df = pd.DataFrame(r["values"])
                df = df.iloc[::-1].reset_index(drop=True)
                for col in ["open", "high", "low", "close"]:
                    df[col.capitalize()] = df[col].astype(float)
                df.index = pd.to_datetime(df["datetime"])
                return df[["Open", "High", "Low", "Close"]], "SPOT"
        except Exception as e:
            print("TwelveData hatasi:", e)

    yf_int = "15m" if interval == "15min" else "1h"
    df = yf.download("GC=F", period="10d", interval=yf_int, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df, "VADELI"

def ask_gemini_coach(summary_text):
    if not GEMINI_API_KEY:
        return True, "AI anahtari girilmedi, teknik kurallar onayladi."
    gem_base = "https://generativelanguage." + "googleapis." + "com/v1beta/models/gemini-3.5-flash:generateContent"
    url = f"{gem_base}?key={GEMINI_API_KEY}"
    prompt = (
        "Sen profesyonel bir XAU/USD (Altin) kurumsal day trader kocusun. "
        "Asagidaki 1H Ana Trend, 15M EMA20 Pullback, ADX Momentum, RSI, Mum Govde Gucu ve DXY korelasyon verilerini analiz et. "
        "Kurulum temiz, likidite tuzagindan uzak ve 1:2 R:R icin uygunsa ilk kelime olarak ONAY, "
        "riskli veya zayif gorunuyorsa RED yaz ve en fazla 2 kisa cumleyle Turkce gerekcesini acikla:\n\n"
        + summary_text
    )
    try:
        resp = requests.post(
            url,
            json={"contents": [{"parts": [{"text": prompt}]}]},
            timeout=25
        )
        data = resp.json()
        if "candidates" not in data:
            return True, "Gemini yanit gecikmesi, V3 Sniper kurallariyla onaylandi."
        reply = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        return reply.upper().startswith("ONAY"), reply
    except Exception:
        return True, "Gemini baglanti gecikmesi, V3 Sniper kurallariyla onaylandi."

def analyze_market():
    now = datetime.now(TR_TZ)
    if now.weekday() >= 5:
        print("Hafta sonu, piyasa kapali.")
        return

    t = now.hour * 60 + now.minute
    if not (540 <= t <= 1410):
        print(f"Gece kapali saat ({now.strftime('%H:%M')}), atlaniyor.")
        return

    xau_15m, source_type = get_spot_xau("15min", 100)
    xau_1h, _ = get_spot_xau("1h", 100)
    dxy_15m = yf.download("DX-Y.NYB", period="5d", interval="15m", progress=False)
    dxy_1h = yf.download("DX-Y.NYB", period="10d", interval="1h", progress=False)

    if xau_15m.empty or xau_1h.empty or dxy_15m.empty or len(xau_15m) < 55:
        print("Yeterli mum verisi alinamadi.")
        return

    if isinstance(dxy_15m.columns, pd.MultiIndex):
        dxy_15m.columns = dxy_15m.columns.get_level_values(0)
    if isinstance(dxy_1h.columns, pd.MultiIndex):
        dxy_1h.columns = dxy_1h.columns.get_level_values(0)

    xau_1h = calculate_indicators(xau_1h)
    xau_15m = calculate_indicators(xau_15m)
    dxy_15m["EMA20"] = dxy_15m["Close"].ewm(span=20, adjust=False).mean()
    dxy_1h["EMA20"] = dxy_1h["Close"].ewm(span=20, adjust=False).mean()

    h1_ema20 = float(xau_1h["EMA20"].iloc[-2])
    h1_ema20_prev = float(xau_1h["EMA20"].iloc[-3])
    h1_ema50 = float(xau_1h["EMA50"].iloc[-2])
    h1_bull = h1_ema20 > h1_ema50 and h1_ema20 > h1_ema20_prev
    h1_bear = h1_ema20 < h1_ema50 and h1_ema20 < h1_ema20_prev
    h1_trend = "Yukselis" if h1_bull else ("Dusus" if h1_bear else "Yatay/Donus")

    curr = xau_15m.iloc[-2]
    prev = xau_15m.iloc[-3]
    live_price = float(xau_15m["Close"].iloc[-1])
    candle_time = str(xau_15m.index[-2])

    price = float(curr["Close"])
    low = float(curr["Low"])
    high = float(curr["High"])
    open_p = float(curr["Open"])
    ema20 = float(curr["EMA20"])
    ema20_prev = float(prev["EMA20"])
    ema50 = float(curr["EMA50"])
    adx_val = float(curr["ADX"]) if not np.isnan(curr["ADX"]) else 20.0
    atr_val = float(curr["ATR"]) if not np.isnan(curr["ATR"]) else 4.0
    rsi_val = float(curr["RSI"]) if not np.isnan(curr["RSI"]) else 50.0
    body_val = float(curr["Body"])
    avg_body = float(curr["AvgBody"]) if not np.isnan(curr["AvgBody"]) else body_val

    dxy_price = float(dxy_15m["Close"].iloc[-2])
    dxy_ema20 = float(dxy_15m["EMA20"].iloc[-2])
    dxy_1h_weak = float(dxy_1h["Close"].iloc[-2]) <= float(dxy_1h["EMA20"].iloc[-2])
    dxy_1h_strong = float(dxy_1h["Close"].iloc[-2]) >= float(dxy_1h["EMA20"].iloc[-2])

    c_range = high - low
    lower_wick = min(open_p, price) - low
    upper_wick = high - max(open_p, price)
    bull_rej = c_range > 0 and (lower_wick >= c_range * 0.25 or price > float(prev["High"])) and body_val >= avg_body * 0.8
    bear_rej = c_range > 0 and (upper_wick >= c_range * 0.25 or price < float(prev["Low"])) and body_val >= avg_body * 0.8

    signal_sent = False

    if load_last_signal() != candle_time and adx_val >= 22:
        if h1_bull and ema20 > ema50 and ema20 > ema20_prev and low <= ema20 * 1.0012 and price > ema20 and price > open_p and bull_rej and (42 <= rsi_val <= 66) and dxy_price <= dxy_ema20 and dxy_1h_weak:
            sl = round(low - max(1.8, atr_val * 0.5), 2)
            risk = round(price - sl, 2)
            if 3.0 <= risk <= MAX_SL_DOLLAR:
                be = round(price + risk, 2)
                tp = round(price + (risk * 2.0), 2)
                summary = (
                    f"V3 SNIPER | Yon: LONG | 1H Trend: {h1_trend} | Kapanis: {price:.2f} | Canli: {live_price:.2f} | "
                    f"ADX: {adx_val:.1f} | RSI: {rsi_val:.1f} | SL: {sl} (Risk: {risk}$) | BE(1:1): {be} | TP(1:2): {tp} | DXY: {dxy_price:.3f}"
                )
                approved, ai_note = ask_gemini_coach(summary)
                if approved:
                    msg = (
                        f"🏆 *SNIPER V3 XAU/USD LONG (1H + 15M)*\n"
                        f"• *Giris:* `{price:.2f}` (Canli: `{live_price:.2f}`)\n"
                        f"• *Stop-Loss (SL):* `{sl}` (Risk: `{risk}$` / 0.01 lot)\n"
                        f"• *Basabas (BE 1:1):* `{be}` (Burada stopu girise cek)\n"
                        f"• *Hedef (TP 1:2):* `{tp}` (+`{round(risk*2, 2)}$`)\n"
                        f"• *ADX:* `{adx_val:.1f}` | *RSI:* `{rsi_val:.0f}` | *DXY:* `{dxy_price:.3f}`\n"
                        f"• *Gemini Koc:* {ai_note}"
                    )
                    send_telegram(msg)
                    save_last_signal(candle_time)
                    signal_sent = True

        elif h1_bear and ema20 < ema50 and ema20 < ema20_prev and high >= ema20 * 0.9988 and price < ema20 and price < open_p and bear_rej and (34 <= rsi_val <= 58) and dxy_price >= dxy_ema20 and dxy_1h_strong:
            sl = round(high + max(1.8, atr_val * 0.5), 2)
            risk = round(sl - price, 2)
            if 3.0 <= risk <= MAX_SL_DOLLAR:
                be = round(price - risk, 2)
                tp = round(price - (risk * 2.0), 2)
                summary = (
                    f"V3 SNIPER | Yon: SHORT | 1H Trend: {h1_trend} | Kapanis: {price:.2f} | Canli: {live_price:.2f} | "
                    f"ADX: {adx_val:.1f} | RSI: {rsi_val:.1f} | SL: {sl} (Risk: {risk}$) | BE(1:1): {be} | TP(1:2): {tp} | DXY: {dxy_price:.3f}"
                )
                approved, ai_note = ask_gemini_coach(summary)
                if approved:
                    msg = (
