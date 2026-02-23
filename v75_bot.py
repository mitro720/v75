# V75 Trading Bot - Complete Implementation
# Ultra-fast scalping system with self-adjustment

import asyncio
import json
import time
from collections import deque
from datetime import datetime
from typing import Dict, List, Optional, Tuple
import statistics

# ============================================================================
# CONFIGURATION
# ============================================================================

class Config:
    """All bot thresholds and settings"""
    
    # API Configuration
    DERIV_APP_ID = "1089"
    DERIV_API_TOKEN = "fWIWpzbSaNVsuPT"
    SYMBOL = "R_75"  # Volatility 75 Index
    
    # Volatility Thresholds
    VOLATILITY_EXPANSION_RATIO = 1.8
    MIN_CANDLE_RANGE = 0.3
    VOLATILITY_WINDOW = 20  # candles
    
    # Momentum Thresholds
    MIN_TICKS_PER_SECOND = 3
    MIN_PRICE_SPEED = 0.5  # points per second
    MIN_CONSECUTIVE_CANDLES = 2
    
    # Impulse Thresholds
    IMPULSE_BODY_MULTIPLIER = 2.5
    MIN_BODY_RATIO = 0.70  # 70% body vs total
    CLOSE_POSITION_THRESHOLD = 0.15  # within 15% of high/low
    
    # Pullback Thresholds
    MAX_PULLBACK_DEPTH = 0.50  # 50% of impulse
    MAX_PULLBACK_SIZE_RATIO = 0.40  # 40% of impulse candle
    MAX_PULLBACK_DURATION = 5  # seconds
    
    # Risk Management
    RISK_PER_TRADE = 0.005  # 0.5%
    REDUCED_RISK = 0.0025  # 0.25% after losses
    MAX_DAILY_LOSS = 0.03  # 3%
    MAX_CONSECUTIVE_LOSSES = 3
    MAX_TRADES_PER_DAY = 30
    COOLDOWN_AFTER_2_LOSSES = 180  # 3 minutes in seconds
    
    # Trade Management
    TP_MULTIPLIER = 1.5  # 1.5x impulse or 2R
    SL_RATIO = 1.0  # 1R
    MAX_TRADE_DURATION = 30  # seconds
    MOVE_TO_BE_AT = 1.0  # Move to breakeven at +1R
    
    # Scoring System (Optional)
    USE_SCORING = True
    MIN_SCORE_NORMAL = 7
    MIN_SCORE_DRAWDOWN = 8
    DRAWDOWN_THRESHOLD = 0.05  # 5%
    
    # Self-Adjustment
    WIN_RATE_WINDOW = 20  # last N trades
    WIN_RATE_THRESHOLD_LOW = 0.45
    WIN_RATE_THRESHOLD_NORMAL = 0.55


# ============================================================================
# DATA STRUCTURES
# ============================================================================

class Candle:
    def __init__(self, open_price, high, low, close, timestamp):
        self.open = open_price
        self.high = high
        self.low = low
        self.close = close
        self.timestamp = timestamp
        self.body = abs(close - open_price)
        self.total_range = high - low
        self.body_ratio = self.body / self.total_range if self.total_range > 0 else 0
        self.is_bullish = close > open_price
        
    def close_position(self):
        """How close is the close to high/low (0 = at extreme, 1 = at opposite)"""
        if self.is_bullish:
            return (self.high - self.close) / self.total_range if self.total_range > 0 else 0
        else:
            return (self.close - self.low) / self.total_range if self.total_range > 0 else 0


class Signal:
    def __init__(self, direction, entry_price, stop_loss, take_profit, score, reason):
        self.direction = direction  # 'CALL' or 'PUT'
        self.entry_price = entry_price
        self.stop_loss = stop_loss
        self.take_profit = take_profit
        self.score = score
        self.reason = reason
        self.timestamp = time.time()


class Trade:
    def __init__(self, signal: Signal, position_size):
        self.signal = signal
        self.entry_price = signal.entry_price
        self.entry_time = time.time()
        self.position_size = position_size
        self.exit_price = None
        self.exit_time = None
        self.result = None  # 'WIN' or 'LOSS'
        self.r_multiple = None
        self.pnl = None


# ============================================================================
# METRICS ENGINE
# ============================================================================

