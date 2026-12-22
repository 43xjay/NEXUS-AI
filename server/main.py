import asyncio
import json
import logging
import os
import secrets
import time
from collections import defaultdict, deque
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Literal
from urllib.parse import urlsplit

import httpx
import websockets
from fastapi import FastAPI, HTTPException, Request, Response, WebSocket
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from .engine import Engine, pause
from .model import frozen, monitor
from .memes import Feed, Study
from .live import AccountQuery, Authorization, Blocked, Live, Mandate, Recovery
from .market import demo, discoveries, kraken, candles, rpc, safety, ticker
from .quant import STRATEGIES, PAPER_MARKETS, Config, Field, Strict
from .replay import experiment
from .sizing import PublicSizing
from .store import Store, log

Mode = Literal["paper", "demo"]
engines = {}
logger = logging.getLogger("uvicorn.error")
sessions = {}
rates = defaultdict(deque)
password = os.getenv("NEXUS_PASSWORD", "")


def on_render():
    return os.getenv("RENDER") == "true"


def check_host():
    if not on_render():
        return
    if len(password.strip()) < 20 or len(password) > 256:
        raise RuntimeError("Set a private 20–256 character NEXUS_PASSWORD in Render")
    if os.getenv("NEXUS_LIVE", "off") != "off" or any(
        os.getenv(name)
        for name in ("KRAKEN_KEY", "KRAKEN_SECRET", "COINBASE_KEY", "COINBASE_SECRET")
    ):
        raise RuntimeError(
            "Remove exchange credentials and set NEXUS_LIVE=off on Render"
        )


def authorized(request):
    return (
        not password or sessions.get(request.cookies.get("nexus", ""), 0) > time.time()
    )


def origin_ok(req):
    origin = req.headers.get("origin")
    if on_render():
        return bool(origin) and origin in (
            "https://" + req.headers.get("host", ""),
            os.getenv("RENDER_EXTERNAL_URL"),
        )
    return (
        not origin
        or urlsplit(origin).netloc == req.headers.get("host")
        or origin == os.getenv("NEXUS_ORIGIN")
    )


async def rest(e, client, sizing):
    active = {}
    delay = 1
    while True:
        try:
            if not active or time.time() - sizing.attempt > 900:
                active = await sizing.load_kraken()
                await asyncio.sleep(1.1)
            data, stamp, e.latency = await kraken(
                client, "Ticker", {"pair": ",".join(active)}
            )
            e.tick(ticker(data, stamp, active), int(time.time()))
            delay = 5
        except Exception as ex:
            logger.warning(json.dumps(dict(provider="Kraken", error=type(ex).__name__)))
            active = {}
            e.failure("Kraken data unavailable · " + type(ex).__name__)
            delay = min(60, delay * 2)
        await asyncio.sleep(delay)


async def histories(e, client):
    # Kraken meters OHLC per IP and pair. Batch distinct pairs and prioritize open risk.
    last = {}
    reset = set()
    delay = 1
    while True:
        now = time.monotonic()
        a = e.state["account"]
        held = set(a["positions"]) | {o["symbol"] for o in a["pending"].values()}
        due = [
            sym
            for sym in e.quotes
            if now - last.get(sym, -100) >= (17 if sym in held else 30)
        ]
        due.sort(key=lambda sym: (sym not in held, last.get(sym, -100)))
        batch = due[:3]
        if not batch:
            await asyncio.sleep(1)
            continue
        responses = await asyncio.gather(
            *(
                candles(client, sym, [] if sym in reset else e.bars.get(sym, []))
                for sym in batch
            ),
            return_exceptions=True,
        )
        updates = {}
        for sym, result in zip(batch, responses):
            last[sym] = time.monotonic()
            if isinstance(result, Exception):
                reset.add(sym)
                logger.warning(
                    json.dumps(
                        dict(
                            provider="Kraken OHLC",
                            symbol=sym,
                            error=type(result).__name__,
                        )
                    )
                )
                continue
            reset.discard(sym)
            e.bars[sym], updates[sym] = result
        if updates:
            e.commit(e.state, [], updates)
        delay = 1.1 if updates else min(30, delay * 2)
        await asyncio.sleep(delay)


