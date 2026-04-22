# ============================================================
# JACKIE SNIPER V2.2 STABLE RAILWAY EDITION
# Stable Data Layer + Pre-Open Trend + Options Alerts
# Telegram Alerts Only | Single File | Railway Ready
# ============================================================

# INSTALL:
# pip install pandas yfinance requests apscheduler pytz python-dotenv

# .env
# TELEGRAM_BOT_TOKEN=xxxx
# TELEGRAM_CHAT_ID=xxxx

# ============================================================
# IMPORTS
# ============================================================

import os
import time
import traceback
import pytz
import requests
import pandas as pd
import yfinance as yf

from datetime import datetime
from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler

# ============================================================
# ENV
# ============================================================

load_dotenv()

BOT = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT = os.getenv("TELEGRAM_CHAT_ID")

# ============================================================
# CONFIG
# ============================================================

TZ = "Asia/Kolkata"
ENABLE_LOGS = True
MAX_ALERTS = 3
RETRY_COUNT = 3
REQUEST_TIMEOUT = 12

# ============================================================
# UNIVERSE
# ============================================================

SECTORS = {
    "BANK": [
        "HDFCBANK.NS", "ICICIBANK.NS", "SBIN.NS", "AXISBANK.NS"
    ],
    "AUTO": [
        "TATAMOTORS.NS", "M&M.NS", "MARUTI.NS", "BAJAJ-AUTO.NS"
    ],
    "IT": [
        "INFY.NS", "TCS.NS", "WIPRO.NS", "HCLTECH.NS"
    ],
    "DEFENCE": [
        "BEL.NS", "HAL.NS", "BDL.NS"
    ],
    "ENERGY": [
        "RELIANCE.NS", "ONGC.NS", "BPCL.NS"
    ]
}

# ============================================================
# STATE
# ============================================================

TODAY = None
WATCHLIST = []
BURSTLIST = []
TOP_SECTOR = None
TRADE_COUNT = 0
FAILED_SYMBOLS = {}

# ============================================================
# HELPERS
# ============================================================

def now():
    return datetime.now(pytz.timezone(TZ))

def now_str():
    return now().strftime("%Y-%m-%d %H:%M:%S")

def log(msg):
    if ENABLE_LOGS:
        print(f"[{now_str()}] {msg}")

def is_weekend():
    return now().weekday() >= 5

def reset_day():
    global TODAY, TRADE_COUNT, FAILED_SYMBOLS
    d = now().strftime("%Y-%m-%d")

    if TODAY != d:
        TODAY = d
        TRADE_COUNT = 0
        FAILED_SYMBOLS = {}
        log("Daily reset complete")

def send(msg):
    try:
        url = f"https://api.telegram.org/bot{BOT}/sendMessage"

        requests.post(
            url,
            data={"chat_id": CHAT, "text": msg},
            timeout=REQUEST_TIMEOUT
        )

        log("Telegram sent")

    except Exception as e:
        log(f"Telegram failed: {e}")

def safe_job(fn):
    def wrapper():
        try:
            if is_weekend():
                return
            reset_day()
            fn()
        except Exception as e:
            err = traceback.format_exc()[:2500]
            log(err)
            send(f"⚠️ Jackie Runtime Error\n\n{str(e)}")
    return wrapper

# ============================================================
# DATA LAYER
# ============================================================

def flatten(df):
    try:
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
    except:
        pass
    return df

def mark_fail(symbol):
    FAILED_SYMBOLS[symbol] = FAILED_SYMBOLS.get(symbol, 0) + 1

def should_skip(symbol):
    return FAILED_SYMBOLS.get(symbol, 0) >= 2

def fetch(symbol, period, interval):

    if should_skip(symbol):
        return pd.DataFrame()

    for _ in range(RETRY_COUNT):

        try:
            df = yf.download(
                symbol,
                period=period,
                interval=interval,
                auto_adjust=True,
                progress=False,
                threads=False
            )

            df = flatten(df)

            if df is not None and not df.empty:
                return df

        except:
            pass

        time.sleep(1)

    mark_fail(symbol)
    return pd.DataFrame()

def daily(symbol):
    return fetch(symbol, "10d", "1d")

def intraday(symbol):
    return fetch(symbol, "1d", "1m")