class MetricsEngine:
    """Calculate all market metrics"""
    
    @staticmethod
    def calculate_volatility_metrics(candles: List[Candle]) -> Dict:
        """Calculate volatility expansion and range metrics"""
        if len(candles) < Config.VOLATILITY_WINDOW:
            return {'active': False, 'ratio': 0}
        
        recent_candles = candles[-Config.VOLATILITY_WINDOW:]
        avg_range = statistics.mean([c.total_range for c in recent_candles])
        current_range = candles[-1].total_range
        
        expansion_ratio = current_range / avg_range if avg_range > 0 else 0
        
        return {
            'active': (expansion_ratio >= Config.VOLATILITY_EXPANSION_RATIO and 
                      current_range >= Config.MIN_CANDLE_RANGE),
            'ratio': expansion_ratio,
            'current_range': current_range,
            'avg_range': avg_range
        }
    
    @staticmethod
    def calculate_momentum_metrics(candles: List[Candle]) -> Dict:
        """Calculate momentum and directional strength"""
        if len(candles) < 5:
            return {'strong': False, 'direction': None}
        
        recent = candles[-5:]
        consecutive_bullish = sum(1 for c in recent if c.is_bullish)
        consecutive_bearish = sum(1 for c in recent if not c.is_bullish)
        
        # Check for price acceleration
        price_changes = [abs(candles[i].close - candles[i-1].close) 
                        for i in range(-3, 0)]
        accelerating = len(price_changes) >= 2 and price_changes[-1] > price_changes[0]
        
        if consecutive_bullish >= Config.MIN_CONSECUTIVE_CANDLES:
            return {'strong': True, 'direction': 'CALL', 'accelerating': accelerating}
        elif consecutive_bearish >= Config.MIN_CONSECUTIVE_CANDLES:
            return {'strong': True, 'direction': 'PUT', 'accelerating': accelerating}
        
        return {'strong': False, 'direction': None, 'accelerating': False}
    
    @staticmethod
    def detect_impulse(candles: List[Candle]) -> Optional[Dict]:
        """Detect strong impulse candle"""
        if len(candles) < 15:
            return None
        
        current = candles[-1]
        recent = candles[-15:-1]
        avg_body = statistics.mean([c.body for c in recent])
        
        # Check impulse criteria
        is_large = current.body >= (avg_body * Config.IMPULSE_BODY_MULTIPLIER)
        has_strong_body = current.body_ratio >= Config.MIN_BODY_RATIO
        close_at_extreme = current.close_position() <= Config.CLOSE_POSITION_THRESHOLD
        
        if is_large and has_strong_body and close_at_extreme:
            return {
                'detected': True,
                'direction': 'CALL' if current.is_bullish else 'PUT',
                'candle': current,
                'strength': current.body / avg_body
            }
        
        return None
    
    @staticmethod
    def evaluate_pullback(impulse_candle: Candle, pullback_candles: List[Candle]) -> Dict:
        """Evaluate if pullback is clean and weak"""
        if not pullback_candles:
            return {'valid': False, 'reason': 'no_pullback'}
        
        impulse_size = impulse_candle.body
        pullback_total = sum([c.body for c in pullback_candles])
        pullback_depth = pullback_total / impulse_size if impulse_size > 0 else 0
        
        # Check criteria
        depth_ok = pullback_depth <= Config.MAX_PULLBACK_DEPTH
        size_ok = all(c.body <= impulse_size * Config.MAX_PULLBACK_SIZE_RATIO 
                     for c in pullback_candles)
        duration_ok = len(pullback_candles) <= Config.MAX_PULLBACK_DURATION
        
        return {
            'valid': depth_ok and size_ok and duration_ok,
            'depth': pullback_depth,
            'duration': len(pullback_candles)
        }
    
    @staticmethod
    def check_structure(candles: List[Candle], direction: str) -> Dict:
        """Check micro-structure integrity"""
        if len(candles) < 30:
            return {'intact': False}
        
        recent = candles[-30:]
        highs = [c.high for c in recent]
        lows = [c.low for c in recent]
        
        if direction == 'CALL':
            # Check for higher highs and higher lows
            higher_high = highs[-1] > max(highs[-10:-1])
            higher_low = lows[-1] > min(lows[-10:-1])
            intact = higher_high or higher_low
        else:
            # Check for lower highs and lower lows
            lower_high = highs[-1] < min(highs[-10:-1])
            lower_low = lows[-1] < max(lows[-10:-1])
            intact = lower_high or lower_low
        
        return {
            'intact': intact,
            'direction': direction
        }


# ============================================================================
# SIGNAL DETECTOR
# ============================================================================

