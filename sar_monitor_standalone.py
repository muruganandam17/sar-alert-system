"""
Nifty 500 Parabolic SAR Alert System - Standalone Edition
Alerts when any Nifty 500 stock crosses Parabolic SAR.
Run this on your own server: pythonanywhere.com, render.com, fly.io, etc.
"""

import yfinance as yf
import pandas as pd
import numpy as np
import requests
import time
import logging
import csv
import os
from datetime import datetime
from typing import List, Dict, Tuple, Optional

# ===================== CONFIG =====================
TELEGRAM_BOT_TOKEN = "8613798628:AAHZUxg1UQ_RVszlNuiaySQf3jLQckh8pas"
TELEGRAM_CHAT_ID = "652938639"  # Your chat ID - change if needed

# SAR Parameters (same as TradingView Pine Script)
SAR_START = 0.02
SAR_INCREMENT = 0.02
SAR_MAX = 0.2

# Monitor settings
CHECK_INTERVAL = 300  # 5 minutes
COOLDOWN = 1800  # 30 minutes
# ====================================

logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)

_cached_stocks = None


def get_nifty500_stocks() -> List[str]:
    """Fetch all 501 Nifty 500 stocks."""
    global _cached_stocks
    if _cached_stocks:
        return _cached_stocks
    
    try:
        url = "https://raw.githubusercontent.com/kprohith/nse-stock-analysis/master/ind_nifty500list.csv"
        r = requests.get(url, timeout=30)
        if r.status_code == 200:
            reader = csv.DictReader(r.text.strip().split('\n'))
            stocks = [row['Symbol'] + '.NS' for row in reader if row.get('Symbol') and row['Symbol'] != 'Symbol']
            _cached_stocks = stocks
            logger.info(f"Loaded {len(stocks)} Nifty 500 stocks")
            return stocks
    except Exception as e:
        logger.error(f"Failed to fetch stocks: {e}")
    return []


def calculate_psar(df: pd.DataFrame) -> pd.Series:
    """Parabolic SAR calculation (TradingView formula)."""
    high, low, close = df['High'], df['Low'], df['Close']
    n = len(df)
    sar = np.zeros(n)
    ep = np.zeros(n)
    af = np.full(n, SAR_START)
    
    # Initial direction
    sar[0] = low.iloc[0]
    ep[0] = high.iloc[0]
    direction = 1 if close.iloc[1] > close.iloc[0] else -1
    if direction == 1:
        sar[0] = low.iloc[0]
    else:
        sar[0] = high.iloc[0]
        ep[0] = low.iloc[0]
    
    for i in range(1, n):
        prev_af = af[i-1]
        
        if direction == 1:  # Uptrend
            sar[i] = sar[i-1] + prev_af * (ep[i-1] - sar[i-1])
            sar[i] = min(sar[i], low.iloc[i-1])
            if i > 1:
                sar[i] = min(sar[i], low.iloc[i-2])
            
            if low.iloc[i] < sar[i]:
                direction = -1
                sar[i] = ep[i-1]
                ep[i] = low.iloc[i]
                af[i] = SAR_START
            else:
                if high.iloc[i] > ep[i-1]:
                    ep[i] = high.iloc[i]
                    af[i] = min(prev_af + SAR_INCREMENT, SAR_MAX)
                else:
                    ep[i] = ep[i-1]
                    af[i] = prev_af
        else:  # Downtrend
            sar[i] = sar[i-1] + prev_af * (ep[i-1] - sar[i-1])
            sar[i] = max(sar[i], high.iloc[i-1])
            if i > 1:
                sar[i] = max(sar[i], high.iloc[i-2])
            
            if high.iloc[i] > sar[i]:
                direction = 1
                sar[i] = ep[i-1]
                ep[i] = high.iloc[i]
                af[i] = SAR_START
            else:
                if low.iloc[i] < ep[i-1]:
                    ep[i] = low.iloc[i]
                    af[i] = min(prev_af + SAR_INCREMENT, SAR_MAX)
                else:
                    ep[i] = ep[i-1]
                    af[i] = prev_af
    
    return pd.Series(sar, index=df.index)