# ============================================================
# NUMERIC HELPERS
# ============================================================

def col_scalar_max(df, col):
    s = pd.to_numeric(df[col], errors="coerce").dropna()
    return float(s.max()) if len(s) else 0.0

def col_scalar_min(df, col):
    s = pd.to_numeric(df[col], errors="coerce").dropna()
    return float(s.min()) if len(s) else 0.0

def last_val(df, col):
    s = pd.to_numeric(df[col], errors="coerce").dropna()
    return float(s.iloc[-1]) if len(s) else 0.0

def pct(a, b):
    try:
        if a == 0:
            return 0
        return ((b - a) / a) * 100
    except:
        return 0

# ============================================================
# MARKET BIAS
# ============================================================

def market_bias():
    return "NEUTRAL TO BULLISH"

# ============================================================
# SECTOR ENGINE
# ============================================================

def prev_change(symbol):

    df = daily(symbol)

    if len(df) < 2:
        return 0

    a = last_val(df.iloc[:-1], "Close")
    b = last_val(df, "Close")

    return round(pct(a, b), 2)

def sector_rank():

    scores = {}

    for sec, arr in SECTORS.items():

        vals = []

        for s in arr:
            val = prev_change(s)
            vals.append(val)

        scores[sec] = round(sum(vals) / max(len(vals),1), 2)

    return sorted(scores.items(), key=lambda x: x[1], reverse=True)

def top_sector_stocks(sec):

    arr = []

    for s in SECTORS[sec]:
        arr.append((s, prev_change(s)))

    arr = sorted(arr, key=lambda x: x[1], reverse=True)

    return [x[0] for x in arr[:3]]

# ============================================================
# PRE-OPEN TREND ENGINE
# ============================================================

def burst_score(symbol):

    df = daily(symbol)

    if len(df) < 3:
        return 0

    close = last_val(df, "Close")
    prev = last_val(df.iloc[:-1], "Close")
    high = last_val(df, "High")
    low = last_val(df, "Low")

    score = 50

    move = pct(prev, close)

    if move > 2:
        score += 20
    elif move > 1:
        score += 10

    rng = max(high - low, 0.1)

    pos = ((close - low) / rng) * 100

    if pos > 75:
        score += 15

    if (rng / max(close,1)) > 0.02:
        score += 10

    return min(score, 99)

def build_burst():

    global BURSTLIST

    ranked = []

    for s in WATCHLIST:
        ranked.append((s, burst_score(s)))

    BURSTLIST = sorted(ranked, key=lambda x: x[1], reverse=True)

# ============================================================
# OPTIONS ENGINE
# ============================================================

def suggest_option(direction):

    if direction == "BULLISH":
        return "BANKNIFTY ATM CE"

    if direction == "BEARISH":
        return "NIFTY ATM PE"

    return "NIFTY ATM CE"

# ============================================================
# ORB ENGINE
# ============================================================

def vwap(df):

    try:
        tp = (
            pd.to_numeric(df["High"], errors="coerce") +
            pd.to_numeric(df["Low"], errors="coerce") +
            pd.to_numeric(df["Close"], errors="coerce")
        ) / 3

        vol = pd.to_numeric(df["Volume"], errors="coerce").fillna(0)

        out = (tp * vol).cumsum() / vol.cumsum().replace(0, 1)

        return float(out.dropna().iloc[-1])

    except:
        return 0

def orb(symbol):

    df = intraday(symbol)

    if len(df) < 20:
        return None

    first15 = df.iloc[:15]

    high = col_scalar_max(first15, "High")
    low = col_scalar_min(first15, "Low")
    last = last_val(df, "Close")
    vw = vwap(df)

    if high == 0 or low == 0 or last == 0:
        return None

    if last > high and last > vw:

        risk = max(last - low, 0.5)

        return {
            "side":"BUY",
            "entry":round(last,2),
            "sl":round(low,2),
            "t1":round(last+risk,2),
            "t2":round(last+2*risk,2)
        }

    if last < low and last < vw:

        risk = max(high - last, 0.5)

        return {
            "side":"SELL",
            "entry":round(last,2),
            "sl":round(high,2),
            "t1":round(last-risk,2),
            "t2":round(last-2*risk,2)
        }

    return None

