"""Single-writer snapshot + append-only journal. Save both in one transaction."""

import json
import os
import time
from pathlib import Path

from sqlalchemy import create_engine, text

from .broker import account, d
from .quant import Config


class Store:
    def __init__(self, url=None):
        self.db = create_engine(
            url or os.getenv("DATABASE_URL", "sqlite:///nexus.db"),
            pool_pre_ping=True,
            hide_parameters=True,
        )
        sql = "\n".join(f.read_text() for f in sorted(Path("migrations").glob("*.sql")))
        self.pg = self.db.dialect.name == "postgresql"
        if self.pg:
            sql = sql.replace("seq INTEGER", "seq SERIAL")
        with self.db.begin() as c:
            if not self.pg and c.exec_driver_sql("PRAGMA quick_check").scalar() != "ok":
                raise RuntimeError("Integrity check failed")
            for statement in sql.split(";"):
                if statement.strip():
                    c.exec_driver_sql(statement)
        self.seq = 0

    def get(self, mode):
        with self.db.connect() as c:
            v = c.execute(
                text("select payload from state where mode=:m"), dict(m=mode)
            ).scalar()
            return json.loads(v) if isinstance(v, str) else v

    def history(self, mode, kind, limit=100, aid=None):
        with self.db.connect() as c:
            query = (
                "SELECT payload FROM journal WHERE mode=:m AND kind=:k "
                + ("AND account=:a " if aid else "")
                + "ORDER BY seq DESC LIMIT :n"
            )
            return [
                json.loads(v) if isinstance(v, str) else v
                for v in c.execute(
                    text(query), dict(m=mode, k=kind, n=limit, a=aid)
                ).scalars()
            ]

    def seen(self, key):
        with self.db.connect() as c:
            return c.execute(
                text("SELECT 1 FROM journal WHERE ref=:k"), dict(k=key)
            ).scalar()

    def save(self, mode, state, rows, bars=None):
        dump = lambda x: json.dumps(x, allow_nan=False, separators=(",", ":"))
        with self.db.begin() as c:
            c.execute(
                text(
                    "INSERT INTO state VALUES (:m,:p) ON CONFLICT(mode) DO UPDATE SET payload=excluded.payload"
                ),
                dict(m=mode, p=dump(state)),
            )
            if rows:
                c.execute(
                    text(
                        "INSERT INTO journal(mode,account,ts,kind,ref,payload) VALUES(:m,:a,:t,:k,:r,:p)"
                    ),
                    [
                        dict(
                            m=mode,
                            a=state["account"]["id"],
                            t=int(time.time()),
                            k=k,
                            r=r,
                            p=dump(v),
                        )
                        for k, v, r in rows
                    ],
                )
                alerts = [
                    dict(m=mode, t=value["time"], c=value["type"], p=dump(value))
                    for kind, value, _ in rows
                    if kind == "event" and value["type"] != "Scan"
                ]
                if alerts:
                    c.execute(
                        text(
                            "INSERT INTO notifications(mode,ts,category,payload) VALUES (:m,:t,:c,:p)"
                        ),
                        alerts,
                    )
            if bars:
                c.execute(
                    text(
                        "INSERT INTO candles VALUES (:src,:s,:t,:p) ON CONFLICT(source,symbol,ts) DO UPDATE SET payload=excluded.payload"
                    ),
                    [
                        dict(src="Kraken", s=s, t=b[0], p=dump(b))
                        for s, series in bars.items()
                        for b in series
                    ],
                )
                c.execute(
                    text("DELETE FROM candles WHERE ts<:t"),
                    dict(t=int(time.time()) - 86400 * 30),
                )
        if rows or not bars:
            self.seq += 1

    def inbox(self, mode, before=None):
        # Server-assigned cursor prevents a delayed acknowledgement swallowing newer alerts.
        with self.db.connect() as c:
            query = (
                "SELECT seq,acknowledged,payload FROM notifications WHERE mode=:mode "
            )
            if before:
                query += "AND seq<:before "
            rows = c.execute(
                text(query + "ORDER BY seq DESC LIMIT 51"),
                dict(mode=mode, before=before),
            ).all()
            unread = c.execute(
                text(
                    "SELECT COUNT(*) FROM notifications WHERE mode=:mode AND acknowledged IS NULL"
                ),
                dict(mode=mode),
            ).scalar_one()
        items = [
            dict(
                **(json.loads(v) if isinstance(v, str) else v),
                seq=seq,
                read=ack is not None,
            )
            for seq, ack, v in rows[:50]
        ]
        return dict(items=items, unread=unread, more=len(rows) > 50)

    def acknowledge(self, mode, through):
        with self.db.begin() as c:
            if not c.execute(
                text("SELECT 1 FROM notifications WHERE mode=:m AND seq=:s"),
                dict(m=mode, s=through),
            ).scalar():
                raise ValueError("Unknown notification")
            c.execute(
                text(
                    "UPDATE notifications SET acknowledged=:now WHERE mode=:m AND seq<=:s AND acknowledged IS NULL"
                ),
                dict(now=int(time.time()), m=mode, s=through),
            )
        self.seq += 1

    def reconcile(self, mode, a):
        with self.db.connect() as c:
            cash = d(0)
            qty = {}
            for payload in c.execute(
                text(
                    "SELECT payload FROM journal WHERE account=:id AND kind IN ('deposit','execution') ORDER BY seq"
                ),
                dict(id=a["id"]),
            ).scalars():
                v = json.loads(payload) if isinstance(payload, str) else payload
                if "deposit" in v:
                    cash += d(v["deposit"])
                    continue
                direction = 1 if v["side"] == "BUY" else -1
                sym = v["symbol"]
                qty[sym] = qty.get(sym, d(0)) + direction * d(v["qty"])
                cash = cash - direction * d(v["value"]) - d(v["fee"])
            return abs(cash - d(a["cash"])) < d("1e-16") and {
                s: q for s, q in qty.items() if q
            } == {s: d(p["qty"]) for s, p in a["positions"].items()}

    def live_write(self, order):
        with self.db.begin() as c:
            c.execute(
                text(
                    "INSERT INTO live_journal(ts,client_id,status,payload) VALUES (:t,:id,:s,:p)"
                ),
                dict(
                    t=int(time.time()),
                    id=order["id"],
                    s=order["status"],
                    p=json.dumps(order, allow_nan=False),
                ),
            )
        self.seq += 1

    def live_latest(self):
        with self.db.connect() as c:
            rows = c.execute(
                text(
                    "SELECT payload FROM live_journal WHERE seq IN (SELECT MAX(seq) FROM live_journal GROUP BY client_id) ORDER BY seq DESC"
                )
            ).scalars()
            return [json.loads(v) if isinstance(v, str) else v for v in rows]


def initial(balance, now):
    return dict(
        account=account(balance, now),
        config=Config(
            strategies={**Config().strategies, "Meme momentum": 70}
        ).model_dump(),
        running=False,
        emergency=False,
        watch=[],
        focus=None,
    )


def log(rows, kind, message, symbol="", now=None):
    rows.append(
        (
            "event",
            dict(
                time=now or int(time.time()), type=kind, message=message, symbol=symbol
            ),
            None,
        )
    )
