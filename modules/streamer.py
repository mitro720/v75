# modules/streamer.py — UDP data broadcast to dashboard

import socket
import json
import time
import config


class DataStreamer:
    """
    Broadcasts bot state over UDP to the dashboard process.
    Fire-and-forget — if dashboard isn't running, the bot keeps trading.
    """

    def __init__(self, host: str = '127.0.0.1', port: int = 5005):
        self.server_address = (host, port)
        self.sock = socket.socket(socket.AF_INET, socket.SOCK_DGRAM)

    def _send(self, data: dict) -> None:
        try:
            msg = json.dumps(data).encode('utf-8')
            self.sock.sendto(msg, self.server_address)
        except Exception:
            pass  # Dashboard optional — never block the bot

    def push_tick(self, price: float, ema: float | None,
                  rsi: float | None, regime: str, ratio: float) -> None:
        self._send({
            "type":   "tick",
            "price":  price,
            "ema":    ema or 0,
            "rsi":    rsi or 50,
            "regime": regime,
            "ratio":  ratio,
            "ts":     time.time(),
        })

    def push_signal(self, signal_type: str, strategy: str,
                    score: int, price: float) -> None:
        self._send({
            "type":     "signal",
            "action":   signal_type,
            "strategy": strategy,
            "score":    score,
            "price":    price,
            "ts":       time.time(),
        })

    def push_trade_result(self, profit: float, direction: str,
                          strategy: str, score: int) -> None:
        self._send({
            "type":      "trade_result",
            "profit":    round(profit, 2),
            "direction": direction,
            "strategy":  strategy,
            "score":     score,
            "result":    "WIN" if profit > 0 else "LOSS",
            "ts":        time.time(),
        })

    def push_stats(self, stats: dict) -> None:
        self._send({"type": "stats", **stats, "ts": time.time()})