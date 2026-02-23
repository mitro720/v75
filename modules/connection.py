# modules/connection.py — WebSocket connection to Deriv with auto-reconnect + heartbeat

import websocket
import json
import ssl
import time
import threading
import config


class DerivConnection:
    """
    Manages the Deriv WebSocket connection.

    Features:
      - Auto-reconnect (single thread, no pile-up)
      - Heartbeat ping every 25s to keep connection alive
      - Subscribes to: raw ticks + 5s candles + open contract updates
      - Callbacks: on_tick, on_candle, on_buy, on_contract, on_balance
    """

    def __init__(self):
        self.ws           = None
        self.is_connected = False
        self._reconnecting = False
        self._stop_flag    = False

        # Callbacks (set externally)
        self.on_tick_callback     = None   # (price, epoch)
        self.on_candle_callback   = None   # (open, high, low, close, epoch)
        self.on_buy_callback      = None   # (buy_data dict)
        self.on_contract_callback = None   # (proposal_open_contract dict)
        self.on_balance_callback  = None   # (balance float)

        self.account_balance = 0.0
        self._heartbeat_thread = None

    # ── Public ─────────────────────────────────────────────────────────────

    def connect(self):
        """Start WebSocket connection in background thread."""
        if self._stop_flag:
            return
        print(f"🔌 Connecting to {config.SYMBOL}...")
        self.ws = websocket.WebSocketApp(
            config.WS_URL,
            on_open    = self._on_open,
            on_message = self._on_message,
            on_error   = self._on_error,
            on_close   = self._on_close,
        )
        thread = threading.Thread(
            target=self.ws.run_forever,
            kwargs={"sslopt": {"cert_reqs": ssl.CERT_NONE}},
            daemon=True
        )
        thread.start()
        time.sleep(2)

    def send_request(self, req: dict):
        if self.is_connected and self.ws:
            try:
                self.ws.send(json.dumps(req))
            except Exception as e:
                print(f"⚠️ Send failed: {e}")
        else:
            print("⚠️ Not connected — request dropped")

    def disconnect(self):
        """Graceful shutdown."""
        self._stop_flag = True
        if self.ws:
            self.ws.close()
        print("🔌 Disconnected.")

    # ── Internals ─────────────────────────────────────────────────────────

    def _on_open(self, ws):
        print("✅ Socket open. Logging in...")
        self.is_connected = True
        self._reconnecting = False
        ws.send(json.dumps({"authorize": config.API_TOKEN}))
        self._start_heartbeat()

    def _on_message(self, ws, message):
        try:
            data     = json.loads(message)
            msg_type = data.get("msg_type")
        except Exception:
            return

        # ── Auth ──────────────────────────────────────────────────────────
        if msg_type == "authorize":
            auth = data["authorize"]
            self.account_balance = float(auth.get("balance", 0))
            print(f"🔓 Login OK | Account: {auth.get('loginid')} | "
                  f"Balance: ${self.account_balance:.2f}")

            # Subscribe to raw ticks
            ws.send(json.dumps({
                "ticks":     config.SYMBOL,
                "subscribe": 1
            }))

            # Subscribe to 5s candles
            ws.send(json.dumps({
                "ticks_history": config.SYMBOL,
                "adjust_start_time": 1,
                "count":       50,
                "end":         "latest",
                "style":       "candles",
                "granularity": config.CANDLE_GRANULARITY,
                "subscribe":   1
            }))

            # Subscribe to open contract updates
            ws.send(json.dumps({
                "proposal_open_contract": 1,
                "subscribe": 1
            }))

            # Update balance
            ws.send(json.dumps({"balance": 1, "subscribe": 1}))

        # ── Raw tick ──────────────────────────────────────────────────────
        elif msg_type == "tick":
            tick = data["tick"]
            price = float(tick["quote"])
            epoch = tick["epoch"]
            if self.on_tick_callback:
                self.on_tick_callback(price, epoch)

        # ── 5s candle ─────────────────────────────────────────────────────
        elif msg_type == "ohlc":
            ohlc  = data["ohlc"]
            o = float(ohlc["open"])
            h = float(ohlc["high"])
            l = float(ohlc["low"])
            c = float(ohlc["close"])
            epoch = ohlc["epoch"]
            if self.on_candle_callback:
                self.on_candle_callback(o, h, l, c, epoch)

        # ── Buy confirmation ──────────────────────────────────────────────
        elif msg_type == "buy":
            if "error" in data:
                print(f"❌ Buy error: {data['error']['message']}")
            elif self.on_buy_callback:
                self.on_buy_callback(data["buy"])

        # ── Contract update (result) ───────────────────────────────────────
        elif msg_type == "proposal_open_contract":
            poc = data.get("proposal_open_contract", {})
            if self.on_contract_callback and poc:
                self.on_contract_callback(poc)

        # ── Balance update ────────────────────────────────────────────────
        elif msg_type == "balance":
            bal = float(data["balance"]["balance"])
            self.account_balance = bal
            if self.on_balance_callback:
                self.on_balance_callback(bal)

        # ── Errors ────────────────────────────────────────────────────────
        elif "error" in data:
            print(f"❌ API Error: {data['error']['message']}")

    def _on_error(self, ws, error):
        print(f"⚠️ WS Error: {error}")
        self.is_connected = False

    def _on_close(self, ws, code, msg):
        self.is_connected = False
        if self._stop_flag:
            return
        if self._reconnecting:
            return   # Don't stack reconnect threads
        self._reconnecting = True
        print(f"🔌 Connection closed. Reconnecting in {config.RECONNECT_DELAY}s...")
        time.sleep(config.RECONNECT_DELAY)
        self.connect()

    def _start_heartbeat(self):
        """Ping Deriv every 25s to keep the connection alive."""
        if self._heartbeat_thread and self._heartbeat_thread.is_alive():
            return

        def heartbeat():
            while self.is_connected and not self._stop_flag:
                time.sleep(config.HEARTBEAT_SECONDS)
                if self.is_connected:
                    try:
                        self.ws.send(json.dumps({"ping": 1}))
                    except Exception:
                        break

        self._heartbeat_thread = threading.Thread(target=heartbeat, daemon=True)
        self._heartbeat_thread.start()