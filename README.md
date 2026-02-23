# V75 Regime-Based Scalping Bot

An adaptive scalping bot for **Deriv's Volatility 75 Index (R_75)** that detects market regime and switches between three strategies automatically.

> ⚠️ **Always test on a DEMO account first. Never use real money until you've validated performance.**

---

## How It Works

The bot classifies the market into one of three regimes every tick:

| Regime | Volatility Ratio | Action |
|---|---|---|
| 🔴 COMPRESSION | < 1.2 | Bot sleeps — no trades |
| 🟡 MODERATE | 1.2 – 2.0 | **Impulse Exhaustion** strategy |
| 🟢 EXPANSION | > 2.0 | **Momentum Burst** + **Liquidity Vacuum** |

The bot is dormant ~60–70% of the time by design. This is the most important profitability factor — it avoids trading chop.

---

## Setup

### 1. Clone the repo
```bash
git clone https://github.com/mitro720/v75.git
cd v75
```

### 2. Create a virtual environment
```bash
python -m venv venv

# Windows
venv\Scripts\activate

# Mac/Linux
source venv/bin/activate
```

### 3. Install dependencies
```bash
pip install python-dotenv rich websocket-client
```

### 4. Configure your API token
```bash
cp .env.example .env
```

Open `.env` and set your token:
```
API_TOKEN=your_deriv_demo_token_here
PAPER_MODE=true
```

To get a token:
1. Log in at [app.deriv.com](https://app.deriv.com)
2. Go to **Account Settings → API Token**
3. Create a token with **Read + Trade** permissions
4. Use a **Demo account** token until ready to go live

---

## Running the Bot

### Paper Mode (Recommended First Step)
Signals are printed but **no real orders are sent**:
```bash
python main.py --paper
```

You'll see output like:
```
============================================================
  V75 REGIME BOT [PAPER MODE]
============================================================
  Symbol:      R_75
  Risk/Trade:  0.50%
  Max Daily:   3% drawdown
  Cooldown:    180s after 2 losses
  Strategies:  Impulse Exhaustion | Momentum Burst | Liquidity Vacuum
============================================================
🔌 Connecting to R_75...
✅ Socket open. Logging in...
🔓 Login OK | Account: CR123456 | Balance: $10000.00

🟢 EXPANSION | Ratio: 2.34
  ▶ [Momentum Burst] CALL | Score: 7 | SL: 6.0pts | TP: 10.0pts
  📋 [PAPER] Would place: CALL $1.20 (5m)
```

### Live Mode
Only when you're confident in the strategy:
1. Set `PAPER_MODE=false` in `.env`
2. Swap in your **real** account token
3. Run:
```bash
python main.py
```

### Dashboard (Optional — separate terminal)
Displays live regime, stats, and recent trades:
```bash
python dashboard.py
```

> Start the bot first, then open the dashboard in a second terminal window.

### Standalone Simulation (Offline Test)
Runs 1000 ticks of simulated V75 data with no API connection needed:
```bash
python v75_bot.py
```

---

## Testing Checklist

Before going live, work through these steps in order:

### Step 1 — Offline Simulation
```bash
python v75_bot.py
```
✅ Should complete 1000 ticks and print stats without errors

### Step 2 — Import Check
```bash
python -c "import config; import modules.indicators; import modules.regime; import modules.risk_manager; import modules.strategy; import modules.execution; print('All OK')"
```
✅ Should print `All OK`

### Step 3 — Paper Mode (Demo Account)
```bash
python main.py --paper
```
- ✅ Login message appears with your balance
- ✅ Regime badge changes as market shifts
- ✅ Signals print with `[PAPER]` tag — **no real orders**
- ✅ Only ONE `[PAPER] Would place:` per signal (not two)

### Step 4 — Dashboard Test
Terminal 1:
```bash
python main.py --paper
```
Terminal 2:
```bash
python dashboard.py
```
- ✅ Dashboard shows live price and regime
- ✅ Stats panel updates when trades close

### Step 5 — Watch 50 Paper Trades
Leave the bot running in paper mode for a full session. Review `trades_log.json` after:
```bash
python -c "
import json
with open('trades_log.json') as f:
    trades = json.load(f)
wins = sum(1 for t in trades if t['result']=='WIN')
print(f'Trades: {len(trades)} | Wins: {wins} | Win Rate: {wins/len(trades)*100:.1f}%')
print(f'Total PnL: \${sum(t[\"profit\"] for t in trades):.2f}')
"
```
✅ Target: **>48% win rate** across 50+ trades before going live

### Step 6 — Live Mode (Small Size)
Only when Step 5 is satisfied:
- Set `PAPER_MODE=false` and real token in `.env`
- Start small — let `RISK_PCT=0.005` (0.5%) stay as default
- Watch for at least a week before increasing size

---

## Configuration Reference

All settings are in `config.py`:

| Parameter | Default | What it does |
|---|---|---|
| `RISK_PCT` | `0.005` | 0.5% of balance per trade |
| `MAX_DAILY_LOSS_PCT` | `0.03` | Stop session after 3% daily loss |
| `COOLDOWN_SECONDS` | `180` | 3-min pause after 2 consecutive losses |
| `MAX_CONSECUTIVE_LOSSES` | `3` | Hard stop after 3 losses in a row |
| `MAX_TRADES_PER_DAY` | `30` | Daily trade cap |
| `REGIME_COMPRESSION_THRESHOLD` | `1.2` | Below this = no trading |
| `REGIME_EXPANSION_THRESHOLD` | `2.0` | Above this = expansion strategies |

---

## File Structure

```
v75/
├── main.py                  # Bot entry point
├── dashboard.py             # Rich terminal dashboard
├── v75_bot.py               # Standalone simulation bot
├── config.py                # All configuration
├── .env.example             # Template — copy to .env
├── modules/
│   ├── connection.py        # Deriv WebSocket handler
│   ├── regime.py            # Volatility regime detector
│   ├── strategy.py          # 3-strategy trading engine
│   ├── risk_manager.py      # Position sizing + risk rules
│   ├── execution.py         # Order placement + early sell
│   ├── indicators.py        # ATR, RSI, EMA, tick analysis
│   └── streamer.py          # UDP data feed to dashboard
└── trades_log.json          # Auto-created trade history
```

---

## Risk Warning

- V75 is a synthetic index — past performance does not guarantee future results
- Always use a demo account until strategy is validated
- Never risk money you cannot afford to lose
- The bot includes hard risk limits but cannot protect against all scenarios
