# modules/indicators.py — Technical indicators for V75 regime-based bot

import statistics
from collections import deque


def calculate_ema(prices: list, period: int, prev_ema: float = None) -> float | None:
    """Exponential Moving Average with proper seed from SMA."""
    if len(prices) < period:
        return None
    if prev_ema is None:
        return sum(prices[-period:]) / period
    k = 2 / (period + 1)
    return prices[-1] * k + prev_ema * (1 - k)


def calculate_rsi(prices: list, period: int = 14) -> float | None:
    """RSI using Wilder's smoothing method (correct implementation)."""
    if len(prices) < period + 1:
        return None

    changes = [prices[i] - prices[i - 1] for i in range(1, len(prices))]

    # Seed with simple average for first period
    gains = [max(c, 0) for c in changes[-period - 1:-1]]
    losses = [abs(min(c, 0)) for c in changes[-period - 1:-1]]

    avg_gain = sum(gains) / period
    avg_loss = sum(losses) / period

    # Wilder smoothing for the most recent change
    last_change = changes[-1]
    last_gain = max(last_change, 0)
    last_loss = abs(min(last_change, 0))

    avg_gain = (avg_gain * (period - 1) + last_gain) / period
    avg_loss = (avg_loss * (period - 1) + last_loss) / period

    if avg_loss == 0:
        return 100.0
    rs = avg_gain / avg_loss
    return round(100 - (100 / (1 + rs)), 2)


def calculate_atr(highs: list, lows: list, closes: list, period: int = 20) -> float | None:
    """Average True Range — measures candle-level volatility."""
    if len(highs) < period + 1:
        return None

    true_ranges = []
    for i in range(1, len(highs)):
        tr = max(
            highs[i] - lows[i],
            abs(highs[i] - closes[i - 1]),
            abs(lows[i] - closes[i - 1])
        )
        true_ranges.append(tr)

    if len(true_ranges) < period:
        return None

    # Wilder smoothing for ATR
    atr = sum(true_ranges[-period:]) / period
    return round(atr, 5)


def tick_std(ticks: list, period: int) -> float | None:
    """Standard deviation of last N tick prices."""
    if len(ticks) < period:
        return None
    sample = ticks[-period:]
    if len(set(sample)) == 1:
        return 0.0
    return statistics.stdev(sample)


def count_directional_ticks(ticks: list, window: int = 25) -> dict:
    """
    Count how many of the last N ticks moved up vs down.
    Returns: {'up': int, 'down': int, 'flat': int, 'direction': 'UP'|'DOWN'|None}
    """
    if len(ticks) < window + 1:
        return {'up': 0, 'down': 0, 'flat': 0, 'direction': None}

    sample = ticks[-(window + 1):]
    up = down = flat = 0
    for i in range(1, len(sample)):
        diff = sample[i] - sample[i - 1]
        if diff > 0:
            up += 1
        elif diff < 0:
            down += 1
        else:
            flat += 1

    direction = None
    if up >= 20:
        direction = 'UP'
    elif down >= 20:
        direction = 'DOWN'

    return {'up': up, 'down': down, 'flat': flat, 'direction': direction}


def calculate_candle_range(open_: float, high: float, low: float, close: float) -> dict:
    """Returns body, total range, and body ratio for a candle."""
    body = abs(close - open_)
    total_range = high - low
    body_ratio = body / total_range if total_range > 0 else 0
    is_bullish = close > open_
    return {
        'body': body,
        'range': total_range,
        'body_ratio': body_ratio,
        'is_bullish': is_bullish
    }


def average_candle_range(candles: list, period: int = 20) -> float | None:
    """Average range of last N candles. candles = list of (open,high,low,close) tuples."""
    if len(candles) < period:
        return None
    ranges = [c[2] - c[3] if len(c) == 4 else c['high'] - c['low']
              for c in candles[-period:]]
    return sum(ranges) / len(ranges)