class SignalDetector:
    """Main signal detection logic - implements the flowchart"""
    
    def __init__(self):
        self.impulse_candle = None
        self.impulse_detected_at = None
        self.pullback_candles = []
        self.last_check_time = time.time()
    
    def check_for_signal(self, candles: List[Candle], risk_manager) -> Optional[Signal]:
        """Full flowchart implementation"""
        
        if len(candles) < 30:
            return None
        
        # 1. VOLATILITY CHECK
        vol_metrics = MetricsEngine.calculate_volatility_metrics(candles)
        if not vol_metrics['active']:
            return None
        
        # 2. MOMENTUM CHECK
        momentum = MetricsEngine.calculate_momentum_metrics(candles)
        if not momentum['strong']:
            return None
        
        # 3. IMPULSE DETECTION
        impulse = MetricsEngine.detect_impulse(candles)
        if impulse and impulse['detected']:
            self.impulse_candle = impulse['candle']
            self.impulse_detected_at = time.time()
            self.pullback_candles = []
            return None  # Wait for pullback
        
        # 4. PULLBACK EVALUATION
        if self.impulse_candle:
            time_since_impulse = time.time() - self.impulse_detected_at
            if time_since_impulse > Config.MAX_PULLBACK_DURATION:
                self.impulse_candle = None  # Timeout
                return None
            
            # Track pullback candles
            current = candles[-1]
            if (self.impulse_candle.is_bullish and current.close < self.impulse_candle.close) or \
               (not self.impulse_candle.is_bullish and current.close > self.impulse_candle.close):
                self.pullback_candles.append(current)
            
            # Evaluate pullback quality
            if self.pullback_candles:
                pullback = MetricsEngine.evaluate_pullback(
                    self.impulse_candle, 
                    self.pullback_candles
                )
                
                if not pullback['valid']:
                    self.impulse_candle = None  # Bad pullback
                    return None
                
                # 5. STRUCTURE CHECK
                direction = 'CALL' if self.impulse_candle.is_bullish else 'PUT'
                structure = MetricsEngine.check_structure(candles, direction)
                
                if not structure['intact']:
                    self.impulse_candle = None
                    return None
                
                # 6. RISK PERMISSION CHECK
                if not risk_manager.is_trading_allowed():
                    return None
                
                # 7. ENTRY TRIGGER - Check for continuation
                if len(self.pullback_candles) >= 2:
                    latest = candles[-1]
                    vol_expanding = vol_metrics['ratio'] >= 1.3
                    momentum_resuming = (direction == 'CALL' and latest.is_bullish) or \
                                      (direction == 'PUT' and not latest.is_bullish)
                    
                    if vol_expanding and momentum_resuming:
                        # Calculate TP/SL
                        entry = latest.close
                        impulse_size = self.impulse_candle.body
                        
                        if direction == 'CALL':
                            sl = entry - (impulse_size * Config.SL_RATIO)
                            tp = entry + (impulse_size * Config.TP_MULTIPLIER)
                        else:
                            sl = entry + (impulse_size * Config.SL_RATIO)
                            tp = entry - (impulse_size * Config.TP_MULTIPLIER)
                        
                        # Calculate score
                        score = self._calculate_score(vol_metrics, momentum, pullback, structure)
                        
                        # Reset for next signal
                        self.impulse_candle = None
                        self.pullback_candles = []
                        
                        return Signal(
                            direction=direction,
                            entry_price=entry,
                            stop_loss=sl,
                            take_profit=tp,
                            score=score,
                            reason=f"Impulse continuation setup, Score: {score}/10"
                        )
        
        return None
    
    def _calculate_score(self, vol, momentum, pullback, structure) -> int:
        """Calculate confidence score"""
        score = 0
        
        # Volatility (0-2 points)
        if vol['ratio'] >= 2.0:
            score += 2
        elif vol['ratio'] >= Config.VOLATILITY_EXPANSION_RATIO:
            score += 2
        
        # Impulse strength (0-2 points)
        score += 2  # Already confirmed by detection
        
        # Pullback quality (0-2 points)
        if pullback['valid'] and pullback['depth'] <= 0.38:  # Fibonacci 0.382
            score += 2
        elif pullback['valid']:
            score += 1
        
        # Structure (0-1 point)
        if structure['intact']:
            score += 1
        
        # Risk permission (0-2 points)
        score += 2  # Already checked
        
        # Execution environment (0-1 point)
        score += 1  # Assume clean for now
        
        return min(score, 10)


