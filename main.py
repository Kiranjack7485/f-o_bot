# ============================================================
# JACKIE SNIPER V2.3 TRAP-AWARE ENGINE
# ============================================================

import os
import time
import pytz
import requests
import pandas as pd
import yfinance as yf
from datetime import datetime
from dotenv import load_dotenv
from apscheduler.schedulers.blocking import BlockingScheduler

load_dotenv()

BOT = os.getenv("TELEGRAM_BOT_TOKEN")
CHAT = os.getenv("TELEGRAM_CHAT_ID")

TZ = "Asia/Kolkata"
MAX_ALERTS = 3

WATCHLIST = []
TRADE_COUNT = 0

# ============================================================
# HELPERS
# ============================================================

def now():
    return datetime.now(pytz.timezone(TZ))

def send(msg):
    try:
        requests.post(
            f"https://api.telegram.org/bot{BOT}/sendMessage",
            data={"chat_id": CHAT, "text": msg},
            timeout=10
        )
    except:
        pass

def fetch(symbol, period="2d", interval="1m"):
    try:
        df = yf.download(symbol, period=period, interval=interval, progress=False)
        if isinstance(df.columns, pd.MultiIndex):
            df.columns = df.columns.get_level_values(0)
        return df
    except:
        return pd.DataFrame()

def pct(a,b):
    return ((b-a)/a)*100 if a else 0

# ============================================================
# MARKET FILTER (NIFTY PROXY)
# ============================================================

def market_trend():
    df = fetch("^NSEI", "1d", "1m")
    if len(df) < 10:
        return "NEUTRAL"

    open_price = df["Open"].iloc[0]
    current = df["Close"].iloc[-1]

    if current > open_price:
        return "BULLISH"
    elif current < open_price:
        return "BEARISH"
    return "NEUTRAL"

# ============================================================
# GAP DETECTION
# ============================================================

def gap_percent(symbol):
    df = fetch(symbol, "2d", "1d")
    if len(df) < 2:
        return 0

    prev_close = df["Close"].iloc[-2]

    intraday_df = fetch(symbol)
    if len(intraday_df) < 1:
        return 0

    open_price = intraday_df["Open"].iloc[0]

    return pct(prev_close, open_price)

# ============================================================
# FIRST CANDLE LOGIC
# ============================================================

def first_candle(symbol):
    df = fetch(symbol)

    if len(df) < 2:
        return None

    first = df.iloc[0]

    if first["Close"] > first["Open"]:
        return "GREEN"
    else:
        return "RED"

# ============================================================
# TRAP-AWARE DECISION
# ============================================================

def trap_logic(symbol):

    gap = gap_percent(symbol)
    candle = first_candle(symbol)
    market = market_trend()

    if candle is None:
        return None

    # GAP UP CASE
    if gap > 1:

        if candle == "RED":
            return "SELL"  # Bull trap

        if candle == "GREEN" and market == "BULLISH":
            return "BUY"

    # GAP DOWN CASE
    if gap < -1:

        if candle == "GREEN":
            return "BUY"  # Bear trap

        if candle == "RED" and market == "BEARISH":
            return "SELL"

    return None

# ============================================================
# OPTIONS SUGGESTION
# ============================================================

def option_suggestion(direction):

    if direction == "BUY":
        return "Buy ATM CE"
    elif direction == "SELL":
        return "Buy ATM PE"

    return "No option trade"

# ============================================================
# JOBS
# ============================================================

def j900():

    global WATCHLIST

    WATCHLIST = [
        "HAL.NS",
        "BDL.NS",
        "BEL.NS",
        "SBIN.NS",
        "ICICIBANK.NS"
    ]

    send(
f"""🎯 Watchlist Ready

Stocks:
{', '.join(WATCHLIST)}

Waiting for trap-aware setup.
"""
    )

# 🔥 CORE LOGIC (9:15–9:17)
def j916():

    global TRADE_COUNT

    if TRADE_COUNT >= MAX_ALERTS:
        return

    for s in WATCHLIST:

        if TRADE_COUNT >= MAX_ALERTS:
            break

        decision = trap_logic(s)

        if decision:

            TRADE_COUNT += 1

            send(
f"""🚨 TRAP-AWARE TRADE

Stock: {s}
Signal: {decision}

Reason:
Gap + First Candle + Market Alignment

🎯 Option:
{option_suggestion(decision)}

Alert #{TRADE_COUNT}
"""
            )

def j1015():
    send("⏰ Session Complete. No more trades.")

# ============================================================
# MAIN
# ============================================================

def start():

    send("✅ Jackie Sniper V2.3 Started")

    sched = BlockingScheduler(timezone=TZ)

    sched.add_job(j900, 'cron', hour=9, minute=0)

    # 🔥 Critical new logic window
    sched.add_job(j916, 'cron', hour=9, minute=16)
    sched.add_job(j916, 'cron', hour=9, minute=17)

    sched.add_job(j1015, 'cron', hour=10, minute=15)

    sched.start()

if __name__ == "__main__":
    start()