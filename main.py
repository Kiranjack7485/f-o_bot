# ============================================================
# JACKIE SNIPER V1 COMPACT EDITION (UPDATED)
# .env Support + Active All Day + Hyper Active 8:30 to 10:30
# Telegram Alerts | Adaptive Sector Rotation
# ============================================================

# ---------------- INSTALL FIRST ----------------
# pip install pandas yfinance requests apscheduler pytz python-dotenv

# ---------------- .env FILE --------------------
# Create .env in same folder:
#
# TELEGRAM_BOT_TOKEN=your_bot_token
# TELEGRAM_CHAT_ID=your_chat_id
#
# ---------------- RUN --------------------------
# python main.py

# ============================================================
# IMPORTS
# ============================================================

import os
import time
import pandas as pd
import yfinance as yf
import requests
import pytz

from datetime import datetime
from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler

# ============================================================
# LOAD .ENV
# ============================================================

load_dotenv()

TELEGRAM_BOT_TOKEN = os.getenv("TELEGRAM_BOT_TOKEN")
TELEGRAM_CHAT_ID   = os.getenv("TELEGRAM_CHAT_ID")

# ============================================================
# CONFIG
# ============================================================

CAPITAL = 50000
RISK_MODE = "BALANCED"
MARKET_TIMEZONE = "Asia/Kolkata"

# Hyper active market timings
START_ACTIVE_HOUR = 8
START_ACTIVE_MIN = 30

END_ACTIVE_HOUR = 10
END_ACTIVE_MIN = 30

MAX_TRADES = 2
ENABLE_LOGS = True

# ============================================================
# WATCHLIST UNIVERSE
# ============================================================

SECTORS = {
    "BANK": [
        "HDFCBANK.NS","ICICIBANK.NS","SBIN.NS",
        "AXISBANK.NS","KOTAKBANK.NS"
    ],
    "AUTO": [
        "TATAMOTORS.NS","M&M.NS","BAJAJ-AUTO.NS",
        "MARUTI.NS","HEROMOTOCO.NS"
    ],
    "IT": [
        "INFY.NS","TCS.NS","WIPRO.NS",
        "TECHM.NS","HCLTECH.NS"
    ],
    "PHARMA": [
        "SUNPHARMA.NS","CIPLA.NS","DRREDDY.NS",
        "DIVISLAB.NS","LUPIN.NS"
    ],
    "ENERGY": [
        "RELIANCE.NS","ONGC.NS","BPCL.NS",
        "IOC.NS","POWERGRID.NS"
    ],
    "METAL": [
        "TATASTEEL.NS","JSWSTEEL.NS","HINDALCO.NS",
        "VEDL.NS","SAIL.NS"
    ]
}

# ============================================================
# GLOBAL STATE
# ============================================================

TOP_SECTOR = None
TOP_STOCKS = []
TRADE_COUNT = 0
TODAY = None

# ============================================================
# HELPERS
# ============================================================

def now():
    tz = pytz.timezone(MARKET_TIMEZONE)
    return datetime.now(tz)

def now_str():
    return now().strftime("%Y-%m-%d %H:%M:%S")

def log(msg):
    if ENABLE_LOGS:
        print(f"[{now_str()}] {msg}")

def reset_daily():
    global TODAY, TRADE_COUNT

    today = now().strftime("%Y-%m-%d")

    if TODAY != today:
        TODAY = today
        TRADE_COUNT = 0
        log("Daily reset complete.")

def send_telegram(msg):
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"

        requests.post(url, data={
            "chat_id": TELEGRAM_CHAT_ID,
            "text": msg
        }, timeout=10)

        log("Telegram sent")

    except Exception as e:
        log(f"Telegram failed: {e}")

# ============================================================
# TIME CONTROL
# ============================================================

def is_active_window():
    current = now()
    mins = current.hour * 60 + current.minute

    start = START_ACTIVE_HOUR * 60 + START_ACTIVE_MIN
    end   = END_ACTIVE_HOUR * 60 + END_ACTIVE_MIN

    return start <= mins <= end

# ============================================================
# DATA
# ============================================================

def get_prev_day_change(symbol):
    try:
        df = yf.download(
            symbol,
            period="5d",
            interval="1d",
            progress=False,
            auto_adjust=True
        )

        if len(df) < 2:
            return 0

        prev = float(df["Close"].iloc[-2])
        curr = float(df["Close"].iloc[-1])

        return round(((curr-prev)/prev)*100,2)

    except:
        return 0

def get_intraday(symbol):
    try:
        df = yf.download(
            symbol,
            period="1d",
            interval="5m",
            progress=False,
            auto_adjust=True
        )
        return df
    except:
        return pd.DataFrame()