# ============================================================================
# RISK MANAGER
# ============================================================================

class RiskManager:
    """Handles all risk control and permissions"""
    
    def __init__(self, initial_balance: float):
        self.initial_balance = initial_balance
        self.current_balance = initial_balance
        self.daily_pnl = 0
        self.consecutive_losses = 0
        self.trades_today = 0
        self.last_loss_time = None
        self.in_cooldown = False
        self.session_stopped = False
        self.trade_history = deque(maxlen=Config.WIN_RATE_WINDOW)
    
    def is_trading_allowed(self) -> bool:
        """Check if trading is permitted"""
        
        # Check daily loss limit
        if abs(self.daily_pnl) >= self.current_balance * Config.MAX_DAILY_LOSS:
            self.session_stopped = True
            return False
        
        # Check consecutive losses
        if self.consecutive_losses >= Config.MAX_CONSECUTIVE_LOSSES:
            self.session_stopped = True
            return False
        
        # Check max trades
        if self.trades_today >= Config.MAX_TRADES_PER_DAY:
            return False
        
        # Check cooldown
        if self.in_cooldown:
            if time.time() - self.last_loss_time >= Config.COOLDOWN_AFTER_2_LOSSES:
                self.in_cooldown = False
            else:
                return False
        
        return not self.session_stopped
    
    def calculate_position_size(self, signal: Signal) -> float:
        """Calculate position size based on risk"""
        risk_amount = self.current_balance * self.get_current_risk()
        risk_distance = abs(signal.entry_price - signal.stop_loss)
        
        if risk_distance == 0:
            return 0
        
        position_size = risk_amount / risk_distance
        return round(position_size, 2)
    
    def get_current_risk(self) -> float:
        """Get current risk % based on performance"""
        if self.consecutive_losses >= 2:
            return Config.REDUCED_RISK
        
        # Check win rate
        if len(self.trade_history) >= 10:
            win_rate = sum(1 for t in self.trade_history if t.result == 'WIN') / len(self.trade_history)
            if win_rate < Config.WIN_RATE_THRESHOLD_LOW:
                return Config.REDUCED_RISK
        
        return Config.RISK_PER_TRADE
    
    def record_trade(self, trade: Trade):
        """Record trade result and update stats"""
        self.trades_today += 1
        self.trade_history.append(trade)
        
        if trade.result == 'WIN':
            self.consecutive_losses = 0
            self.current_balance += trade.pnl
            self.daily_pnl += trade.pnl
        else:
            self.consecutive_losses += 1
            self.current_balance += trade.pnl  # PNL is negative
            self.daily_pnl += trade.pnl
            
            # Trigger cooldown after 2 losses
            if self.consecutive_losses == 2:
                self.in_cooldown = True
                self.last_loss_time = time.time()
    
    def get_min_score(self) -> int:
        """Get minimum score threshold based on drawdown"""
        drawdown = (self.initial_balance - self.current_balance) / self.initial_balance
        
        if drawdown >= Config.DRAWDOWN_THRESHOLD:
            return Config.MIN_SCORE_DRAWDOWN
        return Config.MIN_SCORE_NORMAL


# ============================================================================
# TRADE LOGGER
# ============================================================================

class TradeLogger:
    """Log all trades and performance metrics"""
    
    def __init__(self):
        self.trades = []
        self.log_file = f"v75_bot_log_{datetime.now().strftime('%Y%m%d_%H%M%S')}.json"
    
    def log_trade(self, trade: Trade, market_state: Dict):
        """Log complete trade data"""
        log_entry = {
            'timestamp': datetime.fromtimestamp(trade.entry_time).isoformat(),
            'direction': trade.signal.direction,
            'entry_price': trade.entry_price,
            'exit_price': trade.exit_price,
            'sl': trade.signal.stop_loss,
            'tp': trade.signal.take_profit,
            'score': trade.signal.score,
            'reason': trade.signal.reason,
            'result': trade.result,
            'r_multiple': trade.r_multiple,
            'pnl': trade.pnl,
            'duration': trade.exit_time - trade.entry_time,
            'market_state': market_state
        }
        
        self.trades.append(log_entry)
        
        # Save to file
        with open(self.log_file, 'w') as f:
            json.dump(self.trades, f, indent=2)
        
        print(f"[TRADE LOG] {trade.result} | {trade.signal.direction} | "
              f"R: {trade.r_multiple:.2f} | PNL: ${trade.pnl:.2f}")
    
    def get_stats(self) -> Dict:
        """Calculate performance statistics"""
        if not self.trades:
            return {}
        
        wins = [t for t in self.trades if t['result'] == 'WIN']
        losses = [t for t in self.trades if t['result'] == 'LOSS']
        
        return {
            'total_trades': len(self.trades),
            'wins': len(wins),
            'losses': len(losses),
            'win_rate': len(wins) / len(self.trades),
            'avg_r': statistics.mean([t['r_multiple'] for t in self.trades]),
            'total_pnl': sum([t['pnl'] for t in self.trades]),
        }


