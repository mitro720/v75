# config.py — Central configuration for V75 Regime-Based Bot
import os
from dotenv import load_dotenv

load_dotenv()

# ─────────────────────────────────────────────
# AUTHENTICATION
# ─────────────────────────────────────────────
API_TOKEN = os.getenv("API_TOKEN", "YOUR_DEMO_TOKEN_HERE")
APP_ID    = 1089
SYMBOL    = "R_75"
PAPER_MODE = os.getenv("PAPER_MODE", "false").lower() == "true"

# ─────────────────────────────────────────────
# CONNECTION
# ─────────────────────────────────────────────
WS_URL            = f"wss://ws.binaryws.com/websockets/v3?app_id={APP_ID}"
HEARTBEAT_SECONDS = 25
RECONNECT_DELAY   = 5
TIMEOUT_SECONDS   = 20

# ─────────────────────────────────────────────
# REGIME DETECTION
# ─────────────────────────────────────────────
REGIME_SHORT_WINDOW  = 30    # ticks
REGIME_LONG_WINDOW   = 200   # ticks
REGIME_COMPRESSION_THRESHOLD = 1.2   # below → no trade
REGIME_EXPANSION_THRESHOLD   = 2.0   # above → Burst / Vacuum strategy

# ─────────────────────────────────────────────
# INDICATORS
# ─────────────────────────────────────────────
ATR_PERIOD        = 20
EMA_PERIOD        = 20
RSI_PERIOD        = 14
CANDLE_GRANULARITY = 60  # seconds per candle (Deriv supports: 60,120,180,300,600,900,1800,3600...)

# ─────────────────────────────────────────────
# STRATEGY PARAMETERS
# ─────────────────────────────────────────────

# Strategy 1 — Impulse Exhaustion (MODERATE regime)
EXHAUSTION_RANGE_MULTIPLIER = 2.2   # current range must be > 2.2× ATR20
EXHAUSTION_EXTENSION_ATR    = 1.8   # price must be > 1.8 ATR from EMA
EXHAUSTION_TP_RATIO         = 1.3   # TP = 1.3× impulse
EXHAUSTION_SL_RATIO         = 1.0   # SL = 1.0× impulse
EXHAUSTION_MAX_HOLD_SEC     = 90    # force close at 90s

# Strategy 2 — Tick Momentum Burst (EXPANSION regime)
BURST_TICK_WINDOW           = 25    # count last N ticks
BURST_DIRECTIONAL_THRESHOLD = 20    # ≥ 20 of 25 must be in same direction
BURST_TP_POINTS             = 10.0  # fixed TP in index points
BURST_SL_POINTS             = 6.0   # fixed SL in index points
BURST_MAX_HOLD_SEC          = 20    # force close at 20s

# Strategy 3 — Liquidity Vacuum (EXPANSION regime)
VACUUM_IMPULSE_CANDLES      = 3     # consecutive large candles required
VACUUM_IMPULSE_MULTIPLIER   = 2.0   # each must be > 2× avg range
VACUUM_INSIDE_BAR_RATIO     = 0.5   # 4th candle range < 0.5× avg range
VACUUM_TP_RATIO             = 1.5   # TP = 1.5× avg impulse range
VACUUM_MAX_HOLD_SEC         = 60    # force close at 60s

# ─────────────────────────────────────────────
# RISK MANAGEMENT
# ─────────────────────────────────────────────
RISK_PCT                = 0.005   # 0.5% of balance per trade
REDUCED_RISK_PCT        = 0.0025  # 0.25% after consecutive losses
MAX_DAILY_LOSS_PCT      = 0.03    # 3% daily drawdown → session stop
MAX_CONSECUTIVE_LOSSES  = 3       # hard stop after N losses in a row
COOLDOWN_SECONDS        = 180     # 3-minute cooldown after 2 losses
MAX_TRADES_PER_DAY      = 30
MIN_STAKE               = 0.35    # Deriv minimum stake
MAX_STAKE               = 50.0    # safety cap per trade

# ─────────────────────────────────────────────
# TRADE EXECUTION
# ─────────────────────────────────────────────
DEFAULT_DURATION      = 5    # contract duration
DEFAULT_DURATION_UNIT = "m"  # 'm' = minutes, 't' = ticks

# ─────────────────────────────────────────────
# LOGGING
# ─────────────────────────────────────────────
TRADES_LOG_FILE = "trades_log.json"