# ============================================================
# SECTOR ENGINE
# ============================================================

def rank_sectors():

    scores = {}

    for sector, stocks in SECTORS.items():

        total = 0
        count = 0

        for s in stocks:
            chg = get_prev_day_change(s)
            total += chg
            count += 1

        avg = round(total/count,2) if count else 0
        scores[sector] = avg

    ranked = sorted(scores.items(), key=lambda x:x[1], reverse=True)
    return ranked

def get_top_stocks(sector):

    arr = []

    for s in SECTORS[sector]:
        chg = get_prev_day_change(s)
        arr.append((s, chg))

    ranked = sorted(arr, key=lambda x:x[1], reverse=True)

    return [x[0] for x in ranked[:3]]

# ============================================================
# STRATEGY
# ============================================================

def vwap(df):
    try:
        tp = (df["High"] + df["Low"] + df["Close"]) / 3
        vol = df["Volume"]

        val = (tp * vol).cumsum() / vol.cumsum()
        return float(val.iloc[-1])

    except:
        return 0

def orb_signal(symbol):

    df = get_intraday(symbol)

    if len(df) < 6:
        return None

    first3 = df.iloc[:3]

    high = float(first3["High"].max())
    low  = float(first3["Low"].min())

    last = float(df["Close"].iloc[-1])
    vw = vwap(df)

    # BUY
    if last > high and last > vw:

        risk = last - low

        return {
            "side":"BUY",
            "entry":round(last,2),
            "sl":round(low,2),
            "t1":round(last+risk,2),
            "t2":round(last+2*risk,2)
        }

    # SELL
    elif last < low and last < vw:

        risk = high - last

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

def morning_scan():

    global TOP_SECTOR, TOP_STOCKS

    reset_daily()

    if not is_active_window():
        return

    log("Running morning scan")

    ranked = rank_sectors()

    if not ranked:
        return

    TOP_SECTOR = ranked[0][0]
    TOP_STOCKS = get_top_stocks(TOP_SECTOR)

    msg = f"""🚀 JACKIE SNIPER ACTIVE

📅 {now_str()}

🏆 Top Sector: {TOP_SECTOR}

📊 Rankings:
"""

    for i,(sec,val) in enumerate(ranked[:5],1):
        msg += f"{i}. {sec} ({val}%)\n"

    msg += "\n🎯 Watching:\n"

    for s in TOP_STOCKS:
        msg += f"- {s}\n"

    send_telegram(msg)

def trade_scan():

    global TRADE_COUNT

    reset_daily()

    if not is_active_window():
        return

    if TRADE_COUNT >= MAX_TRADES:
        return

    if not TOP_STOCKS:
        return

    log("Scanning trade setups")

    for stock in TOP_STOCKS:

        if TRADE_COUNT >= MAX_TRADES:
            break

        sig = orb_signal(stock)

        if sig:

            TRADE_COUNT += 1

            msg = f"""🔥 TRADE ALERT

📌 {stock}
📈 {sig['side']}

💰 Entry: {sig['entry']}
🛑 SL: {sig['sl']}

🎯 T1: {sig['t1']}
🎯 T2: {sig['t2']}

📦 Trade #{TRADE_COUNT}/{MAX_TRADES}
"""

            send_telegram(msg)

def sleep_mode_ping():
    log("System alive in low-power mode...")

# ============================================================
# MAIN
# ============================================================

def start():

    log("Starting Jackie Sniper V1")

    send_telegram("✅ Jackie Sniper Started | Waiting for market window")

    scheduler = BlockingScheduler(timezone=MARKET_TIMEZONE)

    # Hyper active zone
    scheduler.add_job(morning_scan, 'cron', hour=8, minute=45)
    scheduler.add_job(morning_scan, 'cron', hour=9, minute=0)

    scheduler.add_job(trade_scan, 'cron', hour=9, minute=31)
    scheduler.add_job(trade_scan, 'cron', hour=9, minute=40)
    scheduler.add_job(trade_scan, 'cron', hour=9, minute=50)
    scheduler.add_job(trade_scan, 'cron', hour=10, minute=0)
    scheduler.add_job(trade_scan, 'cron', hour=10, minute=10)

    # Force sleep alert
    scheduler.add_job(
        lambda: send_telegram("😴 Hyper active session ended. Sleeping till next market day."),
        'cron',
        hour=10,
        minute=30
    )

    # Whole day heartbeat (lightweight)
    scheduler.add_job(sleep_mode_ping, 'interval', minutes=60)

    scheduler.start()

# ============================================================
# RUN
# ============================================================

if __name__ == "__main__":
    start()