def check_crossover(df: pd.DataFrame) -> Tuple[bool, str, float, float]:
    """Check for PSAR crossover."""
    if len(df) < 2:
        return False, 'none', 0, 0
    
    sar = calculate_psar(df)
    close = df['Close']
    
    curr_c, prev_c = close.iloc[-1], close.iloc[-2]
    curr_s, prev_s = sar.iloc[-1], sar.iloc[-2]
    
    if pd.isna(curr_s):
        return False, 'none', 0, 0
    
    # Bullish: price crosses above SAR
    if prev_c < prev_s and curr_c > curr_s:
        return True, 'bullish', curr_c, curr_s
    # Bearish: price crosses below SAR
    if prev_c > prev_s and curr_c < curr_s:
        return True, 'bearish', curr_c, curr_s
    
    return False, 'none', 0, 0


def send_alert(msg: str) -> bool:
    """Send Telegram message."""
    try:
        url = f"https://api.telegram.org/bot{TELEGRAM_BOT_TOKEN}/sendMessage"
        requests.post(url, json={'chat_id': TELEGRAM_CHAT_ID, 'text': msg, 'parse_mode': 'HTML'}, timeout=10)
        return True
    except Exception as e:
        logger.error(f"Telegram error: {e}")
        return False


def get_data(symbol: str, tf: str) -> Optional[pd.DataFrame]:
    """Get stock data from Yahoo Finance."""
    try:
        interval = {'1h': '1h', '4h': '4h', '1d': '1d'}[tf]
        period = '60d' if tf == '1h' else ('180d' if tf == '4h' else '2y')
        df = yf.Ticker(symbol).history(interval=interval, period=period)
        return df if not df.empty else None
    except:
        return None


def check_alerts(symbol: str, tfs: List[str]) -> List[Dict]:
    """Check all timeframes."""
    alerts = []
    for tf in tfs:
        df = get_data(symbol, tf)
        if df is None or len(df) < 10:
            continue
        
        cross, direction, price, sar = check_crossover(df)
        if cross:
            alerts.append({
                'symbol': symbol.replace('.NS', ''),
                'tf': tf,
                'direction': direction,
                'price': price,
                'sar': sar
            })
    return alerts


def format_msg(alerts: List[Dict]) -> str:
    """Format alert message."""
    if not alerts:
        return ""
    
    msg = "📊 <b>Parabolic SAR Alert</b>\n\n"
    for a in alerts:
        emoji = "🟢" if a['direction'] == 'bullish' else "🔴"
        p = f"₹{a['price']:.2f}"
        s = f"₹{a['sar']:.2f}"
        msg += f"{emoji} <b>{a['symbol']}</b> - {a['tf'].upper()}\n"
        msg += f"   {a['direction'].upper()} | Price: {p} | SAR: {s}\n\n"
    return msg


def main():
    """Main monitoring loop."""
    stocks = get_nifty500_stocks()
    timeframes = ['1h', '4h', '1d']
    sent = {}
    
    logger.info(f"Starting monitor for {len(stocks)} stocks, {CHECK_INTERVAL}s interval, {COOLDOWN}s cooldown")
    send_alert(f"🤖 SAR Monitor Started\n\nStocks: {len(stocks)}\nInterval: {CHECK_INTERVAL//60}min\nCooldown: {COOLDOWN//60}min")
    
    while True:
        try:
            all_alerts = []
            for i, symbol in enumerate(stocks):
                try:
                    al = check_alerts(symbol, timeframes)
                    all_alerts.extend(al)
                except:
                    pass
                
                if (i + 1) % 50 == 0:
                    logger.info(f"Scanned {i+1}/{len(stocks)}")
                
                time.sleep(0.1)  # Rate limit
            
            # Filter by cooldown
            if all_alerts:
                now = time.time()
                filtered = []
                for a in all_alerts:
                    key = f"{a['symbol']}_{a['tf']}"
                    if key in sent and now - sent[key] < COOLDOWN:
                        continue
                    filtered.append(a)
                    sent[key] = now
                
                if filtered:
                    msg = format_msg(filtered)
                    if msg:
                        logger.info(f"Sending {len(filtered)} alerts")
                        send_alert(msg)
            
            logger.info(f"Scan complete at {datetime.now().strftime('%H:%M:%S')}")
            
        except KeyboardInterrupt:
            logger.info("Stopped")
            break
        except Exception as e:
            logger.error(f"Error: {e}")
        
        time.sleep(CHECK_INTERVAL)


if __name__ == "__main__":
    main()