async def stream(e):
    # Streaming prices are display-only. Execution uses timestamped REST checks.
    delay = 2
    while True:
        try:
            async with websockets.connect(
                "wss://ws.kraken.com/v2", open_timeout=8, max_size=500000
            ) as ws:
                await ws.send(
                    json.dumps(
                        dict(
                            method="subscribe",
                            params=dict(
                                channel="ticker",
                                symbol=[s + "/USD" for s in PAPER_MARKETS],
                            ),
                        )
                    )
                )
                while True:
                    data = json.loads(await asyncio.wait_for(ws.recv(), 15))
                    if data.get("channel") != "ticker":
                        continue
                    for item in data["data"]:
                        sym = item["symbol"].split("/")[0]
                        if sym not in e.bars:
                            continue
                        bar = e.bars[sym][-1][:]
                        price = float(item["last"])
                        if 0 <= time.time() - bar[0] < 60 and 0 < price < 1e12:
                            bar[4] = price
                            e.ticks[sym] = bar
                            bar[2] = max(bar[2], price)
                            bar[3] = min(bar[3], price)
                            e.stream = "WS + REST"
                            delay = 2
        except Exception:
            e.stream = "REST"
            await asyncio.sleep(delay)
            delay = min(180, delay * 2)


async def dex(e, client):
    i = 0
    while True:
        try:
            tokens = await discoveries(client)
            old = {x["address"]: x for x in e.tokens}
            if tokens:
                try:
                    await rpc(client, tokens[i % len(tokens)])
                except (ValueError, KeyError, TypeError, httpx.HTTPError):
                    pass
                i += 1
            for t in tokens:
                previous = old.get(t["address"], {})
                if previous.get("liquidity") and t["liquidity"] is not None:
                    t["liquidityChange"] = 100 * (
                        t["liquidity"] / previous["liquidity"] - 1
                    )
                t.update(safety(t, Config(**e.state["config"]).rules))
            rows = [("tokens", tokens, None)]
            n = sum(t["address"] not in old for t in tokens)
            if n:
                log(rows, "Discovery", f"{n} new Solana profiles · observation only")
            e.tokens = tokens
            e.dex = "Connected"
            e.commit(e.state, rows)
        except Exception as ex:
            e.dex = "Unavailable · " + type(ex).__name__
        await asyncio.sleep(90)


async def watch(e):
    while True:
        now = int(time.time())
        if e.mode == "demo":
            quotes, e.bars = demo(now)
            e.tick(quotes, now)
        elif e.quotes and not e.fresh(now) and not e.error:
            e.failure("Stale market data")
        await asyncio.sleep(4 if e.mode == "demo" else 1)


async def guard(e, fn, *args):
    while True:
        try:
            await fn(e, *args)
        except Exception as ex:
            e.healthy = False
            e.state["running"] = False
            e.error = "Worker fault · restart required"
            logger.error(json.dumps(dict(worker=fn.__name__, error=type(ex).__name__)))
            await asyncio.sleep(15)


@asynccontextmanager
async def lifespan(app):
    check_host()
    db = Store()
    engines.update({m: Engine(db, m) for m in ["paper", "demo"]})
    p = engines["paper"]
    async with (
        httpx.AsyncClient(timeout=6) as client,
        httpx.AsyncClient(timeout=5, trust_env=False) as private_client,
    ):
        app.state.memes = Feed(client)
        app.state.live = Live(p, private_client)
        app.state.sizing = PublicSizing(client)
        jobs = [guard(engines["demo"], watch), guard(p, watch), app.state.live.run()]
        if not os.getenv("NEXUS_OFFLINE"):
            jobs.extend(
                [
                    guard(p, rest, client, app.state.sizing),
                    guard(p, histories, client),
                    guard(p, stream),
                    guard(p, dex, client),
                    app.state.memes.worker(p),
                ]
            )
        else:
            p.error = "Offline · select Demo for sample data"
        tasks = [asyncio.create_task(j) for j in jobs]
        try:
            yield
        finally:
            app.state.live.stop("Shutdown")
            for t in tasks:
                t.cancel()
            await asyncio.gather(*tasks, return_exceptions=True)
            for e in engines.values():
                rows = []
                pause(e.state, rows, "Host shutdown")
                e.commit(e.state, rows)
            db.db.dispose()


app = FastAPI(title="NEXUS AI", lifespan=lifespan, docs_url=None, redoc_url=None)


@app.get("/docs", include_in_schema=False)
async def docs():
    # Avoid executing third-party JavaScript in the operator origin.
    from html import escape

    paths = app.openapi()["paths"]
    lines = "".join(
        f"<details><summary>{method.upper()} {escape(path)}</summary><pre>{escape(json.dumps(model, indent=2))}</pre></details>"
        for path, methods in paths.items()
        for method, model in methods.items()
    )
    return Response(
        "<!doctype html><meta charset=utf-8><title>Nexus API</title><style>body{background:#0b1017;color:#dee6ee;font:15px/1.65 system-ui;max-width:850px;margin:3em auto}a{color:#2fedaa}summary{cursor:pointer;padding:.6em;border-bottom:1px solid #27303d}pre{overflow:auto}</style><h1>NEXUS AI · REST API</h1><a href=/openapi.json>OpenAPI schema</a><p>Send X-Nexus: 1 and a same-origin session cookie with POST requests. WebSocket /ws emits JSON revision counters for state refresh.</p>"
        + lines,
        media_type="text/html",
    )


