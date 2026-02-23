# modules/regime.py — Volatility Regime Detector for V75
# Detects whether the market is in: COMPRESSION | MODERATE | EXPANSION

import statistics
import config


class RegimeDetector:
    """
    Computes volatility_ratio = std(last 30 ticks) / std(last 200 ticks)

    Regimes:
      COMPRESSION : ratio < 1.2  → do nothing, bot sleeps
      MODERATE    : 1.2 ≤ ratio < 2.0 → Impulse Exhaustion strategy
      EXPANSION   : ratio ≥ 2.0  → Liquidity Vacuum / Tick Momentum Burst
    """

    def __init__(self):
        self.tick_buffer = []   # raw price ticks, unbounded (we slice)
        self.current_regime = "COMPRESSION"
        self.current_ratio  = 0.0

    def add_tick(self, price: float):
        """Feed every incoming tick price."""
        self.tick_buffer.append(price)
        # Trim to max we need + buffer
        max_keep = config.REGIME_LONG_WINDOW + 50
        if len(self.tick_buffer) > max_keep:
            self.tick_buffer = self.tick_buffer[-max_keep:]

    def detect(self) -> str:
        """Compute ratio and classify regime. Returns regime string."""
        buf = self.tick_buffer
        short = config.REGIME_SHORT_WINDOW
        long  = config.REGIME_LONG_WINDOW

        if len(buf) < long:
            self.current_regime = "COMPRESSION"
            self.current_ratio  = 0.0
            return self.current_regime

        try:
            std_short = statistics.stdev(buf[-short:])
            std_long  = statistics.stdev(buf[-long:])
        except statistics.StatisticsError:
            self.current_regime = "COMPRESSION"
            self.current_ratio  = 0.0
            return self.current_regime

        if std_long == 0:
            self.current_regime = "COMPRESSION"
            self.current_ratio  = 0.0
            return self.current_regime

        ratio = std_short / std_long
        self.current_ratio = round(ratio, 3)

        if ratio < config.REGIME_COMPRESSION_THRESHOLD:
            self.current_regime = "COMPRESSION"
        elif ratio < config.REGIME_EXPANSION_THRESHOLD:
            self.current_regime = "MODERATE"
        else:
            self.current_regime = "EXPANSION"

        return self.current_regime

    @property
    def ratio(self) -> float:
        return self.current_ratio

    @property
    def regime(self) -> str:
        return self.current_regime

    def regime_badge(self) -> str:
        badges = {
            "COMPRESSION": "🔴 COMPRESSION",
            "MODERATE":    "🟡 MODERATE",
            "EXPANSION":   "🟢 EXPANSION",
        }
        return badges.get(self.current_regime, "❓ UNKNOWN")
