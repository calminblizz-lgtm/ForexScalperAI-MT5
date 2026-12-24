"""HTTP bridge state for an MT5 Expert Advisor running inside Winlator."""
import json, time, sqlite3
from .storage import db_connect, audit

def init_bridge():
    with db_connect() as db:
        db.executescript("""
        CREATE TABLE IF NOT EXISTS bridge_status(ea_id TEXT PRIMARY KEY, payload TEXT NOT NULL, seen REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS bridge_bars(ea_id TEXT NOT NULL, symbol TEXT NOT NULL, timeframe TEXT NOT NULL, payload TEXT NOT NULL, stamp TEXT NOT NULL, PRIMARY KEY(ea_id,symbol,timeframe));
        CREATE TABLE IF NOT EXISTS bridge_commands(id TEXT PRIMARY KEY, ea_id TEXT NOT NULL, payload TEXT NOT NULL, status TEXT NOT NULL DEFAULT 'PENDING', created REAL NOT NULL);
        CREATE TABLE IF NOT EXISTS bridge_acks(id INTEGER PRIMARY KEY AUTOINCREMENT, command_id TEXT NOT NULL, payload TEXT NOT NULL, created REAL NOT NULL);
        """)

def heartbeat(ea_id, payload):
    with db_connect() as db:
        db.execute("INSERT OR REPLACE INTO bridge_status VALUES (?,?,?)",(ea_id,json.dumps(payload),time.time()))

def status(ea_id=None):
    with db_connect() as db:
        if ea_id:
            r=db.execute("SELECT payload,seen FROM bridge_status WHERE ea_id=?",(ea_id,)).fetchone()
            return {"connected":bool(r and time.time()-r["seen"]<15),"last_seen":r["seen"] if r else None,"terminal":json.loads(r["payload"]) if r else None}
        rows=db.execute("SELECT ea_id,payload,seen FROM bridge_status").fetchall()
        return [{"ea_id":r["ea_id"],"connected":time.time()-r["seen"]<15,"last_seen":r["seen"],"terminal":json.loads(r["payload"])} for r in rows]

def save_bars(ea_id,symbol,timeframe,rows):
    if len(rows)<100: raise ValueError("At least 100 real completed bars are required")
    with db_connect() as db:
        db.execute("INSERT OR REPLACE INTO bridge_bars VALUES (?,?,?,?,?)",(ea_id,symbol,timeframe,json.dumps(rows),str(rows[-1]["time"])))

def load_bars(ea_id,symbol,timeframe):
    with db_connect() as db:
        r=db.execute("SELECT payload FROM bridge_bars WHERE ea_id=? AND symbol=? AND timeframe=?",(ea_id,symbol,timeframe)).fetchone()
    return json.loads(r["payload"]) if r else []

def queue_command(ea_id,payload):
    with db_connect() as db:
        db.execute("INSERT OR IGNORE INTO bridge_commands(id,ea_id,payload,status,created) VALUES (?,?,?,'PENDING',?)",(payload["id"],ea_id,json.dumps(payload),time.time()))

def next_command(ea_id):
    with db_connect() as db:
        r=db.execute("SELECT id,payload FROM bridge_commands WHERE ea_id=? AND status='PENDING' ORDER BY created LIMIT 1",(ea_id,)).fetchone()
        if not r: return None
        db.execute("UPDATE bridge_commands SET status='SENT' WHERE id=?",(r["id"],))
        return json.loads(r["payload"])

def acknowledge(command_id,payload):
    with db_connect() as db:
        db.execute("INSERT INTO bridge_acks(command_id,payload,created) VALUES (?,?,?)",(command_id,json.dumps(payload),time.time()))
        db.execute("UPDATE bridge_commands SET status='ACKNOWLEDGED' WHERE id=?",(command_id,))
    audit("ea_order_ack",json.dumps({"command_id":command_id,"ack":payload}))

def cancel_pending_commands(reason="operator emergency stop"):
    """Cancel commands not yet delivered to the EA. SENT commands require broker reconciliation."""
    with db_connect() as db:
        cur=db.execute("UPDATE bridge_commands SET status='CANCELLED' WHERE status='PENDING'")
        count=cur.rowcount
    audit("bridge_pending_commands_cancelled",json.dumps({"count":count,"reason":reason}))
    return count
