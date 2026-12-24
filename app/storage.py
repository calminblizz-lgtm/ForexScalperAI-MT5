import sqlite3
from pathlib import Path
from .config import settings

def db_connect():
    db = sqlite3.connect(settings.database_path)
    db.row_factory = sqlite3.Row
    return db

def init_db():
    Path(settings.database_path).parent.mkdir(parents=True, exist_ok=True)
    with db_connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS strategies (
          id TEXT PRIMARY KEY, symbol TEXT NOT NULL, timeframe TEXT NOT NULL,
          direction TEXT NOT NULL, feature TEXT NOT NULL, operator TEXT NOT NULL,
          threshold REAL NOT NULL, historical_accuracy REAL NOT NULL,
          historical_trades INTEGER NOT NULL, profit_factor REAL NOT NULL,
          expectancy REAL NOT NULL, max_drawdown REAL NOT NULL,
          status TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
          rule_json TEXT NOT NULL
        );
        CREATE TABLE IF NOT EXISTS audit (
          id INTEGER PRIMARY KEY AUTOINCREMENT, event TEXT NOT NULL,
          detail TEXT NOT NULL, created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        CREATE TABLE IF NOT EXISTS runtime (
          key TEXT PRIMARY KEY, value TEXT NOT NULL
        );
        """)

def audit(event: str, detail: str):
    with db_connect() as db:
        db.execute("INSERT INTO audit(event,detail) VALUES (?,?)", (event, detail))

def save_strategy(row: dict):
    with db_connect() as db:
        db.execute("""INSERT OR REPLACE INTO strategies
        (id,symbol,timeframe,direction,feature,operator,threshold,historical_accuracy,
         historical_trades,profit_factor,expectancy,max_drawdown,status,rule_json)
        VALUES (:id,:symbol,:timeframe,:direction,:feature,:operator,:threshold,
         :historical_accuracy,:historical_trades,:profit_factor,:expectancy,
         :max_drawdown,:status,:rule_json)""", row)

def get_strategies():
    with db_connect() as db:
        return [dict(r) for r in db.execute("SELECT * FROM strategies ORDER BY historical_accuracy DESC")]
