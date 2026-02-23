# dashboard.py — Rich terminal dashboard for V75 Bot
# Run in a separate terminal: python dashboard.py

import socket
import json
import time
from collections import deque

try:
    from rich.console import Console
    from rich.table import Table
    from rich.panel import Panel
    from rich.columns import Columns
    from rich.text import Text
    from rich.live import Live
    from rich.layout import Layout
    from rich import box
    HAS_RICH = True
except ImportError:
    HAS_RICH = False
    print("⚠️  Install 'rich': pip install rich")
    exit(1)

# ─────────────────────────────────────────────────────────────────────────────
# CONFIG
# ─────────────────────────────────────────────────────────────────────────────
HOST = '127.0.0.1'
PORT = 5005
MAX_TRADES_TABLE = 10    # rows in the recent trades table

# ─────────────────────────────────────────────────────────────────────────────
# STATE
# ─────────────────────────────────────────────────────────────────────────────
console = Console()

state = {
    "price":       0.0,
    "ema":         0.0,
    "regime":      "WAITING...",
    "ratio":       0.0,
    "balance":     0.0,
    "daily_pnl":   0.0,
    "win_rate":    0.0,
    "trades_today":0,
    "wins":        0,
    "losses":      0,
    "consecutive_losses": 0,
    "in_cooldown": False,
    "cooldown_remain": 0,
    "session_stopped": False,
    "last_update": 0.0,
}

recent_trades = deque(maxlen=MAX_TRADES_TABLE)

# UDP listener
sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)
sock.bind((HOST, PORT))
sock.settimeout(0.1)

# ─────────────────────────────────────────────────────────────────────────────
# RENDER HELPERS
# ─────────────────────────────────────────────────────────────────────────────

def regime_color(regime: str) -> str:
    return {"EXPANSION": "green", "MODERATE": "yellow", "COMPRESSION": "red"}.get(regime, "white")


def build_header() -> Panel:
    stale = (time.time() - state["last_update"]) > 5

    regime = state["regime"]
    color  = regime_color(regime)
    ratio  = state["ratio"]

    status_line = (
        f"[bold {color}]{regime}[/]  ratio={ratio:.2f}  |  "
        f"Price: [bold white]{state['price']:.3f}[/]  "
        f"EMA: {state['ema']:.3f}"
    )
    if stale:
        status_line += "  [dim](no data — is bot running?)[/dim]"

    return Panel(status_line, title="[bold cyan]V75 REGIME BOT[/]", border_style="cyan")


def build_stats() -> Panel:
    s = state
    cooldown_str = (
        f"[yellow]{s['cooldown_remain']}s[/]" if s["in_cooldown"]
        else "[green]Active[/]"
    )
    stopped = "[red bold]SESSION STOPPED[/]" if s["session_stopped"] else ""

    pnl_color = "green" if s["daily_pnl"] >= 0 else "red"
    wr_color  = "green" if s["win_rate"] >= 50 else "red"

    text = Text()
    text.append(f"Balance:    ${s['balance']:.2f}\n", style="bold white")
    text.append(f"Daily PnL:  ", style="white")
    text.append(f"${s['daily_pnl']:.2f}\n", style=f"bold {pnl_color}")
    text.append(f"Win Rate:   ", style="white")
    text.append(f"{s['win_rate']}%  ", style=f"bold {wr_color}")
    text.append(f"({s['wins']}W / {s['losses']}L)\n", style="dim")
    text.append(f"Trades:     {s['trades_today']}\n", style="white")
    text.append(f"Con. Losses:{s['consecutive_losses']}\n", style="white")
    text.append(f"Cooldown:   {cooldown_str}\n")
    if stopped:
        text.append(f"\n{stopped}")

    return Panel(text, title="[bold yellow]Session Stats[/]", border_style="yellow")


def build_trades_table() -> Table:
    table = Table(
        show_header=True,
        header_style="bold magenta",
        box=box.SIMPLE_HEAVY,
        expand=True,
        title="[bold magenta]Recent Trades[/]"
    )
    table.add_column("Time",      width=10)
    table.add_column("Strategy",  width=20)
    table.add_column("Dir",       width=6)
    table.add_column("P&L",       width=8, justify="right")
    table.add_column("Result",    width=8)

    for t in reversed(list(recent_trades)):
        result  = t.get("result", "?")
        profit  = t.get("profit", 0)
        color   = "green" if result == "WIN" else "red"
        pnl_str = f"${profit:+.2f}"
        table.add_row(
            t.get("time", ""),
            t.get("strategy", ""),
            t.get("direction", ""),
            f"[{color}]{pnl_str}[/]",
            f"[bold {color}]{result}[/]",
        )

    return table


def build_layout() -> Layout:
    layout = Layout()
    layout.split_column(
        Layout(build_header(),       size=3),
        Layout(name="middle",        size=14),
        Layout(build_trades_table(), minimum_size=6),
    )
    layout["middle"].split_row(
        Layout(build_stats(), ratio=1),
    )
    return layout


# ─────────────────────────────────────────────────────────────────────────────
# MAIN LOOP
# ─────────────────────────────────────────────────────────────────────────────
console.print(Panel(
    f"[cyan]Listening on {HOST}:{PORT}[/]\n"
    "[dim]Start the bot (main.py) in another terminal.[/]",
    title="V75 Dashboard"
))

with Live(build_layout(), refresh_per_second=2, screen=True) as live:
    while True:
        try:
            raw, _ = sock.recvfrom(4096)
            data   = json.loads(raw.decode("utf-8"))
            dtype  = data.get("type")

            if dtype == "tick":
                state["price"]       = data.get("price", state["price"])
                state["ema"]         = data.get("ema", state["ema"])
                state["regime"]      = data.get("regime", state["regime"])
                state["ratio"]       = data.get("ratio", state["ratio"])
                state["last_update"] = time.time()

            elif dtype == "stats":
                for k in ("balance","daily_pnl","win_rate","trades_today",
                          "wins","losses","consecutive_losses",
                          "in_cooldown","cooldown_remain","session_stopped"):
                    if k in data:
                        state[k] = data[k]

            elif dtype == "trade_result":
                recent_trades.append({
                    "time":      time.strftime("%H:%M:%S"),
                    "strategy":  data.get("strategy", ""),
                    "direction": data.get("direction", ""),
                    "profit":    data.get("profit", 0),
                    "result":    data.get("result", "?"),
                })

        except socket.timeout:
            pass
        except Exception:
            pass

        live.update(build_layout())