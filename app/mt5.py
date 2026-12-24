"""MT5 desktop adapter. Must run on the Windows machine hosting the terminal."""
import pandas as pd
from .config import settings

class MT5Adapter:
    def __init__(self):
        self.mt5 = None
        self.connected = False

    def lib(self):
        if self.mt5 is None:
            try:
                import MetaTrader5 as mt5
            except ImportError as exc:
                raise RuntimeError("Install and run this service on Windows with the MetaTrader5 Python package.") from exc
            self.mt5 = mt5
        return self.mt5

    def connect(self):
        mt5 = self.lib()
        args = {}
        if settings.mt5_terminal_path: args["path"] = settings.mt5_terminal_path
        if settings.mt5_login:
            args.update(login=settings.mt5_login, password=settings.mt5_password, server=settings.mt5_server)
        if not mt5.initialize(**args):
            raise RuntimeError(f"MT5 initialize failed: {mt5.last_error()}")
        self.connected = True
        return self.status()

    def status(self):
        if not self.connected: return {"connected": False, "terminal": None, "account": None}
        t, a = self.mt5.terminal_info(), self.mt5.account_info()
        return {"connected": bool(t and a), "terminal": t._asdict() if t else None,
                "account": a._asdict() if a else None}

    def symbols(self):
        if not self.connected: self.connect()
        return [s.name for s in (self.mt5.symbols_get() or [])]

    def history(self, symbol: str, timeframe: str, bars: int):
        if not self.connected: self.connect()
        mt5 = self.mt5
        tf = getattr(mt5, "TIMEFRAME_" + timeframe.upper(), None)
        if tf is None: raise ValueError("Unsupported MT5 timeframe")
        if not mt5.symbol_select(symbol, True): raise RuntimeError(f"Cannot select {symbol}: {mt5.last_error()}")
        rates = mt5.copy_rates_from_pos(symbol, tf, 1, min(max(int(bars), 100), 100000))
        if rates is None or len(rates) < 100: raise RuntimeError(f"Insufficient history: {mt5.last_error()}")
        df = pd.DataFrame(rates)
        df["time"] = pd.to_datetime(df["time"], unit="s", utc=True)
        return df

    def order(self, symbol: str, side: str, volume: float, sl: float, tp: float, magic: int):
        if not self.connected: raise RuntimeError("MT5 disconnected")
        mt5 = self.mt5
        info, tick = mt5.symbol_info(symbol), mt5.symbol_info_tick(symbol)
        if info is None or tick is None: raise RuntimeError("Missing symbol specification or tick")
        is_buy = side == "BUY"
        price = tick.ask if is_buy else tick.bid
        req = {"action": mt5.TRADE_ACTION_DEAL, "symbol": symbol, "volume": volume,
               "type": mt5.ORDER_TYPE_BUY if is_buy else mt5.ORDER_TYPE_SELL,
               "price": price, "sl": sl, "tp": tp, "deviation": 20, "magic": magic,
               "comment": "ForexScalperAI", "type_time": mt5.ORDER_TIME_GTC,
               "type_filling": info.filling_mode}
        result = mt5.order_send(req)
        if result is None: raise RuntimeError(f"MT5 order_send failed: {mt5.last_error()}")
        return result._asdict()