@app.middleware("http")
async def security(req: Request, next):
    desktop = getattr(app.state, "desktop", None)
    if on_render() and req.url.path.startswith(("/api/live/", "/api/desktop/")):
        return JSONResponse({"detail": "Hosted paper trading only"}, 403)
    if desktop and (not desktop.local(req) or req.url.path.startswith("/api/live/")):
        return JSONResponse({"detail": "Local read-only mode"}, 403)
    if req.url.path.startswith("/api/"):
        if (
            req.url.path.startswith("/api/live/")
            and req.method == "POST"
            and not password
        ):
            return JSONResponse({"detail": "Live trading disabled"}, 403)
        if (
            req.method == "POST"
            and int(req.headers.get("content-length", "0") or 0) > 32768
        ):
            return JSONResponse({"detail": "Body too large"}, 413)
        bucket = rates[(req.client.host, req.url.path == "/api/login")]
        now = time.time()
        while bucket and bucket[0] < now - 60:
            bucket.popleft()
        if len(bucket) >= (
            8 if req.url.path == "/api/login" else 300
        ) and not req.url.path.endswith("/emergency"):
            return JSONResponse({"detail": "Rate limit"}, 429)
        bucket.append(now)
        if req.method != "GET" and (
            not origin_ok(req) or req.headers.get("x-nexus") != "1"
        ):
            return JSONResponse({"detail": "Origin denied"}, 403)
        if req.url.path != "/api/login" and not authorized(req):
            return JSONResponse({"detail": "Sign in required"}, 401)
    res = await next(req)
    res.headers["X-Content-Type-Options"] = "nosniff"
    res.headers["Content-Security-Policy"] = (
        "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' ws: wss:; frame-ancestors 'self'"
    )
    if desktop:
        res.headers["Content-Security-Policy"] = (
            "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; connect-src 'self' "
            + desktop.origin.replace("http:", "ws:")
            + "; frame-ancestors 'none'; object-src 'none'; base-uri 'none'; form-action 'none'"
        )
        res.headers["Referrer-Policy"] = "no-referrer"
    res.headers["Cache-Control"] = "no-store"
    return res


class Login(Strict):
    password: str = Field(max_length=256)


@app.post("/api/login")
async def login(body: Login, response: Response):
    global password
    if not password or not secrets.compare_digest(
        body.password.encode(), password.encode()
    ):
        raise HTTPException(401, "Invalid credentials")
    if getattr(app.state, "desktop", None):
        password = secrets.token_urlsafe(32)
    for expired in [k for k, v in sessions.items() if v <= time.time()]:
        sessions.pop(expired, None)
    key = secrets.token_urlsafe(32)
    sessions[key] = time.time() + 28800
    response.set_cookie(
        "nexus",
        key,
        max_age=28800,
        httponly=True,
        secure=on_render() or os.getenv("COOKIE_SECURE") == "1",
        samesite="strict",
    )
    return {"ok": True}


@app.post("/api/logout")
def logout(request: Request, response: Response):
    sessions.pop(request.cookies.get("nexus"), None)
    response.delete_cookie("nexus")
    return {"ok": True}


@app.get("/health")
@app.head("/health", include_in_schema=False)
async def health(response: Response):
    ok = all(e.healthy for e in engines.values())
    if not ok:
        response.status_code = 503
    return {
        "ok": ok,
        "market": engines["paper"].fresh(int(time.time())),
    }


@app.get("/api/memes")
async def meme_page(page: int = 1):
    if not 1 <= page <= 500:
        raise HTTPException(422, "Invalid page")
    if os.getenv("NEXUS_OFFLINE"):
        raise HTTPException(503, "Offline · CoinGecko unavailable")
    try:
        return await app.state.memes.page(page)
    except ValueError as ex:
        raise HTTPException(503, str(ex))


@app.post("/api/memes/test")
async def meme_test(study: Study):
    if app.state.live.running or os.getenv("NEXUS_OFFLINE"):
        raise HTTPException(409, "Paper research unavailable")
    try:
        app.state.memes.command(engines["paper"], study, int(time.time()))
    except ValueError as ex:
        raise HTTPException(409, str(ex))
    return {"ok": True}


