import os
import time
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime
import pytz

# ================= AYARLAR =================
TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN", "BURAYA_TELEGRAM_TOKEN_GELECEK")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID", "BURAYA_CHAT_ID_GELECEK")

# Yapay Zeka Onayı (Ollama veya yerel Bonsai/OmniRoute URL'si)
USE_AI_CONFIRMATION = True
AI_API_URL = "http://localhost:11434/v1/chat/completions"
AI_MODEL = "qwen2.5:7b"

# Risk ve Seans Ayarları
MAX_SL_DOLLAR = 10.0  # 0.01 lot için maksimum 10 dolar Stop-Loss
TR_TZ = pytz.timezone("Europe/Istanbul")
# ===========================================

last_signal_time = None

def send_telegram(message):
    url = f"https://telegram.org{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "Markdown"}
    try:
        r = requests.post(url, json=payload, timeout=10)
        if r.status_code != 200:
            print("Telegram API Yanıtı:", r.text)
    except Exception as e:
        print("Telegram gönderim hatası:", e)

def is_active_session():
    now = datetime.now(TR_TZ)
    if now.weekday() >= 5:
        return False, "Hafta Sonu (Piyasa Kapalı)"
    
    t = now.hour * 60 + now.minute
    # Londra Seansı: 10:00 - 12:30 (600 - 750)
    if 600 <= t <= 750:
        return True, "Londra Seansı"
    # New York Seansı: 15:30 - 19:30 (930 - 1170)
    if 930 <= t <= 1170:
        return True, "New York Seansı"
    return False, f"Seans Dışı ({now.strftime('%H:%M')})"

def ask_ai_confirmation(summary_text):
    if not USE_AI_CONFIRMATION:
        return True, "AI onayı kapalı, matematiksel kurallar onayladı."
    prompt = (
        "Sen disiplinli bir XAU/USD day trader koçusun. Aşağıdaki 15 dakikalık verileri incele. "
        "Kural: Ana trend yönünde 20 EMA geri çekilmesi olmalı ve DXY ters yönde onay vermeli. "
        "Sadece 'ONAY' veya 'RED' ile başla ve tek cümleyle sebebini yaz:\n\n" + summary_text
    )
    try:
        resp = requests.post(
            AI_API_URL,
            json={"model": AI_MODEL, "messages": [{"role": "user", "content": prompt}], "temperature": 0.1},
            timeout=25
        )
        reply = resp.json()["choices"][0]["message"]["content"].strip()
        return reply.upper().startswith("ONAY"), reply
    except Exception:
        return True, "Yerel AI kapalı/erişilemedi, matematiksel sinyal ile devam edildi."

def analyze_market():
    global last_signal_time
    xau = yf.download("GC=F", period="5d", interval="15m", progress=False)
    dxy = yf.download("DX-Y.NYB", period="5d", interval="15m", progress=False)

    if xau.empty or dxy.empty or len(xau) < 55:
        print("Veri çekilemedi, tekrar denenecek...")
        return

    if isinstance(xau.columns, pd.MultiIndex):
        xau.columns = xau.columns.get_level_values(0)
    if isinstance(dxy.columns, pd.MultiIndex):
        dxy.columns = dxy.columns.get_level_values(0)

    xau["EMA20"] = xau["Close"].ewm(span=20, adjust=False).mean()
    xau["EMA50"] = xau["Close"].ewm(span=50, adjust=False).mean()
    dxy["EMA20"] = dxy["Close"].ewm(span=20, adjust=False).mean()

    curr = xau.iloc[-2]
    dxy_curr = dxy.iloc[-2]
    candle_time = str(xau.index[-2])

    if last_signal_time == candle_time:
        return

    price = float(curr["Close"])
    low = float(curr["Low"])
    high = float(curr["High"])
    open_p = float(curr["Open"])
    ema20 = float(curr["EMA20"])
    ema50 = float(curr["EMA50"])

    dxy_price = float(dxy_curr["Close"])
    dxy_ema20 = float(dxy_curr["EMA20"])

    print(f"[{datetime.now(TR_TZ).strftime('%H:%M:%S')}] XAU: {price:.2f} | EMA20: {ema20:.2f} | DXY: {dxy_price:.3f}")

    # LONG KURULUMU
    if ema20 > ema50 and low <= ema20 * 1.0015 and price > ema20 and price > open_p and dxy_price <= dxy_ema20:
        sl = round(low - 2.0, 2)
        risk = round(price - sl, 2)
        if 3.0 <= risk <= MAX_SL_DOLLAR:
            tp = round(price + (risk * 2.0), 2)
            summary = f"Yön: LONG | Fiyat: {price:.2f} | EMA20: {ema20:.2f} | SL: {sl} (Risk: {risk}$) | TP: {tp} | DXY: {dxy_price:.3f}"
            approved, ai_note = ask_ai_confirmation(summary)
            if approved:
                msg = (
                    f"🟡 *XAU/USD LONG SİNYALİ (15M)*\n"
                    f"• *Giriş:* `{price:.2f}`\n"
                    f"• *Stop-Loss:* `{sl}` (Risk: `{risk}$` / 0.01 lot)\n"
                    f"• *Take-Profit (1:2):* `{tp}`\n"
                    f"• *DXY Durumu:* `{dxy_price:.3f}`\n"
                    f"• *AI Notu:* {ai_note}"
                )
                send_telegram(msg)
                last_signal_time = candle_time

    # SHORT KURULUMU
    elif ema20 < ema50 and high >= ema20 * 0.9985 and price < ema20 and price < open_p and dxy_price >= dxy_ema20:
        sl = round(high + 2.0, 2)
        risk = round(sl - price, 2)
        if 3.0 <= risk <= MAX_SL_DOLLAR:
            tp = round(price - (risk * 2.0), 2)
            summary = f"Yön: SHORT | Fiyat: {price:.2f} | EMA20: {ema20:.2f} | SL: {sl} (Risk: {risk}$) | TP: {tp} | DXY: {dxy_price:.3f}"
            approved, ai_note = ask_ai_confirmation(summary)
            if approved:
                msg = (
                    f"🔴 *XAU/USD SHORT SİNYALİ (15M)*\n"
                    f"• *Giriş:* `{price:.2f}`\n"
                    f"• *Stop-Loss:* `{sl}` (Risk: `{risk}$` / 0.01 lot)\n"
                    f"• *Take-Profit (1:2):* `{tp}`\n"
                    f"• *DXY Durumu:* `{dxy_price:.3f}`\n"
                    f"• *AI Notu:* {ai_note}"
                )
                send_telegram(msg)
                last_signal_time = candle_time

if __name__ == "__main__":
    print("Altın Day Trading Botu Başlatıldı...")
    send_telegram("✅ *Altın (XAU/USD) Day Trading Botu Aktif!* Londra (10:00-12:30) ve NY (15:30-19:30) seansları izleniyor.")
    while True:
        active, status = is_active_session()
        if active:
            analyze_market()
        else:
            print(f"[{datetime.now(TR_TZ).strftime('%H:%M:%S')}] Beklemede: {status}")
        time.sleep(60)
