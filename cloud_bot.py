import os, json, requests, yfinance as yf, pandas as pd, numpy as np
from datetime import datetime
import pytz

TOKEN = os.environ.get("TELEGRAM_TOKEN")
CHAT_ID = os.environ.get("TELEGRAM_CHAT_ID")
GEM_KEY = os.environ.get("GEMINI_API_KEY")
TD_KEY = os.environ.get("TWELVE_DATA_KEY")
TZ = pytz.timezone("Europe/Istanbul")

def send_tg(msg):
    u = "https://api." + "telegram." + "org/bot" + f"{TOKEN}/sendMessage"
    requests.post(u, json={"chat_id": CHAT_ID, "text": msg}, timeout=15)

def get_xau(itv="15min"):
    if TD_KEY:
        try:
            u = "https://api." + "twelvedata." + f"com/time_series?symbol=XAU/USD&interval={itv}&outputsize=80&apikey={TD_KEY}"
            r = requests.get(u, timeout=15).json()
            if "values" in r:
                df = pd.DataFrame(r["values"]).iloc[::-1].reset_index(drop=True)
                for c in ["open", "high", "low", "close"]: df[c.capitalize()] = df[c].astype(float)
                df.index = pd.to_datetime(df["datetime"])
                return df
        except Exception: pass
    df = yf.download("GC=F", period="10d", interval="15m" if itv=="15min" else "1h", progress=False)
    if isinstance(df.columns, pd.MultiIndex): df.columns = df.columns.get_level_values(0)
    return df

def calc(df):
    df["E20"] = df["Close"].ewm(span=20, adjust=False).mean()
    df["E50"] = df["Close"].ewm(span=50, adjust=False).mean()
    d = df["Close"].diff()
    df["RSI"] = 100 - (100 / (1 + (d.where(d > 0, 0).rolling(14).mean() / (-d.where(d < 0, 0)).rolling(14).mean())))
    h, l, c = df["High"], df["Low"], df["Close"]
    tr = pd.concat([h - l, (h - c.shift()).abs(), (l - c.shift()).abs()], axis=1).max(axis=1)
    df["ATR"] = tr.rolling(14).mean()
    pdm, mdm = h.diff().clip(lower=0), l.diff().abs()
    mdm[h.diff() > 0] = 0
    pdi, mdi = 100 * (pdm.rolling(14).mean() / df["ATR"]), 100 * (mdm.rolling(14).mean() / df["ATR"])
    df["ADX"] = ((abs(pdi - mdi) / (pdi + mdi)) * 100).rolling(14).mean()
    return df

def ask_ai(txt):
    if not GEM_KEY: return True, "Teknik kurallar onayladi."
    u = "https://generativelanguage." + "googleapis." + f"com/v1beta/models/gemini-3.5-flash:generateContent?key={GEM_KEY}"
    try:
        r = requests.post(u, json={"contents": [{"parts": [{"text": "XAUUSD kocu olarak analiz et. Uygunsa ilk kelime ONAY degilse RED yaz ve 1 cumle acikla:\n" + txt}]}]}, timeout=20).json()
        ans = r["candidates"][0]["content"]["parts"][0]["text"].strip()
        return ans.upper().startswith("ONAY"), ans
    except Exception: return True, "Teknik kurallar onayladi."

def run():
    now = datetime.now(TZ)
    if now.weekday() >= 5 or not (540 <= now.hour * 60 + now.minute <= 1410): return
    x15, x1h = calc(get_xau("15min")), calc(get_xau("1h"))
    d15 = yf.download("DX-Y.NYB", period="5d", interval="15m", progress=False)
    if x15.empty or x1h.empty or d15.empty: return
    if isinstance(d15.columns, pd.MultiIndex): d15.columns = d15.columns.get_level_values(0)
    d15["E20"] = d15["Close"].ewm(span=20, adjust=False).mean()

    h1_bull = x1h["E20"].iloc[-2] > x1h["E50"].iloc[-2] and x1h["E20"].iloc[-2] > x1h["E20"].iloc[-3]
    h1_bear = x1h["E20"].iloc[-2] < x1h["E50"].iloc[-2] and x1h["E20"].iloc[-2] < x1h["E20"].iloc[-3]
    c, p, live = x15.iloc[-2], x15.iloc[-3], float(x15["Close"].iloc[-1])
    adx, rsi, atr = float(c["ADX"]), float(c["RSI"]), float(c["ATR"])
    dxy, de20 = float(d15["Close"].iloc[-2]), float(d15["E20"].iloc[-2])
    ct = str(x15.index[-2])
    last = json.load(open("last_signal.json")).get("last_candle") if os.path.exists("last_signal.json") else ""

    if last != ct and adx >= 22:
        if h1_bull and c["E20"] > c["E50"] and c["Low"] <= c["E20"]*1.0012 and c["Close"] > c["E20"] and c["Close"] > c["Open"] and 42 <= rsi <= 66 and dxy <= de20:
            sl = round(float(c["Low"]) - max(1.8, atr*0.5), 2)
            rk = round(float(c["Close"]) - sl, 2)
            if 3.0 <= rk <= 10.0:
                ok, note = ask_ai(f"LONG | Giris:{c['Close']:.2f} SL:{sl} Risk:{rk}$ ADX:{adx:.1f} RSI:{rsi:.0f} DXY:{dxy:.3f}")
                if ok:
                    send_tg(f"SNIPER LONG\nGiris: {c['Close']:.2f} (Canli: {live:.2f})\nSL: {sl} (Risk: {rk}$)\nBE (1:1): {round(c['Close']+rk,2)}\nTP (1:2): {round(c['Close']+rk*2,2)}\nKoc: {note}")
                    json.dump({"last_candle": ct}, open("last_signal.json", "w"))
                    return
        elif h1_bear and c["E20"] < c["E50"] and c["High"] >= c["E20"]*0.9988 and c["Close"] < c["E20"] and c["Close"] < c["Open"] and 34 <= rsi <= 58 and dxy >= de20:
            sl = round(float(c["High"]) + max(1.8, atr*0.5), 2)
            rk = round(sl - float(c["Close"]), 2)
            if 3.0 <= rk <= 10.0:
                ok, note = ask_ai(f"SHORT | Giris:{c['Close']:.2f} SL:{sl} Risk:{rk}$ ADX:{adx:.1f} RSI:{rsi:.0f} DXY:{dxy:.3f}")
                if ok:
                    send_tg(f"SNIPER SHORT\nGiris: {c['Close']:.2f} (Canli: {live:.2f})\nSL: {sl} (Risk: {rk}$)\nBE (1:1): {round(c['Close']-rk,2)}\nTP (1:2): {round(c['Close']-rk*2,2)}\nKoc: {note}")
                    json.dump({"last_candle": ct}, open("last_signal.json", "w"))
                    return

    send_tg(f"Piyasada firsat yok, sakin olun.\nSaat: {now.strftime('%H:%M')} | Canli XAU: {live:.2f}\nADX: {adx:.1f} | RSI: {rsi:.0f} | DXY: {dxy:.3f}")

run()