@app.get("/api/{mode}/state")
async def snapshot(mode: Mode):
    return dict(
        **engines[mode].snapshot(),
        inbox=engines[mode].db.inbox(mode),
        auth=bool(password),
        studyError=app.state.memes.error if mode == "paper" else None,
        desktop=bool(getattr(app.state, "desktop", None)),
        live=app.state.live.state(),
        strategies=STRATEGIES,
        otherRunning=engines["demo" if mode == "paper" else "paper"].state["running"],
    )


@app.post("/api/desktop/kraken", include_in_schema=False)
async def desktop_account(request: Request):
    local = getattr(app.state, "desktop", None)
    if (
        not local
        or not password
        or not authorized(request)
        or os.getenv("NEXUS_OFFLINE")
        or os.getenv("NEXUS_LIVE") != "off"
    ):
        raise HTTPException(403, "Only available from the local launcher")
    return await local.check(request, app.state.live.http)


@app.get("/api/research")
async def model_results():
    return {
        "reports": [frozen(k)["report"] for k in ("K2", "D1", "K1")],
        "observations": monitor(engines["paper"], int(time.time())),
    }


@app.get("/api/sizing/{symbol}")
async def estimate_size(symbol: str, capital: Decimal):
    engine = engines["paper"]
    if (
        not capital.is_finite()
        or not 1 <= capital <= 10**9
        or capital.as_tuple().exponent < -2
    ):
        raise HTTPException(
            422, "Enter a positive USD balance with at most two decimals"
        )
    if os.getenv("NEXUS_OFFLINE"):
        raise HTTPException(409, "Offline · public comparison unavailable")
    try:
        return await app.state.sizing.compare(
            symbol, capital, engine.state["config"]["rules"], engine
        )
    except Blocked as ex:
        raise HTTPException(409, str(ex))


class Acknowledge(Strict):
    through: int = Field(gt=0, le=2**63 - 1)


@app.get("/api/{mode}/notifications")
async def inbox(mode: Mode, before: int | None = None):
    if before is not None and not 0 < before < 2**63:
        raise HTTPException(422, "Invalid notification cursor")
    return engines[mode].db.inbox(mode, before)


@app.post("/api/{mode}/notifications/read")
async def read_notifications(mode: Mode, body: Acknowledge):
    db = engines[mode].db
    try:
        db.acknowledge(mode, body.through)
    except ValueError as ex:
        raise HTTPException(409, str(ex))
    return db.inbox(mode)


@app.get("/api/{mode}/bars/{symbol}")
async def bars(mode: Mode, symbol: str):
    engine = engines[mode]
    rows = engine.bars.get(symbol, [])
    tick = engine.ticks.get(symbol)
    if tick and rows and rows[-1][0] == tick[0] and 0 <= time.time() - tick[0] < 60:
        rows = [*rows[:-1], tick]
    return dict(
        source="Kraken" if mode == "paper" else "Demo",
        bars=rows,
    )


@app.get("/api/{mode}/history/{kind}")
async def history(
    mode: Mode,
    kind: Literal[
        "order",
        "execution",
        "signal",
        "event",
        "deposit",
        "equity",
        "version",
        "backtest",
    ],
):
    return engines[mode].db.history(mode, kind, 500)


class Command(Strict):
    action: Literal[
        "start",
        "pause",
        "stop",
        "unlock",
        "reset",
        "config",
        "choose",
        "chooseEight",
        "enableTrials",
        "disableTrials",
        "watch",
        "order",
        "basket",
        "cancel",
        "close",
    ]
    config: Config | None = None
    balance: float = Field(10000, ge=1, le=1e9)
    confirm: bool = False
    symbol: str = Field("", max_length=64)
    symbols: list[str] = Field(default_factory=list, max_length=20)
    key: str = Field("", max_length=64)
    side: Literal["BUY", "SELL"] = "BUY"
    amount: float = Field(0, ge=0, le=1e9)
    limit: float | None = Field(None, gt=0, le=1e12)


def validate_config(config):
    if config and any(
        k not in STRATEGIES or not 0 <= v <= 100 for k, v in config.strategies.items()
    ):
        raise HTTPException(422, "Invalid strategy threshold")


@app.post("/api/{mode}/command")
async def command(mode: Mode, cmd: Command):
    e = engines[mode]
    validate_config(cmd.config)
    if app.state.live.running and cmd.action not in ("stop", "watch"):
        raise HTTPException(409, "Stop live session first")
    if cmd.action == "stop":
        app.state.live.stop("Emergency stop")
    try:
        e.command(cmd, int(time.time()))
    except ValueError as ex:
        rows = []
        log(rows, "Risk", str(ex))
        e.commit(e.state, rows)
        raise HTTPException(409, str(ex))
    return {"ok": True}


