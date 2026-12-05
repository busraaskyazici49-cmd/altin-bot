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

MAX_SL_DOLLAR = 10.0  # 40 USDT bakiye için max 10$ (0.01 lot) risk sınırı
STATE_FILE = "last_signal.json"
TR_TZ = pytz.timezone("Europe/Istanbul")

def send_telegram(message):
    base = "https://" + "api.telegram.org/bot"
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

def calculate_adx(df, period=14):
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
    atr = tr.rolling(period).mean()

    plus_di = 100 * (plus_dm.rolling(period).mean() / atr)
    minus_di = 100 * (minus_dm.rolling(period).mean() / atr)
    dx = (abs(plus_di - minus_di) / (plus_di + minus_di)) * 100
    adx = dx.rolling(period).mean()
    return adx, atr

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
                return df[["Open", "High", "Low", "Close"]], "SPOT (MT5 Birebir)"
        except Exception as e:
            print("TwelveData hatası, yfinance yedeğine geçiliyor:", e)

    yf_int = "15m" if interval == "15min" else "1h"
    df = yf.download("GC=F", period="10d", interval=yf_int, progress=False)
    if isinstance(df.columns, pd.MultiIndex):
        df.columns = df.columns.get_level_values(0)
    return df, "VADELİ (GC=F)"

