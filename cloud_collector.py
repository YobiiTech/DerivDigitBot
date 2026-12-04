import asyncio
import json
import threading
from datetime import datetime, timezone

import websockets

import storage

DERIV_WS_URL = "wss://api.derivws.com/trading/v1/options/ws/public"

SYMBOLS = ("R_100", "1HZ100V")

_lock = threading.Lock()
_started = False

_status = {
    symbol: {
        "status": "STARTING",
        "symbol": symbol,
        "ticks_received": 0,
        "last_price": None,
        "last_digit": None,
        "last_tick": None,
        "last_error": None,
    }
    for symbol in SYMBOLS
}


def get_status():
    with _lock:
        result = dict(_status["R_100"])
        result["markets"] = {
            symbol: dict(values)
            for symbol, values in _status.items()
        }
        return result


def update_status(symbol, **values):
    with _lock:
        _status[symbol].update(values)


def record_tick(symbol, timestamp, price, digit):
    with _lock:
        _status[symbol]["status"] = "LIVE"
        _status[symbol]["ticks_received"] += 1
        _status[symbol]["last_price"] = price
        _status[symbol]["last_digit"] = digit
        _status[symbol]["last_tick"] = timestamp
        _status[symbol]["last_error"] = None


async def collect_market(symbol):
    while True:
        update_status(symbol, status="CONNECTING", last_error=None)

        print(f"Connecting to Deriv for {symbol}...", flush=True)

        try:
            async with websockets.connect(
                DERIV_WS_URL,
                ping_interval=20,
                ping_timeout=20,
                close_timeout=10,
            ) as ws:

                await ws.send(json.dumps({
                    "ticks": symbol,
                    "subscribe": 1,
                }))

                update_status(symbol, status="CONNECTED")

                print(
                    f"Deriv connection established for {symbol}.",
                    flush=True,
                )

                message_count = 0

                async for message in ws:
                    message_count += 1

                    if message_count <= 3:
                        print(
                            f"{symbol} MESSAGE {message_count}: {message[:500]}",
                            flush=True,
                        )

                    response = json.loads(message)

                    if "error" in response:
                        raise RuntimeError(str(response["error"]))

                    if response.get("msg_type") != "tick":
                        continue

                    tick = response["tick"]

                    pip_size = int(tick.get("pip_size", 2))
                    price = f"{tick['quote']:.{pip_size}f}"
                    digit = int(price[-1])

                    timestamp = datetime.fromtimestamp(
                        tick["epoch"],
                        timezone.utc,
                    ).isoformat()

                    storage.save_tick(
                        timestamp,
                        symbol,
                        price,
                        digit,
                    )

                    record_tick(symbol, timestamp, price, digit)

        except Exception as error:
            update_status(
                symbol,
                status="RECONNECTING",
                last_error=str(error)[:250],
            )

            print(
                f"Connection interrupted for {symbol}: {error}",
                flush=True,
            )

        else:
            update_status(
                symbol,
                status="RECONNECTING",
                last_error="Connection closed normally; retrying in 5 seconds",
            )

            print(
                f"Connection closed normally for {symbol}. Reconnecting...",
                flush=True,
            )

        await asyncio.sleep(5)


async def collect_all_markets():
    await asyncio.gather(
        *(collect_market(symbol) for symbol in SYMBOLS)
    )


def start_collector():
    global _started

    storage.init_db()

    with _lock:
        if _started:
            return False

        _started = True

    thread = threading.Thread(
        target=lambda: asyncio.run(collect_all_markets()),
        name="deriv-multimarket-collector",
        daemon=True,
    )

    thread.start()

    return True