@app.post("/api/emergency")
async def emergency():
    app.state.live.stop("Emergency stop")
    failed = False
    for e in engines.values():
        try:
            e.command(Command(action="stop"), int(time.time()))
        except Exception:
            failed = True
            pause(e.state, [], "Storage fault", True)
    if failed:
        raise HTTPException(503, "Stopped in memory. Check storage before restart.")
    return {"ok": True}


def operator(request):
    if (
        not password
        or not request.cookies.get("nexus")
        or request.headers.get("origin") != os.getenv("NEXUS_ORIGIN")
    ):
        raise HTTPException(403, "Authenticated HTTPS session required")
    return request.cookies["nexus"]


@app.post("/api/live/account")
async def live_account(body: AccountQuery, request: Request):
    operator(request)
    live = app.state.live
    if live.lock.locked():
        raise HTTPException(409, "Exchange request already in progress")
    async with live.lock:
        try:
            return await live.inspect_account(body)
        except Blocked as ex:
            raise HTTPException(409, str(ex))
        except Exception:
            raise HTTPException(
                503, "Account check failed. Verify credentials and connectivity."
            )


@app.post("/api/live/reconcile")
async def live_reconcile(body: Recovery, request: Request):
    operator(request)
    live = app.state.live
    if live.lock.locked():
        raise HTTPException(409, "Exchange request already in progress")
    async with live.lock:
        try:
            return await live.recover(body.id)
        except Blocked as ex:
            raise HTTPException(409, str(ex))
        except Exception:
            raise HTTPException(
                503, "Verification incomplete. Check exchange records and storage."
            )


@app.post("/api/live/prepare")
async def live_prepare(m: Mandate, request: Request):
    session = operator(request)
    live = app.state.live
    if live.lock.locked() or engines["demo"].state["running"]:
        raise HTTPException(409, "Pause other sessions and retry")
    async with live.lock:
        try:
            return await live.prepare(m, session)
        except Blocked as ex:
            raise HTTPException(409, str(ex))
        except Exception:
            raise HTTPException(
                503, "Verification failed. Check credentials and venue availability."
            )


@app.post("/api/live/start")
async def live_start(a: Authorization, request: Request):
    session = operator(request)
    if engines["demo"].state["running"] or app.state.live.lock.locked():
        raise HTTPException(409, "Another session is active")
    try:
        app.state.live.start(a, session)
    except Blocked as ex:
        raise HTTPException(409, str(ex))
    return {"ok": True}


@app.post("/api/live/stop")
async def live_stop():
    app.state.live.stop("Session stopped · check venue positions")
    return {"ok": True}


class Replay(Strict):
    symbol: str
    balance: float = Field(10000, ge=1, le=1e9)
    spread: float = Field(0.08, gt=0, le=5)
    config: Config


lock = asyncio.Lock()


@app.post("/api/{mode}/backtest")
async def backtest(mode: Mode, b: Replay):
    validate_config(b.config)
    e = engines[mode]
    series = [x[:] for x in e.settled(b.symbol) if x[0] + 60 <= time.time()]
    if lock.locked():
        raise HTTPException(409, "Lab is busy")
    async with lock:
        try:
            result = await asyncio.to_thread(
                experiment,
                b.symbol,
                series,
                b.balance,
                b.config,
                b.spread,
                mode == "paper",
            )
        except ValueError as ex:
            raise HTTPException(422, str(ex))
        e.commit(
            e.state,
            [
                (
                    "backtest",
                    dict(
                        time=int(time.time()),
                        inputs=b.model_dump(),
                        bars=series,
                        stats=result["stats"],
                        modelRuns=result.get("modelRuns", {}),
                    ),
                    None,
                )
            ],
        )
        return result


@app.websocket("/ws")
async def socket(ws: WebSocket):
    desktop = getattr(app.state, "desktop", None)
    if not authorized(ws) or not origin_ok(ws) or (desktop and not desktop.local(ws)):
        return await ws.close()
    await ws.accept()
    last = -1
    try:
        while authorized(ws):
            seq = engines["paper"].db.seq
            if seq != last:
                await ws.send_json({"revision": seq})
                last = seq
            try:
                msg = await asyncio.wait_for(ws.receive(), 1)
                if msg["type"] == "websocket.disconnect":
                    break
            except TimeoutError:
                pass
    except (OSError, RuntimeError):
        pass


app.mount("/", StaticFiles(directory="dist", html=True, check_dir=False))