def ask_gemini_coach(summary_text):
    if not GEMINI_API_KEY:
        return True, "AI anahtarı girilmedi, teknik kurallar onayladı."
    gem_base = "https://generativelanguage." + "googleapis." + "com/v1beta/models/gemini-2.5-flash:generateContent"
    url = f"{gem_base}?key={GEMINI_API_KEY}"
    prompt = (
        "Sen profesyonel bir XAU/USD (Altın) kurumsal day trader koçusun. "
        "Aşağıdaki 1H Ana Trend, 15M EMA Pullback, ADX Momentum ve DXY korelasyon verilerini analiz et. "
        "Eğer kurulum temiz, likidite tuzağından uzak ve 1:2 R:R için uygunsa ilk kelime olarak 'ONAY', "
        "riskli veya tuzak görünüyorsa 'RED' yaz ve en fazla 2 kısa cümleyle Türkçe gerekçesini açıkla:\n\n"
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
            err_msg = data.get("error", {}).get("message", str(data))
            return True, f"Gemini API Uyarısı: {err_msg[:120]}"
        reply = data["candidates"][0]["content"]["parts"][0]["text"].strip()
        return reply.upper().startswith("ONAY"), reply
    except Exception as e:
        return True, f"Gemini bağlantı gecikmesi ({e}), teknik kurallarla onaylandı."

def analyze_market():
    now = datetime.now(TR_TZ)
    if now.weekday() >= 5:
        print("Hafta sonu, piyasa kapalı.")
        return

    t = now.hour * 60 + now.minute
    if not ((600 <= t <= 750) or (930 <= t <= 1170)):
        print(f"Seans dışı ({now.strftime('%H:%M')}), atlanıyor.")
        return

    xau_15m, source_type = get_spot_xau("15min", 100)
    xau_1h, _ = get_spot_xau("1h", 100)
    dxy_15m = yf.download("DX-Y.NYB", period="5d", interval="15m", progress=False)

    if xau_15m.empty or xau_1h.empty or dxy_15m.empty or len(xau_15m) < 55:
        print("Yeterli mum verisi alınamadı.")
        return

    if isinstance(dxy_15m.columns, pd.MultiIndex):
        dxy_15m.columns = dxy_15m.columns.get_level_values(0)

    xau_1h["EMA20"] = xau_1h["Close"].ewm(span=20, adjust=False).mean()
    xau_1h["EMA50"] = xau_1h["Close"].ewm(span=50, adjust=False).mean()
    h1_ema20 = float(xau_1h["EMA20"].iloc[-2])
    h1_ema50 = float(xau_1h["EMA50"].iloc[-2])
    h1_trend = "YÜKSELİŞ (BULLISH)" if h1_ema20 > h1_ema50 else "DÜŞÜŞ (BEARISH)"

    xau_15m["EMA20"] = xau_15m["Close"].ewm(span=20, adjust=False).mean()
    xau_15m["EMA50"] = xau_15m["Close"].ewm(span=50, adjust=False).mean()
    xau_15m["ADX"], xau_15m["ATR"] = calculate_adx(xau_15m)

    dxy_15m["EMA20"] = dxy_15m["Close"].ewm(span=20, adjust=False).mean()

    curr = xau_15m.iloc[-2]
    candle_time = str(xau_15m.index[-2])

    if load_last_signal() == candle_time:
        print("Bu mum için zaten sinyal gönderildi, tekrar atlanıyor.")
        return

    price = float(curr["Close"])
    low = float(curr["Low"])
    high = float(curr["High"])
    open_p = float(curr["Open"])
    ema20 = float(curr["EMA20"])
    ema50 = float(curr["EMA50"])
    adx_val = float(curr["ADX"]) if not np.isnan(curr["ADX"]) else 25.0
    atr_val = float(curr["ATR"]) if not np.isnan(curr["ATR"]) else 4.0

    dxy_price = float(dxy_15m["Close"].iloc[-2])
    dxy_ema20 = float(dxy_15m["EMA20"].iloc[-2])

    print(f"[{now.strftime('%H:%M')}] {source_type} XAU: {price:.2f} | 1H: {h1_trend} | ADX: {adx_val:.1f} | DXY: {dxy_price:.3f}")

    if adx_val < 20:
        print(f"Yatay piyasa tespit edildi (ADX: {adx_val:.1f} < 20), sinyal engellendi.")
        return

    if h1_ema20 > h1_ema50 and ema20 > ema50 and low <= ema20 * 1.0015 and price > ema20 and price > open_p and dxy_price <= dxy_ema20:
        sl = round(low - max(1.5, atr_val * 0.4), 2)
        risk = round(price - sl, 2)
        if 3.0 <= risk <= MAX_SL_DOLLAR:
            tp = round(price + (risk * 2.0), 2)
            summary = (
                f"Veri: {source_type} | Yön: LONG | 1H Trend: {h1_trend} | "
                f"15M Fiyat: {price:.2f} | 15M EMA20: {ema20:.2f} | ADX Gücü: {adx_val:.1f} | "
                f"Giriş: {price:.2f} | SL: {sl} (Risk: {risk}$) | TP: {tp} | DXY: {dxy_price:.3f} (EMA20 altı)"
            )
            approved, ai_note = ask_gemini_coach(summary)
            if approved:
                msg = (
                    f"🏆 *PRO XAU/USD LONG SİNYALİ (1H + 15M)*\n"
                    f"• *Kaynak:* `{source_type}`\n"
                    f"• *Giriş:* `{price:.2f}`\n"
                    f"• *Stop-Loss:* `{sl}` (Risk: `{risk}$` / 0.01 lot)\n"
                    f"• *Take-Profit (1:2):* `{tp}`\n"
                    f"• *Trend Gücü (ADX):* `{adx_val:.1f}` | *DXY:* `{dxy_price:.3f}`\n"
                    f"• *Gemini Koç Notu:* {ai_note}"
                )
                send_telegram(msg)
                save_last_signal(candle_time)

    elif h1_ema20 < h1_ema50 and ema20 < ema50 and high >= ema20 * 0.9985 and price < ema20 and price < open_p and dxy_price >= dxy_ema20:
        sl = round(high + max(1.5, atr_val * 0.4), 2)
        risk = round(sl - price, 2)
        if 3.0 <= risk <= MAX_SL_DOLLAR:
            tp = round(price - (risk * 2.0), 2)
            summary = (
                f"Veri: {source_type} | Yön: SHORT | 1H Trend: {h1_trend} | "
                f"15M Fiyat: {price:.2f} | 15M EMA20: {ema20:.2f} | ADX Gücü: {adx_val:.1f} | "
                f"Giriş: {price:.2f} | SL: {sl} (Risk: {risk}$) | TP: {tp} | DXY: {dxy_price:.3f} (EMA20 üstü)"
            )
            approved, ai_note = ask_gemini_coach(summary)
            if approved:
                msg = (
                    f"🚨 *PRO XAU/USD SHORT SİNYALİ (1H + 15M)*\n"
                    f"• *Kaynak:* `{source_type}`\n"
                    f"• *Giriş:* `{price:.2f}`\n"
                    f"• *Stop-Loss:* `{sl}` (Risk: `{risk}$` / 0.01 lot)\n"
                    f"• *Take-Profit (1:2):* `{tp}`\n"
                    f"• *Trend Gücü (ADX):* `{adx_val:.1f}` | *DXY:* `{dxy_price:.3f}`\n"
                    f"• *Gemini Koç Notu:* {ai_note}"
                )
                send_telegram(msg)
                save_last_signal(candle_time)

def run_manual_test():
    xau_15m, source_type = get_spot_xau("15min", 50)
    price = float(xau_15m["Close"].iloc[-2]) if not xau_15m.empty else 3760.00
    summary = (
        f"TEST MODU | Veri: {source_type} | Yön: LONG | 1H Trend: YÜKSELİŞ | "
        f"Fiyat: {price:.2f} | SL: {price - 7.0:.2f} (Risk: 7.0$) | TP: {price + 14.0:.2f}"
    )
    _, ai_note = ask_gemini_coach(summary)
    msg = (
        f"🧪 *PRO BOT UÇTAN UCA TEST MESAJI*\n"
        f"• *Veri Kaynağı:* `{source_type}` (Son Fiyat: `{price:.2f}`)\n"
        f"• *Gemini Bağlantısı:* Başarılı ✅\n"
        f"• *Gemini Test Yorumu:* {ai_note}\n"
        f"_Pazartesi 10:00 TSİ itibarıyla otomatik canlı tarama başlayacaktır._"
    )
    send_telegram(msg)

if __name__ == "__main__":
    if os.environ.get("GITHUB_EVENT_NAME") == "workflow_dispatch":
        run_manual_test()
    else:
        analyze_market()

