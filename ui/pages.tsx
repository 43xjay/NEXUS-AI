import { useState, type ReactNode, useEffect } from "react";
import {
  Star,
  ArrowRight,
  ZoomIn,
  ZoomOut,
  Download,
  ShieldCheck,
} from "lucide-react";
import {
  money,
  pct,
  tone,
  color,
  clock,
  short,
  api,
  stamp,
  type Inbox,
  type Order,
  type Props,
  type Token,
  type Report,
  type Config,
  type State,
} from "./api";
import { Basket, Markets } from "./markets";
import { AutoPick, MemeLab } from "./memes";
import { ModelLab } from "./models";
import { Coin, Spark } from "./visual";
import {
  ChartPanel,
  Positions,
  Trades,
  ActivityFeed,
  Decision,
  Overview,
} from "./dashboard";
const ruleNames: Record<string, string> = {
  allocation: "Max position %",
  exposure: "Total exposure %",
  slots: "Position limit",
  memeSlots: "Meme position limit",
  memeExposure: "Meme exposure %",
  daily: "Daily loss %",
  drawdown: "Drawdown %",
  lossLimit: "Consecutive losses",
  stop: "Stop loss %",
  target: "Take profit %",
  trail: "Trailing stop %",
  expiry: "Expiration (minutes)",
  cooldown: "Cooldown (minutes)",
  volume: "Min 24h volume ($)",
  depth: "Min top depth ($)",
  spread: "Max spread %",
  slippage: "Max slippage %",
  fee: "Taker fee %",
  maxFee: "Max fee %",
  risk: "Max loss per trade %",
  history: "Min closed bars",
  age: "Min pool age (minutes)",
  concentration: "Max top 10 %",
  pool: "Min pool liquidity ($)",
};
function Card({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section className="panel card">
      <h2>{title}</h2>
      {children}
    </section>
  );
}
function Data({ data }: { data: Record<string, ReactNode> }) {
  return (
    <div className="data">
      {Object.entries(data).map(([k, v]) => (
        <div key={k}>
          <small>{k}</small>
          <b>{v ?? "Unknown"}</b>
        </div>
      ))}
    </div>
  );
}
function Checks({ checks }: { checks: Record<string, boolean | null> }) {
  return (
    <>
      <div className="checks">
        {Object.entries(checks).map(([k, v]) => (
          <div className="flex" key={k}>
            {k}
            <span
              className={"end " + (v == null ? "muted" : v ? "green" : "red")}
            >
              {v == null ? "Unknown" : v ? "Pass" : "Failed"}
            </span>
          </div>
        ))}
      </div>
      <p>
        Checks cover only the listed evidence. Passing them cannot guarantee
        safety. Unknown critical evidence blocks entries.
      </p>
    </>
  );
}
function Watch({ p, id }: { p: Props; id: string }) {
  return (
    <button
      title="Toggle watchlist"
      onClick={() => p.cmd("watch", { symbol: id })}
    >
      <Star size={16} fill={p.s.watch.includes(id) ? "#ffbf54" : "none"} />
    </button>
  );
}
function Scanner(p: Props) {
  const { s, select, go } = p,
    [query, search] = useState(""),
    [only, filter] = useState(false),
    [global, showGlobal] = useState(false),
    [memes, showMemes] = useState(false),
    [zoom, set] = useState(1),
    [token, inspect] = useState<Token>(),
    [min, score] = useState(0);
  const matches = (x: string) => x.toLowerCase().includes(query.toLowerCase());
  const list = Object.values(s.quotes)
    .filter(
      (q) =>
        (matches(q.name) || matches(q.symbol)) &&
        (!memes || s.memeCoins.includes(q.symbol)) &&
        (!only || s.watch.includes(q.symbol)) &&
        s.signals[q.symbol].score >= min,
    )
    .sort((a, b) => s.signals[b.symbol].score - s.signals[a.symbol].score);
  const discovered = s.tokens.filter(
    (t) =>
      (matches(t.name) || matches(t.symbol) || matches(t.address)) &&
      (!only || s.watch.includes(t.address)),
  );
  const open = (sym: string) => {
    select(sym);
    go("Token explorer");
  };
  const t = s.tokens.find((x) => x.address === token?.address) ?? token;
  const tabs = s.mode === "paper" && (
    <div className="flex wrap scannerTabs">
      <button
        className="secondary"
        aria-pressed={!global}
        onClick={() => showGlobal(false)}
      >
        Kraken spot · {Object.keys(s.quotes).length}
      </button>
      <button
        className="secondary"
        aria-pressed={global}
        onClick={() => showGlobal(true)}
      >
        Global meme lab
      </button>
      <small className="end">
        Data by{" "}
        <a href="https://www.coingecko.com/" target="_blank" rel="noreferrer">
          CoinGecko
        </a>{" "}
        · Kraken
      </small>
    </div>
  );
  if (global && s.mode === "paper")
    return (
      <>
        {tabs}
        <MemeLab s={s} open={open} />
      </>
    );
  return (
    <>
      {tabs}
      <AutoPick {...p} />
      <div className="flex wrap">
        <input
          type="search"
          placeholder="Search assets or addresses"
          aria-label="Search assets"
          value={query}
          onChange={(e) => search(e.target.value)}
        />
        <label>
          <input
            type="checkbox"
            checked={only}
            onChange={() => filter(!only)}
          />
          Watchlist
        </label>
        <label>
          <input
            type="checkbox"
            checked={memes}
            onChange={() => showMemes(!memes)}
          />
          Meme coins
        </label>
        <label>
          Min spot score{" "}
          <input
            type="number"
            min={0}
            max={100}
            value={min}
            onChange={(e) => score(+e.target.value)}
          />
        </label>
        <button
          title="Zoom out"
          className="icon"
          onClick={() => set(Math.max(0.6, zoom - 0.2))}
        >
          <ZoomOut />
        </button>
        <button
          title="Zoom in"
          className="icon"
          onClick={() => set(Math.min(1.8, zoom + 0.2))}
        >
          <ZoomIn />
        </button>
      </div>
      <Basket key={s.mode} {...p} />
      <Card title="Opportunity radar">
        <div className="bubbles">
          {list.slice(0, 16).map((q, i) => {
            const v = s.signals[q.symbol].score,
              size = zoom * (58 + v * 0.9);
            return (
              <button
                key={q.symbol}
                title={q.name + " · score " + v}
                className={"bubble " + tone(q.change)}
                onClick={() => open(q.symbol)}
                style={{
                  width: size,
                  height: size,
                  fontSize: Math.min(12, (size * 1.3) / q.symbol.length),
                  animationDelay: -i * 0.86 + "s",
                }}
              >
                <Coin sym={q.symbol} size={Math.min(31, size / 2.5)} />
                {q.symbol}
              </button>
            );
          })}
        </div>
        <p>
          {list.length > 16 ? "Top 16 shown. " : ""}Bubble size represents
          opportunity score. Color tracks change since 00:00 UTC on Kraken.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Watch",
                  "Spot",
                  "Price",
                  "Today",
                  "24h volume",
                  "Top depth",
                  "10m",
                  "Volume ratio",
                  "Regime",
                  "Score",
                  "Adjusted est.",
                  "Decision",
                ].map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {list.map((q) => {
                const a = s.signals[q.symbol];
                return (
                  <tr key={q.symbol}>
                    <td>
                      <Watch p={p} id={q.symbol} />
                    </td>
                    <td>
                      <button onClick={() => open(q.symbol)}>
                        <Coin sym={q.symbol} />
                        {q.symbol}
                      </button>
                    </td>
                    <td>{money(q.price, true)}</td>
                    <td className={tone(q.change)}>{pct(q.change)}</td>
                    <td>{short(q.volume)}</td>
                    <td>{short(a.depth)}</td>
                    <td>{pct(a.features.momentum)}</td>
                    <td>
                      {a.features.volumeRatio == null
                        ? "—"
                        : (+a.features.volumeRatio).toFixed(2) + "×"}
                    </td>
                    <td>{a.features.regime}</td>
                    <td>{a.score}</td>
                    <td>{pct(a.edge?.adjusted)}</td>
                    <td className={color(a.decision)} title={a.reason}>
                      {a.decision}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      </Card>
      {s.mode === "paper" && !memes && (
        <Card title={"Solana discovery · " + s.dex}>
          <p>
            DEX Screener profiles • observation only. Pool age is distinct from
            token age. Select an address to inspect evidence.
          </p>
          {t && (
            <div className="well">
              <h2>
                {t.name} · {t.classification} risk
              </h2>
              <p>{t.address}</p>
              <Data
                data={{
                  Source: t.source,
                  "Observed UTC": stamp(t.time),
                  Price: money(t.price, true),
                  Liquidity: short(t.liquidity),
                  "Liquidity Δ": pct(t.liquidityChange),
                  "Market cap": short(t.cap),
                  FDV: short(t.fdv),
                  "24h volume": short(t.volume),
                  "24h buys": t.activity?.buys,
                  "24h sells": t.activity?.sells,
                  "Pair age": t.age == null ? "—" : t.age + " min",
                  "Largest 10 accounts": pct(t.top),
                  "Safety score": 100 - t.risk + "/100",
                  Decision: "REJECT",
                }}
              />
              <Checks checks={t.checks} />
            </div>
          )}
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Watch",
                    "Token",
                    "Address",
                    "Price",
                    "24h",
                    "Liquidity",
                    "Volume",
                    "Risk",
                    "Seen UTC",
                  ].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {discovered.map((t) => (
                  <tr key={t.address}>
                    <td>
                      <Watch p={p} id={t.address} />
                    </td>
                    <td>
                      <button onClick={() => inspect(t)}>{t.symbol}</button>
                    </td>
                    <td>
                      <button className="blue" onClick={() => inspect(t)}>
                        {t.address.slice(0, 8)}…{t.address.slice(-6)}
                      </button>
                    </td>
                    <td>{money(t.price, true)}</td>
                    <td>{pct(t.change)}</td>
                    <td>{short(t.liquidity)}</td>
                    <td>{short(t.volume)}</td>
                    <td className="red">{t.classification}</td>
                    <td>{clock(t.time)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </Card>
      )}
    </>
  );
}
function Explorer(p: Props) {
  const { s, sym, select, cmd } = p,
    a = s.signals[sym],
    q = s.quotes[sym],
    pending = Object.values(s.account.pending).find((o) => o.symbol === sym),
    held = s.account.positions[sym];
  const [limit, setLimit] = useState(""),
    [amount, setAmount] = useState("");
  if (!q || !a) return <p>Waiting for market data</p>;
  return (
    <>
      <div className="flex">
        <Watch p={p} id={sym} />
        <select
          aria-label="Market"
          value={sym}
          onChange={(e) => {
            select(e.target.value);
            setLimit("");
          }}
        >
          {Object.values(s.quotes).map((x) => (
            <option key={x.symbol} value={x.symbol}>
              {x.name} · {x.symbol}/USD
            </option>
          ))}
        </select>
        <span>
          {q.source} · {stamp(q.time)} UTC
        </span>
      </div>
      <div className="two explorer">
        <ChartPanel {...p} />
        <div>
          <Decision {...p} />
          <Card title="Decision details">
            <Data
              data={{
                Strategy: a.strategy,
                Opportunity: a.score + "/100",
                Risk: a.risk + "/100",
                "Round trip est.": pct(a.cost),
                ...(a.edge
                  ? {
                      "Similar periods": a.edge.samples,
                      "Gross estimate": pct(a.edge.gross),
                      "After costs": pct(a.edge.net),
                      "Adjusted estimate": pct(a.edge.adjusted),
                      "Time limit": a.edge.minutes + " min",
                    }
                  : {}),
                "Base slippage": "0.025% + impact",
                Order:
                  pending?.status ??
                  s.orders.find((o) => o.symbol === sym)?.status ??
                  "No order",
                "Signal UTC": clock(a.time),
                Quote: s.fresh ? "Fresh" : "Stale",
              }}
            />
          </Card>
        </div>
      </div>
      <Card title={s.mode === "paper" ? "Paper order" : "Demo order"}>
        <p>
          Manual orders use the same risk limits. Start the engine to enable
          orders. Disable strategies first for manual-only trading.
        </p>
        <form
          className="flex wrap"
          onSubmit={(e) => {
            e.preventDefault();
            cmd("order", {
              symbol: sym,
              amount: +amount,
              side: held ? "SELL" : "BUY",
              limit: limit ? +limit : null,
            });
          }}
        >
          {!held && (
            <label>
              USD
              <input
                type="number"
                step="any"
                min=".01"
                value={amount}
                placeholder="Risk sized"
                onChange={(e) => setAmount(e.target.value)}
              />
            </label>
          )}
          <label>
            Limit price
            <input
              type="number"
              step="any"
              min="0.00000001"
              value={limit}
              placeholder="Market"
              onChange={(e) => setLimit(e.target.value)}
            />
          </label>
          <button
            disabled={!s.running || !!pending || !s.fresh}
            className={held ? "danger" : "primary"}
          >
            {held ? "Sell position" : "Buy " + sym}
          </button>
          {pending && (
            <button
              type="button"
              className="secondary"
              onClick={() => cmd("cancel", { key: pending.id })}
            >
              Cancel pending
            </button>
          )}
        </form>
      </Card>
      <Card title="Market evidence">
        <Data
          data={{
            Price: money(q.price, true),
            Bid: money(q.bid, true),
            Ask: money(q.ask, true),
            Spread: pct(a.spread),
            Depth: money(a.depth),
            "Book imbalance": pct(a.imbalance * 100),
            "Volume 24h": short(q.volume),
            "Trades 24h": q.trades,
            ...Object.fromEntries(
              Object.entries(a.features).map(([k, v]) => [
                k,
                typeof v === "number"
                  ? Math.abs(v) < 0.001 && v !== 0
                    ? v.toPrecision(5)
                    : v.toFixed(5)
                  : v,
              ]),
            ),
          }}
        />
        <p>
          Spot instruments use exchange symbols. On-chain contracts and
          valuations are available separately in Solana discovery.
        </p>
      </Card>
      <Card
        title={
          a.risk === 0 && s.fresh
            ? "CLEAN · spot market checks only"
            : "Market risk checks"
        }
      >
        <Checks checks={a.checks} />
      </Card>
    </>
  );
}
function Orders(p: Props) {
  const { s, cmd } = p;
  return (
    <>
      <Positions {...p} />
      <div className="flex">
        <button
          className="danger"
          disabled={!Object.keys(s.account.positions).length}
          onClick={() =>
            confirm(
              "Pause and attempt to sell every position at the next eligible quote? Partial fills can leave positions open.",
            ) && cmd("close", { confirm: true })
          }
        >
          Close all positions
        </button>
      </div>
      <Card title="Pending orders">
        {Object.values(s.account.pending).map((o) => (
          <div className="log" key={o.id}>
            {o.side} {o.symbol} · {o.limit || "Market"}
            {o.reserved && " · " + money(o.reserved) + " reserved before fees"}
            <button
              className="secondary"
              onClick={() => cmd("cancel", { key: o.id })}
            >
              Cancel
            </button>
          </div>
        ))}
        {!Object.keys(s.account.pending).length && <p>No pending orders</p>}
      </Card>
      <Card title="Order events">
        {s.orders.map((o, i) => (
          <div className="log" key={i}>
            {stamp(o.time)} · {o.symbol} · {o.side} · {o.status} {o.error}
          </div>
        ))}
      </Card>
    </>
  );
}
function Performance({ s }: { s: State }) {
  return (
    <Card title="Strategy performance · current account">
      {s.strategies.concat("Manual").map((k) => {
        const exits = s.trades.filter(
          (o) => o.strategy === k && o.side === "SELL",
        );
        const pl = exits.reduce((t, o) => t + +o.pnl, 0);
        return (
          <div className="log" key={k}>
            {k}
            <small>{exits.length} exits</small>
            <span className={tone(pl) + " end"}>{money(pl)}</span>
            {exits.length >= 3 && pl < 0 && (
              <span className="amber">Review before resuming</span>
            )}
          </div>
        );
      })}
    </Card>
  );
}
function Configure({ p, risk }: { p: Props; risk: boolean }) {
  const { s, cmd } = p,
    [cfg, edit] = useState<Config>(structuredClone(s.config)),
    [note, set] = useState("");
  return (
    <>
      <Card
        title={
          risk
            ? "Paper and demo limits · " + s.mode
            : "Strategies and minimum entry scores"
        }
      >
        <p>
          {risk
            ? "Limits apply to this account. Stops evaluate sampled prices and cannot guarantee an exit price. Pool rules apply only to Solana discovery."
            : "Each active strategy proposes entries subject to market checks, costs and position limits. Scores measure features, not probability of profit."}
        </p>
        <form
          onSubmit={async (e) => {
            e.preventDefault();
            if (await cmd("config", { config: cfg }))
              set("Saved at " + clock(Date.now() / 1000) + " UTC");
          }}
        >
          {!risk && <Markets s={s} cfg={cfg} edit={edit} />}
          {risk ? (
            <div className="inputs">
              {Object.entries(cfg.rules).map(([k, v]) => (
                <label key={k}>
                  {ruleNames[k]}
                  <input
                    type="number"
                    step="any"
                    required
                    min={0}
                    value={v}
                    onChange={(e) =>
                      edit({
                        ...cfg,
                        rules: { ...cfg.rules, [k]: +e.target.value },
                      })
                    }
                  />
                </label>
              ))}
            </div>
          ) : (
            s.strategies.map((k) => (
              <div key={k} className="log">
                <label>
                  <input
                    type="checkbox"
                    checked={k in cfg.strategies}
                    onChange={() => {
                      const strategies = { ...cfg.strategies };
                      if (k in strategies) delete strategies[k];
                      else strategies[k] = 60;
                      edit({ ...cfg, strategies });
                    }}
                  />
                  {k}
                </label>
                {k in cfg.strategies && (
                  <input
                    className="end"
                    aria-label={"Minimum " + k}
                    type="number"
                    min="0"
                    max="100"
                    value={cfg.strategies[k]}
                    onChange={(e) =>
                      edit({
                        ...cfg,
                        strategies: { ...cfg.strategies, [k]: +e.target.value },
                      })
                    }
                  />
                )}
              </div>
            ))
          )}
          <div className="actions flex">
            <button disabled={s.running} className="primary">
              Save configuration
            </button>
            {s.running ? "Pause before editing" : note}
          </div>
        </form>
      </Card>
      <Card title="Previous configurations">
        <p>
          Load a complete version to review, then save to apply both strategies
          and limits.
        </p>
        {s.versions.map((v, i) => (
          <div className="log" key={i}>
            {stamp(v.time)} UTC · {Object.keys(v.config.strategies).length}{" "}
            strategies
            <button
              className="end secondary"
              onClick={() => {
                edit(v.config);
                set("Version loaded for review");
              }}
            >
              Load
            </button>
          </div>
        ))}
      </Card>
      {!risk && <Performance s={s} />}
    </>
  );
}
function Balance({ value, set }: { value: number; set: (v: number) => void }) {
  return (
    <div className="flex wrap">
      <label>
        Starting USD{" "}
        <input
          type="number"
          required
          min="1"
          step=".01"
          value={value}
          onChange={(e) => set(+e.target.value)}
        />
      </label>
      {[33, 100, 500, 10000].map((n) => (
        <button
          key={n}
          type="button"
          className="secondary"
          onClick={() => set(n)}
        >
          ${n}
        </button>
      ))}
    </div>
  );
}
function Export({ trades }: { trades: Order[] }) {
  return (
    <button
      className="secondary"
      disabled={!trades.length}
      onClick={() => {
        const keys = Object.keys(trades[0]) as (keyof Order)[];
        const url = URL.createObjectURL(
          new Blob(
            [
              [
                keys.join(","),
                ...trades.map((o) =>
                  keys
                    .map(
                      (k) =>
                        '"' +
                        String(o[k] ?? "")
                          .replace(/^[=+@-](?![0-9])/, "'$&")
                          .replaceAll('"', '""') +
                        '"',
                    )
                    .join(","),
                ),
              ].join("\n"),
            ],
            { type: "text/csv" },
          ),
        );
        const a = document.createElement("a");
        a.href = url;
        a.download = "executions.csv";
        a.click();
        URL.revokeObjectURL(url);
      }}
    >
      <Download />
      Export CSV
    </button>
  );
}
function Lab({ s, sym, select }: Props) {
  const [balance, set] = useState(+s.account.start),
    [spread, change] = useState(0.08),
    [result, show] = useState<Report>(),
    [message, note] = useState(""),
    [version, pick] = useState(-1);
  const fmt = (v: number | null) => (v == null ? "—" : v.toFixed(4));
  return (
    <>
      <Card
        title={
          "Historical replay · " +
          (s.mode === "demo" ? "sample series" : "Kraken 1m")
        }
      >
        <p>
          Uses up to 719 closed bars, previous volume for simulated liquidity
          and the next open for fills. No live promotion. Ratios are per minute.
          Open positions remain marked. Single-coin replays ignore the automatic
          market selection. Meme momentum needs a 24-hour trade count
          unavailable in these candles and cannot trigger in replay.
        </p>
        <Balance value={balance} set={set} />
        <div className="flex wrap actions">
          <select
            aria-label="Backtest symbol"
            value={sym}
            onChange={(e) => select(e.target.value)}
          >
            {Object.keys(s.quotes).map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
          <label>
            Spread %{" "}
            <input
              type="number"
              step=".01"
              value={spread}
              onChange={(e) => change(+e.target.value)}
            />
          </label>
          <select
            aria-label="Configuration"
            onChange={(e) => pick(+e.target.value)}
          >
            <option value={-1}>Current configuration</option>
            {s.versions.map((v, i) => (
              <option key={i} value={i}>
                {stamp(v.time)}
              </option>
            ))}
          </select>
          <button
            disabled={message === "Running…"}
            className="primary"
            onClick={async () => {
              note("Running…");
              show(undefined);
              try {
                show(
                  await api<Report>(s.mode + "/backtest", {
                    balance,
                    spread,
                    symbol: sym,
                    config: s.versions[version]?.config ?? s.config,
                  }),
                );
                note("Completed · " + sym + " · " + money(balance));
              } catch (e) {
                note((e as Error).message);
              }
            }}
          >
            Run backtest
          </button>
          {message}
        </div>
      </Card>
      {result && (
        <>
          <Card title="Replay results">
            <Data
              data={Object.fromEntries(
                Object.entries(result.stats).map(([k, v]) => [k, fmt(v)]),
              )}
            />
            <div className="two">
              {["Equity", "Drawdown %"].map((k, i) => (
                <div className="well" key={k}>
                  {k}
                  <div className="plot">
                    <Spark
                      values={result.curve.map((x) => x[i + 1])}
                      down={i === 1}
                    />
                  </div>
                </div>
              ))}
            </div>
          </Card>
          {result.modelRuns && Object.keys(result.modelRuns).length > 0 && (
            <Card title="Model comparison · matching start after warmup">
              <p>
                Isolated replays with the same starting cash and at least 120
                prior candles. These filters only skip entries. The models were
                trained with default rules. A zero return can mean no entries.
              </p>
              {Object.entries(result.modelRuns).map(([version, stats]) => (
                <div className="log wrap" key={version}>
                  <b>{version}</b>
                  <span className="end">Net {fmt(stats["Net %"])}%</span> Max DD{" "}
                  {fmt(stats["Max drawdown %"])}% · Fees {money(stats.Fees)}
                </div>
              ))}
            </Card>
          )}
          <Card title="Independent periods and strategy comparisons">
            {Object.entries({ ...result.periods, ...result.comparison }).map(
              ([name, stats]) => (
                <div className="log wrap" key={name}>
                  <b>{name}</b>
                  <span className="end">Net {fmt(stats["Net %"])}%</span> Max DD{" "}
                  {fmt(stats["Max drawdown %"])}% · Fees {money(stats.Fees)}
                </div>
              ),
            )}
          </Card>
          <Export trades={result.trades} />
          <Trades trades={result.trades} />
        </>
      )}
    </>
  );
}
function Settings({ s, cmd }: Props) {
  const [balance, set] = useState(+s.account.start);
  return (
    <>
      <Card title={"Reset " + s.mode + " account"}>
        <p>
          Pause trading first. This archives the entire virtual account,
          including any open positions, and opens a fresh ledger.
        </p>
        <Balance value={balance} set={set} />
        <button
          className="danger actions"
          disabled={s.running}
          onClick={() =>
            confirm(
              "Archive this account and start at " + money(balance) + "?",
            ) && cmd("reset", { balance, confirm: true })
          }
        >
          Reset account
        </button>
      </Card>
      <Card title="Session">
        <p>
          Times are UTC. The host must stay online for autonomous trading.
          Restarting disarms execution.
        </p>
        {s.auth ? (
          <button
            className="secondary"
            onClick={async () => {
              await api("logout", {});
              location.reload();
            }}
          >
            Sign out
          </button>
        ) : (
          <p>
            Local single-user mode. Configure NEXUS_PASSWORD before allowing
            remote access.
          </p>
        )}
      </Card>
    </>
  );
}
function Notifications({ s }: { s: State }) {
  const [types, choose] = useState<string[]>(() => {
    try {
      const saved = JSON.parse(localStorage.getItem("notify") ?? "null");
      if (Array.isArray(saved)) return saved;
    } catch {}
    return [
      "Risk",
      "Trade",
      "Emergency",
      "Paused",
      "System",
      "Live",
      "Order",
      "Discovery",
      "Summary",
    ];
  });
  const [older, setOlder] = useState<Inbox[]>([]);
  const [unread, filter] = useState(false);
  const [fault, error] = useState("");
  const [busy, wait] = useState(false);
  const [readThrough, ack] = useState(0);
  const page = older.at(-1) ?? s.inbox;
  if (!page) return <p>Waiting for the notification service…</p>;
  const entries = page.items.filter(
    (x) =>
      (x.type === "Live" || x.type === "Emergency" || types.includes(x.type)) &&
      (!unread || (!x.read && x.seq > readThrough)),
  );
  async function request(action: "older" | "read") {
    wait(true);
    error("");
    const latest = s.inbox.items[0]?.seq;
    try {
      if (action === "older") {
        const next = await api<Inbox>(
          s.mode + "/notifications?before=" + page.items.at(-1)?.seq,
        );
        setOlder([...older, next]);
      } else {
        await api<Inbox>(s.mode + "/notifications/read", { through: latest });
        ack(latest);
        setOlder([]);
      }
    } catch (e) {
      error((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <Card title={s.mode === "demo" ? "Demo inbox" : "Paper and live inbox"}>
      <div className="flex wrap">
        <button
          className={unread ? "secondary" : "primary"}
          onClick={() => filter(false)}
        >
          All alerts
        </button>
        <button
          className={unread ? "primary" : "secondary"}
          onClick={() => filter(true)}
        >
          Unread ({s.inbox.unread})
        </button>
        <button
          className="secondary end"
          disabled={busy || !s.inbox.unread}
          onClick={() => request("read")}
        >
          Mark all as read
        </button>
      </div>
      <details className="alertFilters">
        <summary>Visible categories</summary>
        <div className="flex wrap">
          {[
            "Risk",
            "Trade",
            "Paused",
            "Order",
            "Discovery",
            "Summary",
            "System",
          ].map((k) => (
            <label key={k}>
              <input
                type="checkbox"
                checked={types.includes(k)}
                onChange={() => {
                  const next = types.includes(k)
                    ? types.filter((x) => x !== k)
                    : [...types, k];
                  localStorage.setItem("notify", JSON.stringify(next));
                  choose(next);
                }}
              />
              {k}
            </label>
          ))}
        </div>
        <p>
          Live and emergency alerts always appear. The unread count includes
          hidden categories.
        </p>
      </details>
      {fault && (
        <p role="alert" className="red">
          {fault}
        </p>
      )}
      <div className="alertList">
        {entries.map((a) => (
          <div className="alertRow" key={a.seq}>
            <span
              className={!a.read && a.seq > readThrough ? "newDot" : ""}
              aria-label={!a.read && a.seq > readThrough ? "Unread" : "Read"}
            />
            <time>{stamp(a.time)} UTC</time>
            <b
              className={
                "badge " +
                (["Emergency", "Risk", "Paused"].includes(a.type)
                  ? "red"
                  : a.type === "Trade"
                    ? "green"
                    : a.type === "Live"
                      ? "amber"
                      : "blue")
              }
            >
              {a.type}
            </b>
            <div>
              {a.symbol && <strong>{a.symbol} </strong>}
              {a.message}
            </div>
          </div>
        ))}
      </div>
      {!entries.length && (
        <div className="empty">No matching alerts on this page</div>
      )}
      {(page.more || !!older.length) && (
        <div className="flex actions">
          <button
            className="secondary"
            disabled={!older.length || busy}
            onClick={() => setOlder(older.slice(0, -1))}
          >
            Newer
          </button>
          <small>Page {older.length + 1}</small>
          <button
            className="secondary"
            disabled={!page.more || busy}
            onClick={() => request("older")}
          >
            Older
          </button>
        </div>
      )}
    </Card>
  );
}
export function Pages(p: Props & { page: string }) {
  const { s, page, go } = p,
    a = s.account,
    m = s.metrics;
  return (
    <>
      <div className="flex">
        <h1>{page}</h1>
        <button className="secondary end" onClick={() => go("Dashboard")}>
          Dashboard <ArrowRight />
        </button>
      </div>
      {page === "Market scanner" && <Scanner key={s.mode} {...p} />}
      {page === "Token explorer" && <Explorer {...p} />}
      {page === "Positions" && <Orders {...p} />}
      {page === "Trade history" && (
        <>
          <Export trades={s.trades} />
          <Trades trades={s.trades} />
        </>
      )}
      {page === "Portfolio" && (
        <>
          <Overview {...p} />
          <Card title="Ledger summary">
            <Data
              data={{
                Deposit: money(a.start),
                Realized: money(a.realized),
                Unrealized: money(m.unrealized),
                Fees: money(a.fees),
                "Meme holdings": money(m.memeDeployed),
                "Total return": pct(m.total),
                "Daily return": pct(m.daily),
                "Max drawdown": pct(a.maxDD),
                "Consecutive losses": a.losses,
              }}
            />
          </Card>
          <Performance s={s} />
        </>
      )}
      {["Strategies", "Risk management"].includes(page) && (
        <Configure
          key={page + s.mode}
          p={p}
          risk={page === "Risk management"}
        />
      )}
      {page === "Backtesting" && <Lab {...p} />}
      {page === "Model lab" && <ModelLab {...p} />}
      {page === "Activity log" && (
        <Card title="Recent activity · UTC">
          <ActivityFeed events={s.events} />
        </Card>
      )}
      {page === "Settings" && <Settings {...p} />}
      {page === "Notifications" && <Notifications s={s} />}
      {page === "System health" && (
        <Card title="Service health">
          <Data
            data={{
              Worker: s.healthy ? "Healthy" : "Fault",
              Execution: s.running ? "Running" : "Paused",
              "Market data": s.fresh ? "Fresh" : "Unavailable",
              Source: s.mode === "demo" ? "Sample data" : "Kraken " + s.stream,
              "Last request": s.latency == null ? "—" : s.latency + " ms",
              "Solana discovery": s.dex,
              Markets: Object.keys(s.quotes).length,
              "Recent error": s.error ?? "None",
              "Server UTC": stamp(s.time),
            }}
          />
        </Card>
      )}
    </>
  );
}