# ============================================================================
# MAIN BOT
# ============================================================================

class V75TradingBot:
    """Main bot orchestrator"""
    
    def __init__(self, initial_balance: float = 1000):
        self.candles = deque(maxlen=50)
        self.signal_detector = SignalDetector()
        self.risk_manager = RiskManager(initial_balance)
        self.logger = TradeLogger()
        self.active_trade = None
        self.running = True
        
        print(f"[BOT] Initialized with ${initial_balance}")
        print(f"[BOT] Risk per trade: {Config.RISK_PER_TRADE*100}%")
        print(f"[BOT] Max daily loss: {Config.MAX_DAILY_LOSS*100}%")
    
    def process_tick(self, tick_data: Dict):
        """Process incoming tick data"""
        # In real implementation, this would aggregate ticks into 1s candles
        # For demo, we'll simulate candle creation
        
        candle = Candle(
            open_price=tick_data['open'],
            high=tick_data['high'],
            low=tick_data['low'],
            close=tick_data['close'],
            timestamp=tick_data['timestamp']
        )
        
        self.candles.append(candle)
        
        # Manage active trade
        if self.active_trade:
            self.manage_trade(candle)
            return
        
        # Look for new signals
        if len(self.candles) >= 30:
            signal = self.signal_detector.check_for_signal(
                list(self.candles),
                self.risk_manager
            )
            
            if signal:
                # Check score threshold
                min_score = self.risk_manager.get_min_score()
                if Config.USE_SCORING and signal.score < min_score:
                    print(f"[SKIP] Score {signal.score} < {min_score}")
                    return
                
                self.execute_trade(signal)
    
    def execute_trade(self, signal: Signal):
        """Execute a new trade"""
        position_size = self.risk_manager.calculate_position_size(signal)
        
        if position_size <= 0:
            return
        
        self.active_trade = Trade(signal, position_size)
        print(f"\n[ENTRY] {signal.direction} at {signal.entry_price:.2f}")
        print(f"        SL: {signal.stop_loss:.2f} | TP: {signal.take_profit:.2f}")
        print(f"        Score: {signal.score}/10 | Size: {position_size}")
    
    def manage_trade(self, current_candle: Candle):
        """Manage open trade"""
        trade = self.active_trade
        current_price = current_candle.close
        
        # Check TP
        if trade.signal.direction == 'CALL' and current_price >= trade.signal.take_profit:
            self.close_trade(current_price, 'TP_HIT')
            return
        
        if trade.signal.direction == 'PUT' and current_price <= trade.signal.take_profit:
            self.close_trade(current_price, 'TP_HIT')
            return
        
        # Check SL
        if trade.signal.direction == 'CALL' and current_price <= trade.signal.stop_loss:
            self.close_trade(current_price, 'SL_HIT')
            return
        
        if trade.signal.direction == 'PUT' and current_price >= trade.signal.stop_loss:
            self.close_trade(current_price, 'SL_HIT')
            return
        
        # Check time exit
        if time.time() - trade.entry_time >= Config.MAX_TRADE_DURATION:
            self.close_trade(current_price, 'TIME_EXIT')
            return
        
        # Move to breakeven
        risk = abs(trade.entry_price - trade.signal.stop_loss)
        profit = abs(current_price - trade.entry_price)
        
        if profit >= risk * Config.MOVE_TO_BE_AT:
            trade.signal.stop_loss = trade.entry_price
            print(f"[BE] Stop moved to breakeven")
    
    def close_trade(self, exit_price: float, reason: str):
        """Close the active trade"""
        trade = self.active_trade
        trade.exit_price = exit_price
        trade.exit_time = time.time()
        
        # Calculate P&L
        risk = abs(trade.entry_price - trade.signal.stop_loss)
        pnl_points = exit_price - trade.entry_price if trade.signal.direction == 'CALL' \
                     else trade.entry_price - exit_price
        
        trade.r_multiple = pnl_points / risk if risk > 0 else 0
        trade.pnl = pnl_points * trade.position_size
        trade.result = 'WIN' if trade.pnl > 0 else 'LOSS'
        
        # Log trade
        market_state = {
            'volatility': 'active',
            'reason': reason
        }
        self.logger.log_trade(trade, market_state)
        
        # Update risk manager
        self.risk_manager.record_trade(trade)
        
        print(f"[EXIT] {reason} at {exit_price:.2f}")
        print(f"       Result: {trade.result} | R: {trade.r_multiple:.2f} | PNL: ${trade.pnl:.2f}")
        print(f"       Balance: ${self.risk_manager.current_balance:.2f}")
        
        # Check if session should stop
        if self.risk_manager.session_stopped:
            print("\n[STOP] Session stopped by risk manager")
            self.running = False
        
        self.active_trade = None
    
    def print_stats(self):
        """Print current statistics"""
        stats = self.logger.get_stats()
        if stats:
            print("\n" + "="*50)
            print("PERFORMANCE STATISTICS")
            print("="*50)
            print(f"Total Trades: {stats['total_trades']}")
            print(f"Wins: {stats['wins']} | Losses: {stats['losses']}")
            print(f"Win Rate: {stats['win_rate']*100:.1f}%")
            print(f"Avg R Multiple: {stats['avg_r']:.2f}")
            print(f"Total PNL: ${stats['total_pnl']:.2f}")
            print(f"Current Balance: ${self.risk_manager.current_balance:.2f}")
            print("="*50 + "\n")


