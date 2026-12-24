from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")
    app_host: str = "127.0.0.1"
    app_port: int = 8765
    database_path: str = "./forex_scalper.sqlite3"
    mt5_terminal_path: str = ""
    mt5_login: int | None = None
    mt5_password: str = ""
    mt5_server: str = ""
    symbol: str = ""
    timeframe: str = ""
    bars: int = 10000
    activation_accuracy: float = 0.80
    min_historical_trades: int = 30
    live_execution_authorized: bool = False
    risk_per_trade_percent: float = 0.25
    max_daily_loss_percent: float = 2.0
    max_spread_points: float = 50
    stop_loss_points: int = 300
    take_profit_points: int = 300
    max_positions_per_symbol: int = 1
    magic_number: int = 840051

settings = Settings()