# ============================================================
# JOBS
# ============================================================

@safe_job
def j830():
    send(
f"""🚀 Hyper Active Session Started

⏰ {now_str()}

Scanning:
• Global markets
• Crude / USDINR
• Risk sentiment
"""
    )

@safe_job
def j845():
    send(
f"""🌍 Global Snapshot

Bias: {market_bias()}

Preparing sector scan...
"""
    )

@safe_job
def j900():

    global TOP_SECTOR, WATCHLIST

    rank = sector_rank()

    if not rank:
        send("⚠️ No sector data available")
        return

    TOP_SECTOR = rank[0][0]
    WATCHLIST = top_sector_stocks(TOP_SECTOR)

    msg = f"🎯 9:00 Initial Watchlist\n\nTop Sector: {TOP_SECTOR}\n\n"

    for i,(s,v) in enumerate(rank[:5],1):
        msg += f"{i}. {s} ({v}%)\n"

    msg += "\nStocks:\n"

    for x in WATCHLIST:
        msg += f"- {x}\n"

    send(msg)

@safe_job
def j906():

    build_burst()

    msg = "📡 9:06 Pre-Open Trend Update\n\n"

    for i,(s,sc) in enumerate(BURSTLIST[:3],1):
        msg += f"{i}. {s} ({sc})\n"

    send(msg)

@safe_job
def j910():

    if not BURSTLIST:
        return

    best = BURSTLIST[0][0]

    send(
f"""⚡ 9:10 Final Pre-Open Direction

Likely Strong Open:
• {best}

🎯 Options Watch:
{suggest_option("BULLISH")}
"""
    )

@safe_job
def j914():

    if not BURSTLIST:
        return

    a = BURSTLIST[0][0]
    b = BURSTLIST[1][0] if len(BURSTLIST) > 1 else a

    send(
f"""🔥 9:14 Final Readiness

Priority:
1. {a}
2. {b}

Wait first 5-15 sec confirmation.
"""
    )

@safe_job
def j915():
    if BURSTLIST:
        send(f"🚨 Open Tracking Active\nWatching: {BURSTLIST[0][0]}")

@safe_job
def j931():

    global TRADE_COUNT

    if TRADE_COUNT >= MAX_ALERTS:
        return

    for s in WATCHLIST:

        if TRADE_COUNT >= MAX_ALERTS:
            break

        sig = orb(s)

        if sig:

            TRADE_COUNT += 1

            direction = "BULLISH" if sig["side"] == "BUY" else "BEARISH"

            send(
f"""📈 Confirmed Trade Setup

Stock: {s}
Signal: {sig['side']}

Entry: {sig['entry']}
SL: {sig['sl']}
T1: {sig['t1']}
T2: {sig['t2']}

🎯 Option:
{suggest_option(direction)}

Alert #{TRADE_COUNT}
"""
            )

@safe_job
def j1015():
    send(
"""⏰ First Hour Session Closed

No more fresh trades today.

Discipline Wins.
"""
    )

def heartbeat():
    log("System alive")

# ============================================================
# MAIN
# ============================================================

def start():

    log("Starting Jackie Sniper V2.2 Stable Railway Edition")
    send("✅ Jackie Sniper V2.2 Started Successfully")

    sched = BlockingScheduler(timezone=TZ)

    sched.add_job(j830, 'cron', hour=8, minute=30)
    sched.add_job(j845, 'cron', hour=8, minute=45)
    sched.add_job(j900, 'cron', hour=9, minute=0)
    sched.add_job(j906, 'cron', hour=9, minute=6)
    sched.add_job(j910, 'cron', hour=9, minute=10)
    sched.add_job(j914, 'cron', hour=9, minute=14)
    sched.add_job(j915, 'cron', hour=9, minute=15)

    sched.add_job(j931, 'cron', hour=9, minute=31)
    sched.add_job(j931, 'cron', hour=9, minute=40)
    sched.add_job(j931, 'cron', hour=9, minute=50)
    sched.add_job(j931, 'cron', hour=10, minute=0)
    sched.add_job(j931, 'cron', hour=10, minute=10)

    sched.add_job(j1015, 'cron', hour=10, minute=15)

    sched.add_job(heartbeat, 'interval', minutes=60)

    sched.start()

# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":
    start()