# ============================================================================
# DEMO / BACKTEST SIMULATOR
# ============================================================================

# Install: pip install websocket-client

import argparse
import random
import json

try:
    from websocket import create_connection
    HAS_WEBSOCKET = True
except ImportError:
    HAS_WEBSOCKET = False


def simulate_market_data():
    """
    Generate realistic correlated OHLCV tick data using a random walk.
    Price stays continuous across ticks — high/low are valid wrt open/close.
    """
    price = 150.0  # starting price
    while True:
        move  = random.gauss(0, 0.8)   # V75-like volatility
        open_ = price
        close = price + move
        high  = max(open_, close) + abs(random.gauss(0, 0.3))
        low   = min(open_, close) - abs(random.gauss(0, 0.3))
        price = close   # next candle opens where this one closed

        yield {
            'open':      round(open_, 3),
            'high':      round(high, 3),
            'low':       round(low, 3),
            'close':     round(close, 3),
            'timestamp': time.time()
        }
        time.sleep(0.05)  # ~20 ticks/sec simulation speed


def connect_to_deriv(token: str):
    """Live data generator via Deriv WebSocket."""
    if not HAS_WEBSOCKET:
        raise ImportError("pip install websocket-client")
    ws = create_connection("wss://ws.binaryws.com/websockets/v3?app_id=1089")
    ws.send(json.dumps({"authorize": token}))
    ws.send(json.dumps({"ticks": "R_75", "subscribe": 1}))
    while True:
        result = json.loads(ws.recv())
        if 'tick' in result:
            t = result['tick']
            p = float(t['quote'])
            yield {
                'open':      p,
                'high':      p,
                'low':       p,
                'close':     p,
                'timestamp': t['epoch']
            }


# ============================================================================
# MAIN EXECUTION
# ============================================================================

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description="V75 Standalone Bot")
    parser.add_argument("--live",  action="store_true", help="Connect to Deriv live feed")
    parser.add_argument("--token", default="fWIWpzbSaNVsuPT", help="Deriv API token")
    args = parser.parse_args()

    print("\n" + "=" * 60)
    print("  V75 TRADING BOT —", "LIVE MODE" if args.live else "SIMULATION MODE")
    print("=" * 60)

    bot = V75TradingBot(initial_balance=1000)

    data_source = (
        connect_to_deriv(args.token)
        if args.live
        else simulate_market_data()
    )

    tick_count = 0
    try:
        for tick_data in data_source:
            if not bot.running:
                break

            bot.process_tick(tick_data)
            tick_count += 1

            if tick_count % 100 == 0:
                bot.print_stats()

            if not args.live and tick_count >= 1000:
                print("\n[SIM] Done — 1000 ticks")
                bot.print_stats()
                break

    except KeyboardInterrupt:
        print("\n[STOP] User interrupted.")
        bot.print_stats()