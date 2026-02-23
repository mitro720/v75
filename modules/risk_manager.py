# modules/risk_manager.py — Risk gatekeeper with % position sizing and session tracking

import time
import json
import os
import config


class RiskManager:
    """
    Controls trade permission, position sizing, and session-level risk.

    Checks:
      1. Cooldown period (after consecutive losses)
      2. Daily loss limit (% of starting balance)
      3. Max consecutive losses (hard stop)
      4. Max trades per day
      5. Score gate (minimum signal quality)
    """

    def __init__(self, initial_balance: float):
        self.initial_balance    = initial_balance
        self.current_balance    = initial_balance
        self.daily_pnl          = 0.0
        self.consecutive_losses = 0
        self.trades_today       = 0
        self.wins               = 0
        self.losses             = 0
        self.cooldown_until     = 0.0
        self.session_stopped    = False
        self.trade_log          = []   # in-memory; also written to JSON

        # Load existing log if present
        if os.path.exists(config.TRADES_LOG_FILE):
            try:
                with open(config.TRADES_LOG_FILE, "r") as f:
                    self.trade_log = json.load(f)
            except Exception:
                self.trade_log = []

    # ── Permission ────────────────────────────────────────────────────────────

    def check_trade_permission(self, score: int = 0, risk_distance: float = 0):
        """
        Returns:
          (allowed: bool, stake: float, reason: str)
        """
        now = time.time()

        if self.session_stopped:
            return False, 0, "🛑 Session stopped — daily loss or max loss limit hit"

        # 1. Cooldown
        if now < self.cooldown_until:
            remain = int(self.cooldown_until - now)
            return False, 0, f"❄️ Cooling Down ({remain}s remaining)"

        # 2. Daily loss limit
        max_loss = self.initial_balance * config.MAX_DAILY_LOSS_PCT
        if self.daily_pnl <= -max_loss:
            self.session_stopped = True
            return False, 0, f"💀 Daily loss limit hit (${abs(self.daily_pnl):.2f})"

        # 3. Consecutive losses hard stop
        if self.consecutive_losses >= config.MAX_CONSECUTIVE_LOSSES:
            self.session_stopped = True
            return False, 0, f"💀 {self.consecutive_losses} consecutive losses — session stopped"

        # 4. Max trades
        if self.trades_today >= config.MAX_TRADES_PER_DAY:
            return False, 0, f"📵 Max {config.MAX_TRADES_PER_DAY} trades/day reached"

        # 5. Compute stake
        stake = self._calculate_stake(risk_distance)
        if stake <= 0:
            return False, 0, "⚠️ Cannot calculate valid stake"

        return True, stake, "✅ Risk check passed"

    def _calculate_stake(self, risk_distance: float) -> float:
        """% risk per trade. Falls back to min stake if distance is zero."""
        risk_pct = (
            config.REDUCED_RISK_PCT
            if self.consecutive_losses >= 2
            else config.RISK_PCT
        )
        risk_amount = self.current_balance * risk_pct

        if risk_distance > 0:
            stake = risk_amount / risk_distance
        else:
            stake = risk_amount  # fallback — fixed risk amount as stake

        stake = max(stake, config.MIN_STAKE)
        stake = min(stake, config.MAX_STAKE)
        return round(stake, 2)

    # ── Recording ─────────────────────────────────────────────────────────────

    def record_trade_result(self, profit: float, direction: str,
                            strategy: str, score: int):
        """Call after every trade closes. Updates all counters."""
        self.trades_today   += 1
        self.daily_pnl      += profit
        self.current_balance += profit

        entry = {
            "timestamp":  time.strftime("%Y-%m-%dT%H:%M:%S"),
            "strategy":   strategy,
            "direction":  direction,
            "score":      score,
            "profit":     round(profit, 2),
            "balance":    round(self.current_balance, 2),
            "result":     "WIN" if profit > 0 else "LOSS"
        }
        self.trade_log.append(entry)
        self._save_log()

        if profit > 0:
            self.wins += 1
            self.consecutive_losses = 0
            print(f"💰 WIN  +${profit:.2f} | Balance: ${self.current_balance:.2f} | "
                  f"Daily PnL: ${self.daily_pnl:.2f}")
        else:
            self.losses += 1
            self.consecutive_losses += 1
            print(f"💸 LOSS ${profit:.2f} | Balance: ${self.current_balance:.2f} | "
                  f"Daily PnL: ${self.daily_pnl:.2f}")

            if self.consecutive_losses == 2:
                self.cooldown_until = time.time() + config.COOLDOWN_SECONDS
                print(f"⚠️ 2 losses in a row — cooling down {config.COOLDOWN_SECONDS}s")

    def _save_log(self):
        try:
            with open(config.TRADES_LOG_FILE, "w") as f:
                json.dump(self.trade_log, f, indent=2)
        except Exception as e:
            print(f"⚠️ Could not save trade log: {e}")

    # ── Stats ─────────────────────────────────────────────────────────────────

    def get_stats(self) -> dict:
        total = self.wins + self.losses
        win_rate = (self.wins / total * 100) if total > 0 else 0.0
        in_cooldown = time.time() < self.cooldown_until
        cooldown_remain = max(0, int(self.cooldown_until - time.time()))

        return {
            "balance":          round(self.current_balance, 2),
            "daily_pnl":        round(self.daily_pnl, 2),
            "trades_today":     self.trades_today,
            "wins":             self.wins,
            "losses":           self.losses,
            "win_rate":         round(win_rate, 1),
            "consecutive_losses": self.consecutive_losses,
            "in_cooldown":      in_cooldown,
            "cooldown_remain":  cooldown_remain,
            "session_stopped":  self.session_stopped,
        }