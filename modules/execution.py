# modules/execution.py — Order placement + early sell

import config


class Execution:
    """
    Handles placing and closing Deriv contracts.
    In PAPER_MODE, orders are logged but never sent.
    """

    def __init__(self, connection):
        self.connection   = connection
        self.paper_mode   = config.PAPER_MODE
        self.open_trades  = {}  # contract_id → signal info

    def place_trade(self, action: str, stake: float,
                    duration: int = None, duration_unit: str = None) -> None:
        """Send a buy order to Deriv."""
        duration      = duration or config.DEFAULT_DURATION
        duration_unit = duration_unit or config.DEFAULT_DURATION_UNIT

        if self.paper_mode:
            print(f"📋 [PAPER] Would place: {action} ${stake:.2f} "
                  f"({duration}{duration_unit})")
            return

        buy_request = {
            "buy": 1,
            "price": 1000,   # max acceptable price (slippage guard)
            "parameters": {
                "amount":          stake,
                "basis":           "stake",
                "contract_type":   action,
                "currency":        "USD",
                "duration":        duration,
                "duration_unit":   duration_unit,
                "symbol":          config.SYMBOL,
            }
        }
        self.connection.send_request(buy_request)
        print(f"🚀 ORDER SENT: {action} ${stake:.2f} | "
              f"Duration: {duration}{duration_unit}")

    def sell_contract(self, contract_id: int, price: float = None) -> None:
        """
        Early exit — sell an open contract before expiry.
        price = max acceptable sell price (use 0 to sell at any price).
        """
        if self.paper_mode:
            print(f"📋 [PAPER] Would sell contract {contract_id}")
            return

        sell_request = {
            "sell":  contract_id,
            "price": price if price is not None else 0
        }
        self.connection.send_request(sell_request)
        print(f"🔒 EARLY SELL: contract {contract_id} at {price or 'market'}")

    def register_open_trade(self, contract_id: int, signal_info: dict) -> None:
        """Track open contract for time-stop management."""
        self.open_trades[contract_id] = signal_info

    def close_open_trade(self, contract_id: int) -> None:
        """Remove from tracking after close."""
        self.open_trades.pop(contract_id, None)