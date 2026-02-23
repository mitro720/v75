# modules/strategy.py — 3-Strategy Regime-Based Trading Engine
#
# Strategy 1 — Impulse Exhaustion   (MODERATE regime)
# Strategy 2 — Tick Momentum Burst  (EXPANSION regime)
# Strategy 3 — Liquidity Vacuum     (EXPANSION regime)

import time
from collections import deque
from modules import indicators
import config


class Signal:
    """Represents a trade signal returned by the strategy."""
    def __init__(self, action: str, strategy: str, risk_distance: float,
                 sl_points: float, tp_points: float, score: int, comment: str = ""):
        self.action        = action          # "CALL" or "PUT"
        self.strategy      = strategy        # strategy name
        self.risk_distance = risk_distance   # used for position sizing
        self.sl_points     = sl_points
        self.tp_points     = tp_points
        self.score         = score
        self.comment       = comment
        self.timestamp     = time.time()

    def __str__(self):
        return (f"[{self.strategy}] {self.action} | Score: {self.score} | "
                f"SL: {self.sl_points:.1f}pts | TP: {self.tp_points:.1f}pts | {self.comment}")


class Strategy:
    """
    Regime-based strategy engine. Call process_tick() on every tick.
    Call process_candle() on every completed 5s candle.
    Returns a Signal or None.
    """

    def __init__(self):
        # ── Price history ──────────────────────────────────────────────────
        self.tick_prices   = []          # raw tick prices (trimmed to 250)
        self.candles       = deque(maxlen=30)  # (open, high, low, close) tuples

        # ── Indicator state ────────────────────────────────────────────────
        self.ema20         = None
        self.prev_ema20    = None

        # ── Exhaustion state ───────────────────────────────────────────────
        self._exhaustion_impulse_range = None
        self._exhaustion_direction     = None   # direction of the spike
        self._exhaustion_waiting       = False  # waiting for counter-candle
        self._exhaustion_spike_time    = None

        # ── Vacuum state ───────────────────────────────────────────────────
        self._vacuum_impulse_dir   = None
        self._vacuum_avg_impulse   = None

    # ── Public API ─────────────────────────────────────────────────────────

    def process_tick(self, price: float, regime: str) -> Signal | None:
        """Called on every raw tick. Handles Tick Momentum Burst."""
        self.tick_prices.append(price)
        if len(self.tick_prices) > 260:
            self.tick_prices = self.tick_prices[-260:]

        if regime != "EXPANSION":
            return None

        return self._check_momentum_burst()

    def process_candle(self, o: float, h: float, l: float, c: float,
                       regime: str) -> Signal | None:
        """Called on each completed 5s candle. Handles Exhaustion + Vacuum."""
        # Update EMA
        self.prev_ema20 = self.ema20
        prices_close = [candle[3] for candle in self.candles] + [c]
        self.ema20 = indicators.calculate_ema(prices_close, config.EMA_PERIOD, self.ema20)

        self.candles.append((o, h, l, c))

        if regime == "MODERATE":
            return self._check_exhaustion(o, h, l, c)
        elif regime == "EXPANSION":
            return self._check_liquidity_vacuum()
        return None

    # ── Strategy 1: Impulse Exhaustion ─────────────────────────────────────

    def _check_exhaustion(self, o: float, h: float, l: float, c: float) -> Signal | None:
        highs   = [can[1] for can in self.candles]
        lows    = [can[2] for can in self.candles]
        closes  = [can[3] for can in self.candles]

        atr = indicators.calculate_atr(highs, lows, closes, config.ATR_PERIOD)
        if atr is None or self.ema20 is None:
            return None

        candle_range = h - l

        # Step 1: Detect spike
        if (not self._exhaustion_waiting and
                candle_range > config.EXHAUSTION_RANGE_MULTIPLIER * atr and
                abs(c - self.ema20) > config.EXHAUSTION_EXTENSION_ATR * atr):

            self._exhaustion_impulse_range = candle_range
            self._exhaustion_direction     = "UP" if c > o else "DOWN"
            self._exhaustion_waiting       = True
            self._exhaustion_spike_time    = time.time()
            return None

        # Step 2: Wait for counter-candle
        if self._exhaustion_waiting:
            # Time out
            if time.time() - self._exhaustion_spike_time > config.EXHAUSTION_MAX_HOLD_SEC:
                self._reset_exhaustion()
                return None

            # Counter-candle: first candle opposite to spike
            is_counter = (
                (self._exhaustion_direction == "UP" and c < o) or
                (self._exhaustion_direction == "DOWN" and c > o)
            )
            if is_counter:
                action = "PUT" if self._exhaustion_direction == "UP" else "CALL"
                impulse = self._exhaustion_impulse_range
                sl_pts  = impulse * config.EXHAUSTION_SL_RATIO
                tp_pts  = impulse * config.EXHAUSTION_TP_RATIO

                score = self._score_exhaustion(atr, candle_range, impulse)
                self._reset_exhaustion()

                if score >= 6:
                    return Signal(
                        action=action,
                        strategy="Impulse Exhaustion",
                        risk_distance=sl_pts,
                        sl_points=sl_pts,
                        tp_points=tp_pts,
                        score=score,
                        comment=f"ATR={atr:.2f}, Spike={impulse:.2f}"
                    )
        return None

    def _score_exhaustion(self, atr, current_range, impulse_range) -> int:
        score = 0
        if impulse_range > config.EXHAUSTION_RANGE_MULTIPLIER * atr:
            score += 3
        if current_range / atr < 0.5:    # counter-candle is small (clean exhaustion)
            score += 2
        if self.ema20 and abs(self.tick_prices[-1] - self.ema20) > 1.5 * atr:
            score += 2
        score += 1  # passing the time filter
        return score

    def _reset_exhaustion(self):
        self._exhaustion_waiting       = False
        self._exhaustion_impulse_range = None
        self._exhaustion_direction     = None
        self._exhaustion_spike_time    = None

    # ── Strategy 2: Tick Momentum Burst ────────────────────────────────────

    def _check_momentum_burst(self) -> Signal | None:
        result = indicators.count_directional_ticks(
            self.tick_prices, config.BURST_TICK_WINDOW
        )
        direction = result['direction']
        if direction is None:
            return None

        action    = "CALL" if direction == "UP" else "PUT"
        sl_pts    = config.BURST_SL_POINTS
        tp_pts    = config.BURST_TP_POINTS
        score     = 6 + (1 if result[direction.lower()] >= 22 else 0)  # 6 or 7

        return Signal(
            action=action,
            strategy="Momentum Burst",
            risk_distance=sl_pts,
            sl_points=sl_pts,
            tp_points=tp_pts,
            score=score,
            comment=f"{result[direction.lower()]}/{config.BURST_TICK_WINDOW} ticks {direction}"
        )

    # ── Strategy 3: Liquidity Vacuum ───────────────────────────────────────

    def _check_liquidity_vacuum(self) -> Signal | None:
        n = config.VACUUM_IMPULSE_CANDLES
        if len(self.candles) < n + 2:
            return None

        candle_list  = list(self.candles)
        recent       = candle_list[-(n + 1):]  # last n+1 candles
        impulse_cands = recent[:n]             # first n = the impulse
        inside_candle = recent[n]              # last one = inside bar

        # Compute average range of all candles except inside
        highs  = [can[1] for can in candle_list]
        lows   = [can[2] for can in candle_list]
        avg_r  = sum(h - l for h, l in zip(highs[-n - 10:-1], lows[-n - 10:-1])) / (n + 9)

        # Check: first n candles are all large impulse candles
        all_large = all(
            (ic[1] - ic[2]) > config.VACUUM_IMPULSE_MULTIPLIER * avg_r
            for ic in impulse_cands
        )
        if not all_large:
            return None

        # Check: inside bar is small
        inside_range = inside_candle[1] - inside_candle[2]
        if inside_range >= config.VACUUM_INSIDE_BAR_RATIO * avg_r:
            return None

        # Direction: majority direction of impulse candles
        bullish_count = sum(1 for ic in impulse_cands if ic[3] > ic[0])
        action        = "CALL" if bullish_count >= (n // 2 + 1) else "PUT"

        avg_impulse = sum(ic[1] - ic[2] for ic in impulse_cands) / n
        sl_pts      = inside_range if inside_range > 0 else avg_r * 0.5
        tp_pts      = avg_impulse * config.VACUUM_TP_RATIO

        return Signal(
            action=action,
            strategy="Liquidity Vacuum",
            risk_distance=sl_pts,
            sl_points=sl_pts,
            tp_points=tp_pts,
            score=8,
            comment=f"InsideBar={inside_range:.2f}, AvgImpulse={avg_impulse:.2f}"
        )