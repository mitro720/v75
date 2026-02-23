# main.py — V75 Regime-Based Bot Orchestrator

import sys
import time
import argparse
import config
from modules.connection  import DerivConnection
from modules.strategy    import Strategy
from modules.risk_manager import RiskManager
from modules.execution   import Execution
from modules.streamer    import DataStreamer
from modules.regime      import RegimeDetector
from modules             import indicators

# ─────────────────────────────────────────────────────────────────────────────
# CLI
# ─────────────────────────────────────────────────────────────────────────────
parser = argparse.ArgumentParser(description="V75 Regime-Based Scalping Bot")
parser.add_argument("--paper", action="store_true",
                    help="Paper mode: log signals but don't send real orders")
args = parser.parse_args()

if args.paper:
    config.PAPER_MODE = True

# ─────────────────────────────────────────────────────────────────────────────
# STARTUP BANNER
# ─────────────────────────────────────────────────────────────────────────────
paper_tag = " [PAPER MODE]" if config.PAPER_MODE else " [LIVE]"
print("=" * 60)
print(f"  V75 REGIME-BASED BOT{paper_tag}")
print("=" * 60)
print(f"  Symbol:      {config.SYMBOL}")
print(f"  Risk/Trade:  {config.RISK_PCT * 100:.2f}%")
print(f"  Max Daily:   {config.MAX_DAILY_LOSS_PCT * 100:.0f}% drawdown")
print(f"  Cooldown:    {config.COOLDOWN_SECONDS}s after 2 losses")
print(f"  Max Trades:  {config.MAX_TRADES_PER_DAY}/day")
print(f"  Strategies:  Impulse Exhaustion | Momentum Burst | Liquidity Vacuum")
print("=" * 60)

# ─────────────────────────────────────────────────────────────────────────────
# MODULE INIT
# ─────────────────────────────────────────────────────────────────────────────
connection   = DerivConnection()
strategy     = Strategy()
risk_manager = RiskManager(initial_balance=1000)  # updated on first balance msg
execution    = Execution(connection)
streamer     = DataStreamer()
regime_det   = RegimeDetector()

# Track open contracts for time-stop management
open_contracts: dict = {}   # contract_id → {strategy, max_hold, open_time, direction}
last_signal_time = 0.0
MIN_SIGNAL_GAP   = 10       # seconds between signals (glitch protection)

# ─────────────────────────────────────────────────────────────────────────────
# CALLBACKS
# ─────────────────────────────────────────────────────────────────────────────

def on_tick(price: float, epoch):
    """Called on every raw tick."""
    global last_signal_time

    # Feed regime detector
    regime_det.add_tick(price)
    regime = regime_det.detect()

    # Feed strategy (tick-level: Momentum Burst only)
    signal = strategy.process_tick(price, regime)

    # Broadcast to dashboard
    streamer.push_tick(
        price=price,
        ema=strategy.ema20,
        rsi=None,
        regime=regime,
        ratio=regime_det.ratio
    )

    if signal is None:
        return

    _attempt_trade(signal, price)


def on_candle(o: float, h: float, l: float, c: float, epoch):
    """Called on each completed 5s candle."""
    regime = regime_det.regime

    if regime == "COMPRESSION":
        return  # Bot sleeps — don't even evaluate

    signal = strategy.process_candle(o, h, l, c, regime)
    if signal:
        _attempt_trade(signal, c)


def _attempt_trade(signal, price: float):
    """Risk-gate and execute a signal."""
    global last_signal_time
    now = time.time()

    # Glitch protection — don't fire twice in quick succession
    if now - last_signal_time < MIN_SIGNAL_GAP:
        return

    # Risk gate
    allowed, stake, reason = risk_manager.check_trade_permission(
        score=signal.score,
        risk_distance=signal.risk_distance
    )

    regime_badge = regime_det.regime_badge()
    print(f"\n{regime_badge} | Ratio: {regime_det.ratio:.2f}")
    print(f"  ▶ {signal}")

    if not allowed:
        print(f"  🛡️ BLOCKED: {reason}")
        return

    # Execute
    execution.place_trade(signal.action, stake)
    last_signal_time = now

    # Stamp signal on dashboard
    streamer.push_signal(
        signal_type=signal.action,
        strategy=signal.strategy,
        score=signal.score,
        price=price
    )
    streamer.push_stats(risk_manager.get_stats())


def on_buy_confirm(buy_data: dict):
    """Trade confirmed — register for time-stop tracking."""
    contract_id = buy_data.get("contract_id")
    if not contract_id:
        return

    print(f"  🎫 Contract open: #{contract_id}")

    # Record time of open for time-stop
    open_contracts[contract_id] = {
        "open_time": time.time(),
    }
    execution.register_open_trade(contract_id, buy_data)


def on_contract_update(data: dict):
    """Called when a contract updates or closes."""
    contract_id = data.get("contract_id")
    is_sold     = data.get("is_sold", 0)

    if is_sold == 1:
        profit    = float(data.get("profit", 0))
        direction = data.get("contract_type", "?")

        risk_manager.record_trade_result(
            profit    = profit,
            direction = direction,
            strategy  = "unknown",
            score     = 0
        )
        execution.close_open_trade(contract_id)
        open_contracts.pop(contract_id, None)

        streamer.push_trade_result(
            profit    = profit,
            direction = direction,
            strategy  = "unknown",
            score     = 0
        )
        streamer.push_stats(risk_manager.get_stats())


def on_balance_update(balance: float):
    """Sync risk manager balance to live account."""
    risk_manager.current_balance = balance


# ─────────────────────────────────────────────────────────────────────────────
# WIRE UP & RUN
# ─────────────────────────────────────────────────────────────────────────────
connection.on_tick_callback     = on_tick
connection.on_candle_callback   = on_candle
connection.on_buy_callback      = on_buy_confirm
connection.on_contract_callback = on_contract_update
connection.on_balance_callback  = on_balance_update


def print_session_stats():
    stats = risk_manager.get_stats()
    print("\n" + "=" * 60)
    print("  SESSION SUMMARY")
    print("=" * 60)
    print(f"  Trades:    {stats['trades_today']}")
    print(f"  Wins:      {stats['wins']}  |  Losses: {stats['losses']}")
    print(f"  Win Rate:  {stats['win_rate']}%")
    print(f"  Daily PnL: ${stats['daily_pnl']:.2f}")
    print(f"  Balance:   ${stats['balance']:.2f}")
    print("=" * 60)


if __name__ == "__main__":
    try:
        connection.connect()
        while True:
            time.sleep(1)

            # Time-stop check: force sell overdue open contracts
            now = time.time()
            for cid, info in list(open_contracts.items()):
                age = now - info.get("open_time", now)
                max_hold = config.EXHAUSTION_MAX_HOLD_SEC   # safest upper bound
                if age > max_hold:
                    print(f"  ⏱️ TIME STOP: contract #{cid} held {age:.0f}s")
                    execution.sell_contract(cid, price=0)

    except KeyboardInterrupt:
        print("\n🛑 Bot stopped by user.")
        print_session_stats()
        connection.disconnect()
        sys.exit(0)