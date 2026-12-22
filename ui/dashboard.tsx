import { useState } from "react";
import {
  Activity,
  ArrowUpRight,
  ArrowDownRight,
  ArrowRight,
  ChevronDown,
  Radar,
  Wallet,
  Layers3,
  ChartNoAxesCombined,
  Crosshair,
  ShieldCheck,
  Cpu,
  ScanLine,
  Clock3,
  Radio,
  TriangleAlert,
  ScanSearch,
  History,
  ChartCandlestick,
  RadioTower,
} from "lucide-react";
import {
  money,
  pct,
  color,
  tone,
  clock,
  stamp,
  type Props,
  type Order,
  type Event,
} from "./api";
import { Core, Coin, Chart, Gauge, Spark } from "./visual";
export function Overview({ s, go }: Props) {
  const a = s.account,
    m = s.metrics;
  return (
    <section className="balance panel">
      <button className="total" onClick={() => go("Portfolio")}>
        <span>
          Portfolio balance <ArrowUpRight size={15} />
        </span>
        <strong>{money(m.equity)}</strong>
        <span>
          <b className={+m.daily < 0 ? "red" : "green"}>
            {+m.daily >= 0 ? <ArrowUpRight /> : <ArrowDownRight />}
            {pct(m.daily)}
          </b>
          Today
        </span>
      </button>
      <div className="equity" title="Marked account equity · last 24 hours">
        <Spark
          values={s.curve.length ? s.curve.map((x) => +x[1]) : [+m.equity]}
          down={+m.total < 0}
          area
        />
      </div>
      {(
        [
          ["Available cash", money(a.cash), Wallet, "blue"],
          ["Capital deployed", money(m.deployed), Layers3, "purple"],
          [
            "Total P&L",
            money(+m.equity - +a.start),
            ChartNoAxesCombined,
            +m.total < 0 ? "red" : "green",
          ],
          [
            "Open positions",
            Object.keys(a.positions).length,
            Crosshair,
            "amber",
          ],
        ] as const
      ).map(([name, value, Icon, c], i) => (
        <button
          key={name}
          className="stat"
          onClick={() => go(i === 3 ? "Positions" : "Portfolio")}
        >
          <span>
            <Icon className={c} />
            {name}
          </span>
          <strong className={i === 2 ? c : ""}>
            {value}
            {i === 3 ? <small> / {s.config.rules.slots}</small> : null}
          </strong>
        </button>
      ))}
    </section>
  );
}
export function RadarPanel({ s, sym, select, go }: Props) {
  const [sort, set] = useState(false),
    [memes, showMemes] = useState(false);
  const rank = (sym: string) =>
    [
      "BTC",
      "ETH",
      "SOL",
      "XRP",
      "DOGE",
      "ADA",
      "AVAX",
      "LINK",
      "SUI",
      "DOT",
      "LTC",
      "UNI",
      ...s.memeCoins,
    ].indexOf(sym);
  let coins = Object.values(s.quotes)
    .filter((q) => !memes || s.memeCoins.includes(q.symbol))
    .sort((a, b) =>
      sort ? b.change - a.change : rank(a.symbol) - rank(b.symbol),
    );
  return (
    <section className="panel radar">
      <div className="heading">
        <Radar className="green" />
        Market radar
        <button
          className="memeTab"
          aria-label="Show meme coins only"
          aria-pressed={memes}
          onClick={() => showMemes(!memes)}
        >
          Memes
        </button>
        <button
          className="end icon"
          title="Market scanner"
          onClick={() => go("Market scanner")}
        >
          <ArrowUpRight />
        </button>
      </div>
      <div className="cols radarRow">
        <span>Asset</span>
        <span>Price</span>
        <button onClick={() => set(!sort)}>
          Today <ChevronDown size={12} />
        </button>
        <span>90m</span>
      </div>
      <div className="scroll">
        {coins.map((q) => (
          <button
            onClick={() => select(q.symbol)}
            key={q.symbol}
            className={"radarRow " + (sym === q.symbol ? "selected" : "")}
          >
            <b className={q.symbol.length > 5 ? "longSymbol" : ""}>
              <Coin sym={q.symbol} />
              {q.symbol}
            </b>
            <span
              className={q.price < 0.001 ? "tinyPrice" : ""}
              title={money(q.price, true)}
            >
              {q.price < 0.00000001
                ? "$" + q.price.toExponential(3)
                : money(q.price, true)}
            </span>
            <span className={tone(q.change)}>{pct(q.change)}</span>
            <Spark down={q.change < 0} values={s.spark[q.symbol] || []} />
          </button>
        ))}
        {!coins.length && (
          <div className="empty">Waiting for market quotes</div>
        )}
      </div>
    </section>
  );
}
export function ChartPanel(p: Props) {
  const { s, sym, select, go } = p,
    q = s.quotes[sym];
  return (
    <section className="panel graph">
      <div className="heading">
        <Coin sym={sym} />
        <label className="pair">
          {sym}
          <span> / USD</span>
          <ChevronDown size={14} />
          <select
            aria-label="Chart market"
            value={sym}
            onChange={(e) => select(e.target.value)}
          >
            {Object.keys(s.quotes).map((k) => (
              <option key={k}>{k}</option>
            ))}
          </select>
        </label>
        <button
          title="Explore market"
          className="icon end"
          onClick={() => go("Token explorer")}
        >
          <ArrowUpRight />
        </button>
      </div>
      <div className="price">
        {money(q?.price, true)}{" "}
        <span className={tone(q?.change)}>{pct(q?.change)}</span>
      </div>
      <Chart {...p} />
    </section>
  );
}
export function Decision({ s, sym, go }: Props) {
  const a = s.signals[sym];
  return (
    <section className="panel decision">
      <div className="heading">
        <Cpu className="purple" />
        AI decision
        {s.config.autoPick && (
          <button
            className="memeTab"
            title="See Auto-pick ranking"
            onClick={() => go("Market scanner")}
          >
            Auto-pick
          </button>
        )}
        <button
          className="icon end"
          title="Inspect decision"
          onClick={() => go("Token explorer")}
        >
          <ArrowUpRight />
        </button>
      </div>
      {a ? (
        <div className="flex">
          <div>
            <div className="flex">
              <b className={"badge " + color(a.decision)}>{a.decision}</b>
              <small>{sym}/USD</small>
            </div>
            <p>{a.reason}</p>
          </div>
          <div className="score" title="Opportunity score">
            <Gauge value={a.score} />
          </div>
        </div>
      ) : (
        <p>Awaiting analysis</p>
      )}
    </section>
  );
}
export function ActivityFeed({ events }: { events: Event[] }) {
  return (
    <div className="scroll logs">
      {events.map((e, i) => {
        const Icon =
          (
            {
              Scan: ScanLine,
              Risk: TriangleAlert,
              Discovery: RadioTower,
              System: ShieldCheck,
              Trade: ChartCandlestick,
              Paused: Clock3,
              Emergency: TriangleAlert,
            } as Record<string, typeof Activity>
          )[e.type] || Activity;
        const c = e.type === "Scan" ? "blue" : color(e.type);
        return (
          <div className="log" key={e.time + "-" + e.symbol + "-" + e.type + i}>
            <time title={stamp(e.time) + " UTC"}>{clock(e.time)}</time>
            <Icon className={c} />
            <span>
              {e.symbol && <strong>{e.symbol} </strong>}
              {e.message}
            </span>
          </div>
        );
      })}
      {!events.length && <p>No matching events</p>}
    </div>
  );
}
export function Trades({ trades }: { trades: Order[] }) {
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {"Time,Asset,Side,Quantity,Price,Value,P&L,Fee,Slip,Strategy,Status,Order ID"
              .split(",")
              .map((k) => (
                <th key={k}>{k}</th>
              ))}
          </tr>
        </thead>
        <tbody>
          {trades.map((o) => (
            <tr key={o.id}>
              <td title={stamp(o.filled)}>{clock(o.filled)}</td>
              <td>{o.symbol}</td>
              <td className={color(o.side)}>{o.side}</td>
              <td>{+o.qty}</td>
              <td>{money(o.price, true)}</td>
              <td>{money(o.value)}</td>
              <td className={tone(o.pnl)}>
                {o.side === "BUY" ? "—" : money(o.pnl)}
              </td>
              <td>{(+o.fee).toFixed(5)}</td>
              <td>{pct(o.slip)}</td>
              <td>
                {o.trial && <span className="amber">Trial · </span>}
                {o.strategy}
              </td>
              <td>{o.status}</td>
              <td>{o.id}</td>
            </tr>
          ))}
        </tbody>
      </table>
      {!trades.length && <div className="empty">No executions recorded</div>}
    </div>
  );
}
export function Positions({ s, cmd }: Props) {
  const positions = Object.values(s.account.positions);
  return (
    <div className="scroll">
      <table>
        <thead>
          <tr>
            {[
              "Asset",
              "Quantity",
              "Entry",
              "Mark",
              "Value",
              "P&L",
              "Strategy",
              "Opened UTC",
            ].map((k) => (
              <th key={k}>{k}</th>
            ))}
          </tr>
        </thead>
        <tbody>
          {positions.map((p) => (
            <tr key={p.symbol}>
              <td>
                <b>
                  <Coin sym={p.symbol} />
                  {p.symbol}
                </b>
              </td>
              <td>{+p.qty}</td>
              <td>{money(p.price, true)}</td>
              <td>{money(p.mark, true)}</td>
              <td>{money(+p.qty * +p.mark)}</td>
              <td className={tone(+p.qty * +p.mark - +p.basis)}>
                {money(+p.qty * +p.mark - +p.basis)}
              </td>
              <td>
                {p.trial && <span className="amber">Trial · </span>}
                {p.strategy}
              </td>
              <td>{stamp(p.time)}</td>
              <td>
                <button
                  className="red"
                  disabled={!s.running}
                  onClick={() =>
                    confirm("Sell " + p.symbol + " at next eligible quote?") &&
                    cmd("order", { symbol: p.symbol, side: "SELL" })
                  }
                >
                  Sell
                </button>
              </td>
            </tr>
          ))}
        </tbody>
      </table>
      {!positions.length && <div className="empty">No open positions</div>}
    </div>
  );
}
function CoinSelection({ s, cmd, go, select }: Props) {
  const [busy, setBusy] = useState(false);
  const auto = s.config.botChooses;
  const trials = auto && s.mode === "paper" && s.config.paperTrials;
  async function changeScope(action: string) {
    setBusy(true);
    try {
      await cmd(action);
    } finally {
      setBusy(false);
    }
  }
  const { total, ready, passed, candidates, limit, watching } = s.selection;
  const pending = Object.values(s.account.pending);
  const buys = pending.filter((o) => o.side === "BUY").map((o) => o.symbol);
  const positions = Object.keys(s.account.positions);
  const slots = [
    ...positions.map((sym) => ({
      sym,
      label: s.account.positions[sym].trial ? "Trial held" : "Held",
      color: "green",
    })),
    ...buys.map((sym) => ({
      sym,
      label: pending.find((o) => o.symbol === sym)?.trial
        ? "Trial queued"
        : "Queued",
      color: "amber",
    })),
    ...candidates.map((sym) => ({
      sym,
      label: s.signals[sym]?.trial ? "Trial preview" : "Preview",
      color: "blue",
    })),
    ...watching.map((sym) => ({ sym, label: "Watching", color: "" })),
  ];
  const hasStrategies = Object.keys(s.config.strategies).length > 0;
  function summary() {
    if (s.emergency) return "Emergency lock";
    if (!s.running && !buys.length) return "Paused · no automatic entries";
    if (!hasStrategies) return "No strategies enabled";
    if (!total) return "Automatic entries off";
    if (!s.fresh) return "Waiting for fresh quotes";
    if (buys.length) return buys.length + " queued · awaiting fills";
    if (!ready) return "Gathering price history";
    if (candidates.length) return "Buy setup · waiting for order confirmation";
    if (positions.length >= limit) return "At capacity · monitoring exits";
    if (positions.length)
      return "Monitoring positions and scanning for entries";
    if (!passed) return "Waiting for market checks to pass";
    const reasons = Object.entries(s.selection.groups)
      .filter(
        ([label]) =>
          !["Waiting for data", "Market checks failed"].includes(label),
      )
      .sort((a, b) => b[1].length - a[1].length);
    return (
      passed + " passed checks · " + (reasons[0]?.[0] ?? "Waiting for a buy")
    );
  }
  return (
    <section className="panel coinSelection" aria-label="Coin selection">
      <div className="flex">
        <Crosshair className={auto ? "green" : "blue"} size={17} />
        <strong>{auto ? "Bot chooses" : "Custom list"}</strong>
        <span className="scopeCount">
          {auto ? "All " : ""}
          {total} markets
        </span>
      </div>
      {auto && (
        <strong className="green">
          {positions.length + buys.length} / {limit} slots used
        </strong>
      )}
      <span className="scopeStatus">{summary()}</span>
      <div className="flex scopeActions">
        {auto &&
          s.mode === "paper" &&
          (!s.running ? (
            <button
              className="memeTab"
              title={
                trials
                  ? "Require the full historical estimate"
                  : "Allow quarter-size paper entries for strong momentum with too few historical matches"
              }
              disabled={
                busy || !!pending.length || s.live.running || s.emergency
              }
              onClick={() =>
                changeScope(trials ? "disableTrials" : "enableTrials")
              }
            >
              {trials ? "Use strict mode" : "Enable paper trials"}
            </button>
          ) : (
            <small className={trials ? "amber" : "muted"}>
              {trials ? "Paper trials on" : "Strict mode"}
            </small>
          ))}
        {auto && !s.running && limit < 8 && (
          <button
            className="memeTab"
            disabled={busy || !!pending.length || s.live.running}
            onClick={() => changeScope("chooseEight")}
          >
            Use 8 slots
          </button>
        )}
        {!auto && !s.running && (
          <button
            className="memeTab"
            disabled={busy || !!pending.length || s.live.running}
            onClick={() => changeScope("choose")}
          >
            Let bot choose
          </button>
        )}
        <button
          className="blue"
          onClick={() =>
            go(hasStrategies && total ? "Market scanner" : "Strategies")
          }
        >
          {hasStrategies && total ? "View scan" : "Strategies"}{" "}
          <ArrowUpRight size={14} />
        </button>
      </div>
      {trials && !s.running && (
        <small className="trialNote">
          Paper trials on · Start bot to allow quarter-size simulations for
          strong momentum with too few matches. These trades have no return
          estimate and can lose money.
        </small>
      )}
      {auto && (
        <div className="coinSlots" aria-label="Bot slots" role="list">
          {Array.from({ length: limit }, (_, i) => {
            const slot = slots[i];
            return (
              <div role="listitem" key={i}>
                {slot ? (
                  <button
                    type="button"
                    onClick={() => select(slot.sym)}
                    title={s.signals[slot.sym]?.reason ?? slot.label}
                  >
                    <Coin sym={slot.sym} size={23} />
                    <span>
                      <b>{slot.sym}</b>
                      <small className={slot.color}>{slot.label}</small>
                    </span>
                  </button>
                ) : (
                  <span className="emptySlot">
                    {String(i + 1).padStart(2, "0")} · Open
                  </span>
                )}
              </div>
            );
          })}
        </div>
      )}
    </section>
  );
}
export function Board(p: Props) {
  const { s, go, select } = p,
    [tab, set] = useState("Signals");
  return (
    <>
      <Overview {...p} />
      <CoinSelection {...p} />
      <div className="mainGrid">
        <RadarPanel {...p} />
        <Core {...p} />
        <div className="right">
          <ChartPanel {...p} />
          <Decision {...p} />
        </div>
      </div>
      <div className="lower">
        <section className="panel signals">
          <div className="heading">
            <Activity className="green" />
            {["Signals", "Positions", "Trade history"].map((v) => (
              <button
                key={v}
                className={tab === v ? "active" : ""}
                onClick={() => set(v)}
              >
                {v}
                {v === "Positions"
                  ? " (" + Object.keys(s.account.positions).length + ")"
                  : ""}
              </button>
            ))}
            <button
              className="end icon"
              title="View all"
              onClick={() => go(tab === "Signals" ? "Market scanner" : tab)}
            >
              <ArrowUpRight />
            </button>
          </div>
          {tab === "Positions" ? (
            <Positions {...p} />
          ) : tab === "Trade history" ? (
            <Trades trades={s.trades} />
          ) : (
            <div className="scroll">
              <table>
                <thead>
                  <tr>
                    {[
                      "Asset",
                      "Price",
                      "Regime",
                      "Score",
                      "Decision",
                      "Time (UTC)",
                    ].map((k) => (
                      <th key={k}>{k}</th>
                    ))}
                  </tr>
                </thead>
                <tbody>
                  {Object.entries(s.signals)
                    .sort(([, a], [, b]) => b.score - a.score)
                    .map(([k, a]) => (
                      <tr key={k}>
                        <td>
                          <button
                            onClick={() => {
                              select(k);
                              go("Token explorer");
                            }}
                          >
                            <Coin sym={k} size={21} />
                            {k}
                          </button>
                        </td>
                        <td>{money(s.quotes[k].price, true)}</td>
                        <td>{a.features.regime ?? "Waiting"}</td>
                        <td>
                          <span className="bar">
                            <i style={{ width: a.score + "%" }} />
                          </span>
                          {a.score}
                        </td>
                        <td>
                          <b className={"badge " + color(a.decision)}>
                            {a.decision}
                          </b>
                        </td>
                        <td>{clock(a.time)}</td>
                      </tr>
                    ))}
                </tbody>
              </table>
            </div>
          )}
        </section>
        <section className="panel feed">
          <div className="heading">
            <AudioIcon />
            AI activity
            <span className="pill green">
              <i />
              Live
            </span>
            <button
              className="icon end"
              title="Activity log"
              onClick={() => go("Activity log")}
            >
              <ArrowUpRight />
            </button>
          </div>
          <ActivityFeed events={s.events} />
        </section>
      </div>
    </>
  );
}
function AudioIcon() {
  return <Radio className="blue" />;
}
