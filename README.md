# ForexScalperAI-MT5

A Forex/Gold scalping research and execution app connected to MetaTrader 5, including MT5 running inside Winlator on Android through an Expert Advisor HTTP bridge.

## Required behavior
- Discover BUY and SELL rule candidates from genuine MT5 OHLCV history.
- Evaluate candidates on the full selected historical sample. There is no separate newest-30% unseen split.
- A strategy with at least 80% historical hit rate and the configured minimum signal count becomes eligible for automatic execution.
- Automatic monitoring and execution run continuously while the service is running and MT5 is connected.
- Live execution is automatically enabled after setup is complete and the operator has explicitly authorized live mode. It is never possible to bypass broker/account validation, stop-loss/take-profit, spread limits, risk limits, daily loss limits, or emergency stop.
- No synthetic candles, fabricated broker data, preselected instruments, timeframes, or strategies.

**Risk:** 80% historical hit rate is not a promise of profit. Accuracy alone does not describe payoff ratio, expectancy, spread, commission, slippage or drawdown. Start with an MT5 demo account and validate thoroughly.

## Run backend on Android (Termux) with MT5 in Winlator

Install Python dependencies in Termux and start the backend on the Android host:

```sh
pkg update && pkg install python git -y
python -m venv .venv
. .venv/bin/activate
pip install -r requirements.txt
uvicorn app.main:app --host 0.0.0.0 --port 8765
```

Then install and configure the EA using [the Winlator bridge guide](docs/WINLATOR_BRIDGE.md). In MT5, allow WebRequest to the backend URL. Keep the backend reachable only on your trusted device/network.

## Run on the Windows computer that runs MT5
Python 3.11+ 64-bit, MetaTrader 5 desktop installed and logged in.

```powershell
py -m venv .venv
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
copy .env.example .env
uvicorn app.main:app --host 127.0.0.1 --port 8765
```
Open http://127.0.0.1:8765

## First setup
1. Start MT5 desktop and log into a demo account.
2. In Settings, enter the exact broker symbol and timeframe you choose.
3. Connect and load genuine historical bars.
4. Discover strategies. Review sample count, hit rate, profit factor, expectancy and drawdown.
5. Configure risk percentage, daily loss limit, maximum spread, stop-loss and take-profit.
6. Explicitly authorize automatic live execution for the chosen account. The engine then automatically trades eligible 80%+ strategies while all interlocks pass.

## API
- GET /api/health
- GET /api/mt5/status
- GET /api/bridge/status
- POST /api/bridge/heartbeat
- POST /api/bridge/history
- GET /api/bridge/next
- POST /api/bridge/ack
- POST /api/mt5/connect
- GET /api/mt5/symbols
- POST /api/research/discover
- GET /api/strategies
- GET/PUT /api/settings
- POST /api/trading/authorize
- POST /api/trading/emergency-stop
- POST /api/trading/resume

The service is local-first. Keep it bound to 127.0.0.1 unless you understand and configure network security.