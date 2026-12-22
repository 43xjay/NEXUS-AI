import time
from copy import deepcopy

from . import broker
from .quant import (
    BOT_LIMIT,
    PAPER_MEMES,
    PAPER_MARKETS,
    SYMBOLS,
    Config,
    assess,
    saved_config,
)
from .selection import priority
from .store import initial, log


def pause(state, rows, message, emergency=False):
    state.update(running=False, emergency=emergency or state["emergency"])
    for o in state["account"]["pending"].values():
        o.update(status="Canceled")
        rows.append(("order", o, None))
    state["account"]["pending"].clear()
    for study in state.get("studies", {}).values():
        study.update(status="Canceled")
        rows.append(("study", study, None))
    state.pop("studies", None)
    log(rows, "Emergency" if emergency else "Paused", message)


SETTINGS = {"config", "choose", "chooseEight", "enableTrials", "disableTrials"}


class Engine:
    def __init__(self, db, mode):
        self.db = db
        self.mode = mode
        self.markets = dict(SYMBOLS if mode == "demo" else PAPER_MARKETS)
        self.quotes = {}
        self.bars = {}
        self.ticks = {}
        self.signals = {}
        self.tokens = []
        self.latency = None
        self.epoch = 0
        self.error = None
        self.dex = "Waiting"
        self.lastSnapshot = 0
        self.lastScan = {}
        self.deferred = set()
        self.healthy = True
        self.focus = None
        self.stream = "REST"
        self.state = db.get(mode)
        rows = []
        if not self.state:
            self.state = initial(10000, int(time.time()))
            if mode == "paper":
                self.state["config"].update(
                    markets=list(self.markets), autoPick=True, botChooses=True
                )
            rows.append(("deposit", dict(deposit="10000"), None))
            log(rows, "System", "Virtual account initialized")
        else:
            self.state["config"] = saved_config(self.state["config"])
            pause(self.state, rows, "Restarted · execution disarmed")
            if not db.reconcile(mode, self.state["account"]):
                self.healthy = False
                pause(self.state, rows, "Ledger mismatch · account locked", True)
            if mode == "paper":
                self.tokens = (
                    db.history(mode, "tokens", 1)[0]
                    if db.history(mode, "tokens", 1)
                    else []
                )
        self.commit(self.state, rows)

    def commit(self, state, rows, bars=None):
        try:
            self.db.save(self.mode, state, rows, bars)
        except Exception:
            self.healthy = False
            pause(self.state, [], "Storage fault", True)
            self.error = "Storage fault · restart required"
            raise
        self.state = state

    def fresh(self, now):
        return (
            self.healthy
            and not self.error
            and bool(self.quotes)
            and all(-2 <= now - q["time"] <= 20 for q in self.quotes.values())
        )

    def failure(self, reason):
        if self.error == reason and not self.state["running"]:
            return
        self.error = reason
        self.epoch += 1
        st = deepcopy(self.state)
        rows = []
        pause(st, rows, reason)
        self.commit(st, rows)

    def command(self, cmd, now):
        st = deepcopy(self.state)
        a = st["account"]
        rows = []
        action = cmd.action
        if action == "unlock" and a["pending"]:
            raise ValueError("Wait for pending exits")
        if action in ("pause", "stop"):
            pause(
                st,
                rows,
                "Emergency stop · open positions retained"
                if action == "stop"
                else "Trading paused",
                action == "stop",
            )
        elif action == "unlock":
            if not self.healthy:
                raise ValueError("Reconciliation required")
            st.update(emergency=False, running=False)
            log(rows, "System", "Emergency lock cleared · paused")
        elif action == "start":
            if st["emergency"] or not self.fresh(now):
                raise ValueError("Fresh data and an unlocked account required")
            if not self.db.reconcile(self.mode, a):
                self.healthy = False
                self.failure("Balance discrepancy")
                raise ValueError("Ledger mismatch")
            reason = broker.halt(
                a, broker.mark(a, self.quotes, now), Config(**st["config"]).rules
            )
            if reason:
                raise ValueError(reason)
            cfg = Config(**st["config"])
            st.update(running=True)
            scope = "Bot chooses" if cfg.botChooses else "Custom list"
            log(
                rows,
                "System",
                f"Started · {scope} · {len(cfg.universe(self.markets))} markets · {cfg.rules.slots} position limit",
            )
        elif action == "reset":
            if st["running"] or a["pending"] or not cmd.confirm:
                raise ValueError("Pause and confirm reset")
            st["account"] = broker.account(cmd.balance, now)
            self.lastSnapshot = 0
            rows.append(
                ("deposit", dict(deposit=str(cmd.balance), previous=a["id"]), None)
            )
            log(rows, "System", "New virtual account · prior history archived")
        elif action in SETTINGS:
            if st["running"] or a["pending"]:
                raise ValueError("Pause before changing limits or coin selection")
            if action in ("enableTrials", "disableTrials"):
                if (
                    self.mode != "paper"
                    or not st["config"]["botChooses"]
                    or cmd.config is not None
                ):
                    raise ValueError("Use Bot chooses in paper mode to change trials")
                cfg = Config(
                    **{**st["config"], "paperTrials": action == "enableTrials"}
                )
            elif action in ("choose", "chooseEight"):
                # Read limits from the current server state, never a stale tab.
                if cmd.config is not None:
                    raise ValueError("Coin selection cannot change risk settings")
                cfg = Config(**{**st["config"], "botChooses": True})
                if action == "chooseEight":
                    cfg.rules.slots = BOT_LIMIT
            else:
                cfg = cmd.config
            if cfg is None or not set(cfg.markets) <= self.markets.keys():
                raise ValueError("Unsupported market for this mode")
            if cfg.paperTrials and self.mode != "paper":
                raise ValueError("Trials are restricted to paper trading")
            rows.append(("version", dict(time=now, config=st["config"]), None))
            st["config"] = cfg.model_dump()
            log(
                rows,
                "System",
                f"Bot chooses across all supported markets · up to {cfg.rules.bot_limit} picks"
                + (
                    " · paper trials enabled"
                    if cfg.paperTrials
                    else " · strict history"
                )
                if cfg.botChooses
                else "Custom market configuration saved",
            )
        elif action == "watch":
            key = cmd.symbol
            if key in st["watch"]:
                st["watch"].remove(key)
            elif key in self.markets or any(t["address"] == key for t in self.tokens):
                st["watch"].append(key)
            else:
                raise ValueError("Unknown market")
        elif action == "cancel":
            o = a["pending"].pop(cmd.key, None)
            if not o:
                raise ValueError("Order no longer pending")
            o.update(status="Canceled")
            rows.append(("order", o, None))
            log(rows, "Order", "Order canceled", o["symbol"])
        else:
            if not self.fresh(now):
                raise ValueError("Market data unavailable")
            if not cmd.key or self.db.seen(cmd.key):
                raise ValueError("Missing or repeated request ID")
            if action == "close":
                if not cmd.confirm or not a["positions"]:
                    raise ValueError("Confirm close of open positions")
                pause(st, rows, "Close requested · strategies paused")
                for sym in a["positions"]:
                    self.queue(st, rows, sym, "SELL", 0, now, key=cmd.key + sym)
                rows.append(("close", dict(time=now), cmd.key))
            else:
                if not st["running"] or st["emergency"]:
                    raise ValueError("Start paper engine first")
                if action == "basket":
                    if (
                        not cmd.confirm
                        or len(cmd.symbols) < 2
                        or cmd.side != "BUY"
                        or cmd.limit is not None
                        or cmd.symbol
                        or len(set(cmd.symbols)) != len(cmd.symbols)
                        or not set(cmd.symbols) <= self.markets.keys()
                    ):
                        raise ValueError("Confirm a basket of distinct spot markets")
                    # Work on the same transactional copy. Nothing is queued if
                    # any leg is rejected. Fills still require individual quotes.
                    for sym in cmd.symbols:
                        try:
                            self.queue(st, rows, sym, "BUY", cmd.amount, now)
                        except ValueError as ex:
                            raise ValueError(f"{sym} · {ex}") from ex
                    rows.append(
                        ("basket", dict(time=now, symbols=cmd.symbols), cmd.key)
                    )
                else:
                    self.queue(
                        st,
                        rows,
                        cmd.symbol,
                        cmd.side,
                        cmd.amount,
                        now,
                        cmd.limit,
                        cmd.key,
                    )
        self.commit(st, rows)
        if action in SETTINGS or action in ("start", "stop", "reset"):
            self.epoch += 1
            self.deferred.clear()
            self.lastScan.clear()
        if action in SETTINGS and self.quotes:
            self.signals = self.scan(cfg, now)

    def settled(self, sym):
        # Kraken always returns the in-progress candle last. Even if a minute
        # boundary has passed, wait until the provider confirms the final OHLC.
        bars = self.bars.get(sym, [])
        return bars[:-1] if self.mode == "paper" else bars

    def scan(self, cfg, now):
        signals = {}
        allowed = set(cfg.universe(self.markets))
        for sym, q in self.quotes.items():
            s = assess(q, self.settled(sym), cfg, now)
            if sym not in allowed and s["decision"] != "REJECT":
                s.update(
                    decision="HOLD",
                    strategy="Market selection",
                    reason="Automatic entries disabled for this coin",
                )
            signals[sym] = s
        return signals

    def queue(
        self, st, rows, sym, side, amount, now, limit=None, key=None, signal=None
    ):
        a = st["account"]
        if sym not in self.signals:
            raise ValueError("Unknown instrument")
        if any(o["symbol"] == sym for o in a["pending"].values()):
            raise ValueError("Order pending")
        o = broker.order(
            sym,
            side,
            amount,
            signal or dict(strategy="Manual", reason="Operator request"),
            now,
            limit,
            key,
        )
        if side == "BUY" and signal and st["config"]["botChooses"]:
            o["botChoice"] = True
        broker.validate(
            a,
            broker.marks(a, self.quotes),
            self.quotes[sym],
            self.signals[sym],
            o,
            Config(**st["config"]).rules,
            now,
            reserve=True,
        )
        a["pending"][o["id"]] = o
        rows.append(("order", deepcopy(o), o["id"]))
        if o.get("trial"):
            log(rows, "Order", "Paper trial · quarter size · awaiting next quote", sym)
        elif o.get("botChoice"):
            log(
                rows,
                "Order",
                f"Bot chose {sym} · {signal['edge']['adjusted']:+.2f}% adjusted estimate · awaiting next quote",
                sym,
            )
        else:
            log(rows, "Order", side + " approved · awaiting next quote", sym)

    def tick(self, quotes, now):
        account = self.state["account"]
        required = set(account["positions"]) | {
            o["symbol"] for o in account["pending"].values()
        }
        if not quotes or not required <= quotes.keys():
            return self.failure("Missing quote for an active market")
        if any(not -2 <= now - q["time"] <= 20 for q in quotes.values()):
            return self.failure("Stale quotes")
        if (
            self.quotes
            and next(iter(quotes.values()))["time"]
            <= next(iter(self.quotes.values()))["time"]
        ):
            return
        st = deepcopy(self.state)
        a = st["account"]
        rows = []
        cfg = Config(**st["config"])
        r = cfg.rules
        if now // 86400 != a["day"]:
            log(
                rows,
                "Summary",
                f"UTC close · cash ${float(a['cash']):,.2f} · realized ${float(a['realized']):,.2f}",
            )
        if not self.quotes or self.error:
            log(rows, "System", f"{len(quotes)} markets connected · {self.mode} mode")
        self.quotes = quotes
        self.error = None
        m = broker.mark(a, quotes, now)
        self.signals = self.scan(cfg, now)
        rows.append(("quotes", quotes, None))
        if not self.healthy:
            return
        if st["running"] and any(
            not self.signals[k]["checks"]["Continuous history"] for k in a["positions"]
        ):
            pause(st, rows, "Position history stale or unavailable")
        if st["running"] and (reason := broker.halt(a, m, r)):
            pause(st, rows, reason)
        for key, o in list(a["pending"].items()):
            sym = o["symbol"]
            q = quotes[sym]
            if q["time"] <= o["time"]:
                continue
            try:
                if (
                    o["strategy"] != "Manual"
                    and o["side"] == "BUY"
                    and (
                        self.signals[sym]["decision"] != "BUY"
                        or self.signals[sym]["strategy"] != o["strategy"]
                        or bool(self.signals[sym].get("trial")) != bool(o.get("trial"))
                    )
                ):
                    raise ValueError("Signal expired before execution")
                if not broker.fill(a, m, q, self.signals[sym], o, r, now):
                    continue
                rows.append(("execution", o, "fill-" + key))
                log(
                    rows,
                    "Trade",
                    f"{o['side']} · ${float(o['value']):,.2f} · {o['status']}",
                    sym,
                )
                m = broker.mark(a, quotes, now)
            except ValueError as exc:
                o.update(status="Failed", error=str(exc))
                log(rows, "Risk", str(exc), sym)
            rows.append(("order", o, None))
            del a["pending"][key]
            if o.get("error") == "Slippage limit":
                pause(st, rows, "Slippage limit")
                break
        if st["running"] and (reason := broker.halt(a, m, r)):
            pause(st, rows, reason)
        # Process held positions first. Pending exits never release buying capacity.
        for sym, s in sorted(
            self.signals.items(),
            key=lambda item: (item[0] not in a["positions"], priority(item)),
        ):
            p = a["positions"].get(sym)
            if p:
                reason = broker.exit_reason(p, r, now)
                s.update(
                    decision="SELL" if reason else "HOLD",
                    reason=reason or "Monitoring position",
                    strategy=p["strategy"],
                )
            fingerprint = (
                now // 60,
                s["decision"],
                s["reason"] if s["decision"] == "REJECT" else s["strategy"],
                bool(s.get("trial")),
                st["running"],
            )
            changed = self.lastScan.get(sym) != fingerprint
            if changed:
                self.lastScan[sym] = fingerprint
                rows.append(("signal", dict(symbol=sym, **s), None))
            pending = any(o["symbol"] == sym for o in a["pending"].values())
            # Reconsider only proposals that never obtained a reservation.
            # A rejected runner-up can take a freed slot on the next quote,
            # without resubmitting a canceled, pending or failed order.
            retry = sym in self.deferred
            self.deferred.discard(sym)
            if (
                st["running"]
                and not pending
                and s["decision"] in ("BUY", "SELL")
                and (changed or p or retry)
            ):
                try:
                    self.queue(st, rows, sym, s["decision"], 0, now, signal=s)
                except ValueError as e:
                    if cfg.botChooses and s["decision"] == "BUY":
                        self.deferred.add(sym)
                    s.update(decision="REJECT", reason=str(e))
                    if changed:
                        log(rows, "Risk", str(e), sym)
        if (
            not st["running"]
            and not st["emergency"]
            and any(o["side"] == "BUY" for o in a["pending"].values())
        ):
            pause(st, rows, "Order state mismatch", True)
        ready = [s for s in quotes if self.signals[s]["features"]]
        if ready:
            sym = ready[(now // 5) % len(ready)]
            s = self.signals[sym]
            if self.focus != sym:
                self.focus = sym
                log(rows, "Scan", f"{s['decision']} · {s['reason']}", sym)
        if now - self.lastSnapshot >= 60 or any(k == "execution" for k, _, _ in rows):
            rows.append(("equity", [now, m["equity"], m["dd"]], None))
            self.lastSnapshot = now
        if any(kind == "execution" for kind, _, _ in rows):
            rows.append(
                (
                    "balance",
                    dict(cash=a["cash"], positions=a["positions"], time=now),
                    None,
                )
            )
        self.commit(st, rows)

    def selection(self, now):
        cfg = Config(**self.state["config"])
        universe = cfg.universe(self.markets)
        account = self.state["account"]
        current = self.fresh(now)
        signals = {
            k: self.signals[k] for k in universe if current and k in self.signals
        }
        held = set(account["positions"])
        pending = {o["symbol"] for o in account["pending"].values()}
        ordered = sorted(signals.items(), key=priority)
        candidates = [
            k for k, s in ordered if s["decision"] == "BUY" and k not in held | pending
        ]
        watching = []
        if cfg.botChooses:
            # Preview the same reservations as the worker on a private copy.
            # Fill remaining display slots with screened HOLDs for observation
            # only. They cannot reserve real capacity or enter the order journal.
            preview = deepcopy(account)
            marks = broker.marks(preview, self.quotes)

            def fits(sym):
                order = broker.order(
                    sym, "BUY", 0, signals[sym], now, key="preview-" + sym
                )
                order["botChoice"] = True
                try:
                    broker.validate(
                        preview,
                        marks,
                        self.quotes[sym],
                        signals[sym],
                        order,
                        cfg.rules,
                        now,
                        reserve=True,
                    )
                except ValueError:
                    return False
                preview["pending"][order["id"]] = order
                return True

            candidates = (
                [sym for sym in candidates if fits(sym)]
                if not self.state["emergency"]
                else []
            )
            if cfg.strategies and not self.state["emergency"]:
                for sym, s in sorted(
                    signals.items(), key=lambda item: (-item[1]["score"], item[0])
                ):
                    if (
                        sym not in held | pending
                        and s["decision"] == "HOLD"
                        and all(s["checks"].values())
                        and fits(sym)
                    ):
                        watching.append(sym)
        # One mutually exclusive status per enabled symbol, independent of
        # whether the operator has armed the paper worker.
        groups = {}
        for sym in universe:
            s = signals.get(sym)
            if sym in held or sym in pending:
                label = "Held or queued"
            elif not current or not s or not s["checks"]["Continuous history"]:
                label = "Waiting for data"
            elif not all(s["checks"].values()):
                label = "Market checks failed"
            elif sym in candidates:
                label = "Eligible"
            elif s["decision"] in ("BUY", "REJECT"):
                label = "Risk or capacity limit"
            elif s.get("edge"):
                label = (
                    "Too few matches"
                    if s["edge"]["adjusted"] is None
                    else "Below entry margin"
                )
            elif s["strategy"] == "Strategy scan":
                label = "No strategy signal"
            else:
                label = "Move below costs"
            groups.setdefault(label, []).append(sym)
        return dict(
            groups=groups,
            limit=cfg.rules.bot_limit if cfg.botChooses else cfg.rules.slots,
            watching=watching,
            total=len(universe),
            ready=sum(s["checks"]["Continuous history"] for s in signals.values()),
            passed=sum(all(s["checks"].values()) for s in signals.values()),
            candidates=candidates,
            ranked=[k for k, s in ordered if s.get("edge") and k not in held],
        )

    def snapshot(self):
        now = int(time.time())
        a = self.state["account"]
        hist = self.db.history
        return dict(
            **self.state,
            mode=self.mode,
            time=now,
            metrics=broker.marks(a, self.quotes),
            selection=self.selection(now),
            markets=self.markets,
            memeCoins=sorted(PAPER_MEMES.intersection(self.markets)),
            studyResults=hist(self.mode, "study_result", 10, a["id"])
            if self.mode == "paper"
            else [],
            quotes=self.quotes,
            signals=self.signals,
            tokens=self.tokens,
            focusSymbol=self.focus,
            latency=self.latency,
            error=self.error,
            healthy=self.healthy,
            fresh=self.fresh(now),
            dex=self.dex,
            stream=self.stream,
            spark={s: [b[4] for b in bars[-90::2]] for s, bars in self.bars.items()},
            events=hist(self.mode, "event"),
            trades=hist(self.mode, "execution", 500, a["id"]),
            orders=hist(self.mode, "order", 100, a["id"]),
            versions=[
                {**v, "config": saved_config(v["config"])}
                for v in hist(self.mode, "version", 10)
            ],
            curve=hist(self.mode, "equity", 1440, a["id"])[::-1],
        )
