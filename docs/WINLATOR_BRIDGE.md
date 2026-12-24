# MT5 Winlator EA bridge

## Why this bridge
The MetaTrader5 Python package is not a dependable integration point when MT5 is running inside Winlator on Android. This EA runs inside the MT5 terminal and communicates with the ForexScalperAI backend over HTTP.

## Install
1. Copy `mt5/ForexScalperAI_Bridge.mq5` into the terminal's `MQL5/Experts/` directory.
2. Open MetaEditor inside the Winlator MT5 environment and compile the EA.
3. In MT5: Tools -> Options -> Expert Advisors -> enable "Allow WebRequest for listed URL".
4. Add the exact backend URL. If the backend runs in Termux on the same Android phone, try `http://127.0.0.1:8765` first. If Winlator cannot reach Android loopback, use the Android host/gateway address reachable from the Winlator container; determine it from a connectivity test rather than guessing.
5. Attach EA to the chart/symbol and timeframe to research. Enable Algo Trading.
6. Start backend and verify `GET /api/bridge/status` reports the EA as connected.

## Transport
- EA posts account/terminal heartbeat every poll.
- EA uploads completed OHLCV bars periodically.
- Backend can queue an identified command; EA polls, validates broker metadata and risk-sized volume, submits via OrderSend, then posts the broker retcode/order/deal acknowledgement.
- Commands are identified to prevent duplicate queue delivery.

## Safety
The EA does not invent market data. It refuses orders when MT5 trading permission is off, tick-value metadata is missing, risk-sized volume is below broker minimum, or SL/TP is invalid. Start with a demo account. HTTP is intended for a trusted local network only; do not expose this unauthenticated bridge to the public internet. Add a shared secret and TLS before remote-network use.
