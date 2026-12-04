import os
import requests
import yfinance as yf
import pandas as pd
from datetime import datetime
import pytz

TELEGRAM_TOKEN = os.environ.get("TELEGRAM_TOKEN")
TELEGRAM_CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
MAX_SL_DOLLAR = 10.0
TR_TZ = pytz.timezone("Europe/Istanbul")

def send_telegram(message):
    url = f"https://api.telegram.org/bot{TELEGRAM_TOKEN}/sendMessage"
    payload = {"chat_id": TELEGRAM_CHAT_ID, "text": message, "parse_mode": "Markdown"}
    requests.post(url, json=payload, timeout=10)

def analyze_market():
    now = datetime.now(TR_TZ)
    if now.weekday() >= 5:
        print("Hafta sonu, işlem yok.")
        return

    t = now.hour * 60 + now.minute
    # Sadece Londra (10:00-12:30) ve NY (15:30-19:30) seanslarında çalıştır
    if not ((600 <= t <= 750) or (930 <= t <= 1170)):
        print(f"Seans dışı ({now.strftime('%H:%M')}), atlanıyor.")
        return

    xau = yf.download("GC=F", period="5d", interval="15m", progress=False)
    dxy = yf.download("DX-Y.NYB", period="5d", interval="15m", progress=False)

    if xau.empty or dxy.empty or len(xau) < 55:
        print("Veri alınamadı.")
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

    price = float(curr["Close"])
    low = float(curr["Low"])
    high = float(curr["High"])
    open_p = float(curr["Open"])
    ema20 = float(curr["EMA20"])
    ema50 = float(curr["EMA50"])

    dxy_price = float(dxy_curr["Close"])
    dxy_ema20 = float(dxy_curr["EMA20"])

    print(f"[{now.strftime('%H:%M')}] XAU: {price:.2f} | EMA20: {ema20:.2f} | DXY: {dxy_price:.3f}")

    # LONG KURULUMU
    if ema20 > ema50 and low <= ema20 * 1.0015 and price > ema20 and price > open_p and dxy_price <= dxy_ema20:
        sl = round(low - 2.0, 2)
        risk = round(price - sl, 2)
        if 3.0 <= risk <= MAX_SL_DOLLAR:
            tp = round(price + (risk * 2.0), 2)
            msg = (
                f"🟡 *XAU/USD LONG SİNYALİ (15M - Bulut)*\n"
                f"• *Giriş:* `{price:.2f}`\n"
                f"• *Stop-Loss:* `{sl}` (Risk: `{risk}$` / 0.01 lot)\n"
                f"• *Take-Profit (1:2):* `{tp}`\n"
                f"• *DXY:* `{dxy_price:.3f}`"
            )
            send_telegram(msg)

    # SHORT KURULUMU
    elif ema20 < ema50 and high >= ema20 * 0.9985 and price < ema20 and price < open_p and dxy_price >= dxy_ema20:
        sl = round(high + 2.0, 2)
        risk = round(sl - price, 2)
        if 3.0 <= risk <= MAX_SL_DOLLAR:
            tp = round(price - (risk * 2.0), 2)
            msg = (
                f"🔴 *XAU/USD SHORT SİNYALİ (15M - Bulut)*\n"
                f"• *Giriş:* `{price:.2f}`\n"
                f"• *Stop-Loss:* `{sl}` (Risk: `{risk}$` / 0.01 lot)\n"
                f"• *Take-Profit (1:2):* `{tp}`\n"
                f"• *DXY:* `{dxy_price:.3f}`"
            )
            send_telegram(msg)

if __name__ == "__main__":
    analyze_market()
