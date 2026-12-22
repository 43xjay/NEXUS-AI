import { useState, useEffect } from "react";
import { ArrowUpRight, Crosshair, Globe2 } from "lucide-react";
import {
  api,
  clock,
  money,
  pct,
  short,
  stamp,
  tone,
  type State,
  type Props,
} from "./api";
import { Coin } from "./visual";

function ScanReasons({ s, select, go }: Pick<Props, "s" | "select" | "go">) {
  const [filter, choose] = useState("");
  const groups = s.selection.groups;
  const current = groups[filter] ?? [];
  if (!s.fresh || !s.selection.total) return null;
  return (
    <div className="scanReasons">
      <div className="flex wrap">
        <strong>Latest scan</strong>
        <small>Each market appears once. Select a group for details.</small>
      </div>
      <div className="flex wrap" role="group" aria-label="Scan results">
        {Object.entries(groups)
          .sort(([a], [b]) => a.localeCompare(b))
          .map(([name, syms]) => (
            <button
              key={name}
              className="reasonFilter"
              aria-pressed={filter === name}
              onClick={() => choose(filter === name ? "" : name)}
            >
              {name}
              <b>{syms.length}</b>
            </button>
          ))}
      </div>
      {!!current.length && (
        <div className="scanList" aria-label={filter}>
          {current.map((sym) => {
            const signal = s.signals[sym];
            const reason =
              filter === "Risk or capacity limit" && signal?.decision === "BUY"
                ? "No reservation available at this rank"
                : signal?.reason;
            return (
              <button
                key={sym}
                onClick={() => {
                  select(sym);
                  go("Token explorer");
                }}
              >
                <Coin sym={sym} size={18} />
                <strong>{sym}</strong>
                <span>{reason || "Waiting for a quote"}</span>
                <ArrowUpRight size={14} />
              </button>
            );
          })}
        </div>
      )}
    </div>
  );
}

export function AutoPick({ s, select, go }: Props) {
  const { total, ready, candidates: picks, ranked: cases } = s.selection;
  const queued = Object.values(s.account.pending)
    .filter((x) => x.side === "BUY" && x.strategy !== "Manual")
    .map((x) => x.symbol);
  const setups = Array.from(new Set([...queued, ...picks, ...cases]));
  const enabled = s.config.autoPick;
  const memes = s.memeCoins.filter((k) => s.quotes[k]);
  return (
    <section className="panel card picks">
      <div className="flex wrap">
        <Crosshair className={enabled ? "green" : "blue"} size={18} />
        <strong>
          {s.config.botChooses
            ? "Bot chooses · Auto-pick"
            : enabled
              ? "Auto-pick"
              : "Strategy score"}
        </strong>
        <span className={"badge " + (s.running ? "green" : "blue")}>
          {s.running ? "Running" : "Paused"}
        </span>
        <button className="blue end" onClick={() => go("Strategies")}>
          Configure <ArrowUpRight size={15} />
        </button>
      </div>
      <div className="pickStats">
        <div>
          <small>
            {s.config.botChooses ? "Supported markets" : "Selected markets"}
          </small>
          <b>{total}</b>
        </div>
        <div>
          <small>Meme quotes</small>
          <b>
            {memes.length} / {s.memeCoins.length}
          </b>
        </div>
        <div>
          <small>History ready</small>
          <b>
            {ready} / {total}
          </b>
        </div>
        <div>
          <small>Buy signals</small>
          <b className="green">
            {s.fresh ? picks.length + queued.length : "—"}
          </b>
        </div>
      </div>
      <p>
        {!s.fresh
          ? "Waiting for fresh market data."
          : !Object.keys(s.config.strategies).length
            ? "No strategies enabled. Automatic entries are off."
            : queued.length
              ? "Waiting for the next eligible quote for " +
                queued.join(", ") +
                "."
              : !enabled
                ? "Auto-pick is off. Entries rank by strategy score."
                : !picks.length
                  ? "No qualifying buy. Watching reserves no funds."
                  : s.running
                    ? "Highest adjusted return first. Each order still needs risk approval."
                    : "Preview only. Start the bot to trade with virtual funds."}
        {enabled
          ? " Standard entries need eight comparable periods in up to 719 closed minutes and over 0.10% after costs and uncertainty."
          : ""}
      </p>
      {s.config.paperTrials && (
        <p className="amber">
          Paper trials on · New momentum setups with too few matches can enter
          at quarter size. No forecast is available for trials.
        </p>
      )}
      <ScanReasons s={s} select={select} go={go} />
      {enabled && setups.length > 0 && (
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Setup",
                  "Strategy",
                  "Periods",
                  "Gross est.",
                  "Cost",
                  "Net est.",
                  "Adjusted",
                  "Decision",
                ].map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {setups.slice(0, 8).map((k) => {
                const a = s.signals[k],
                  edge = a?.edge;
                if (!edge) return null;
                return (
                  <tr key={k}>
                    <td>
                      <button
                        onClick={() => {
                          select(k);
                          go("Token explorer");
                        }}
                      >
                        <Coin sym={k} size={19} />
                        {k}
                      </button>
                    </td>
                    <td>{a.strategy}</td>
                    <td>
                      {edge.samples < 8 ? edge.samples + " / 8" : edge.samples}{" "}
                      <small>· {edge.bars}m</small>
                    </td>
                    <td>{pct(edge.gross)}</td>
                    <td>{edge.cost.toFixed(2)}%</td>
                    <td>{pct(edge.net)}</td>
                    <td className={tone(edge.adjusted ?? 0)}>
                      {pct(edge.adjusted)}
                    </td>
                    <td title={a.reason}>
                      {queued.includes(k) ? "Queued" : a.decision}{" "}
                      {a.trial
                        ? "· paper trial"
                        : edge.samples < 8
                          ? "· too few periods"
                          : ""}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

type Market = {
  id: string;
  symbol: string;
  name: string;
  price: number;
  time: number;
  volume: number | null;
  change: number | null;
  kraken: string | null;
};
type Page = { items: Market[]; more: boolean; time: number };
export function MemeLab({
  s,
  open,
}: {
  s: State;
  open: (sym: string) => void;
}) {
  const [page, setPage] = useState(1),
    [data, update] = useState<Page>(),
    [err, fail] = useState(""),
    [version, refresh] = useState(0),
    [status, note] = useState(""),
    [busy, lock] = useState(false),
    [amount, stake] = useState("33"),
    [query, search] = useState("");
  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const res = await api<Page>("memes?page=" + page);
        if (active) {
          update(res);
          fail("");
        }
      } catch (e) {
        if (active) fail((e as Error).message);
      }
    }
    update(undefined);
    fail("");
    load();
    const timer = setInterval(load, 125000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, [page, version]);
  const submit = async (id: string, action: string) => {
    lock(true);
    try {
      await api("memes/test", {
        id,
        action,
        ...(action === "simulate" ? { amount: Number(amount) } : {}),
      });
      note(
        action === "simulate"
          ? "Waiting for the next fresh price for " + id + "."
          : action === "exit"
            ? "Exit scheduled on the next price."
            : "Experiment canceled.",
      );
    } catch (e) {
      note((e as Error).message);
    } finally {
      lock(false);
    }
  };
  const active = Object.values(s.studies ?? {});
  const list = data?.items.filter((row) =>
    (row.name + " " + row.symbol + " " + row.id)
      .toLowerCase()
      .includes(query.toLowerCase()),
  );
  return (
    <>
      <section className="panel card lab">
        <div className="flex wrap">
          <Globe2 size={18} className="purple" />
          <strong>Forward simulations</strong>
          <span className="badge blue">Research only</span>
          <small className="end">{active.length} / 10 active</small>
        </div>
        <p>
          Test any listed coin with a fresh price and volume. Each simulation
          enters on the next CoinGecko update and ends at a stop, target, manual
          exit or time limit. These estimates use aggregate prices. They exclude
          exchange fills and leave your paper balance unchanged.
        </p>
        <div className="flex wrap">
          <label>
            Virtual USD{" "}
            <input
              type="number"
              min={1}
              max={10000}
              step={0.01}
              value={amount}
              onChange={(e) => stake(e.target.value)}
            />
          </label>
          <small>
            {s.config.rules.stop}% stop · {s.config.rules.target}% target ·{" "}
            {Math.min(15, s.config.rules.expiry)} min ·{" "}
            {Math.max(
              2,
              2 * (s.config.rules.fee + s.config.rules.slippage) +
                s.config.rules.spread,
            ).toFixed(2)}
            % assumed total costs
          </small>
        </div>
        <p className={s.running ? "" : "amber"}>
          {s.running
            ? "Updates about once a minute. Pausing cancels active simulations."
            : "Start the paper bot to run simulations. This also enables your selected spot strategies."}
        </p>
        {status && <p role="status">{status}</p>}
        {s.studyError && active.length > 0 && (
          <p className="amber">{s.studyError}</p>
        )}
        {(active.length > 0 || s.studyResults.length > 0) && (
          <div className="scroll">
            <table>
              <thead>
                <tr>
                  {[
                    "Coin ID",
                    "Status",
                    "USD",
                    "Entry",
                    "Last price",
                    "Net",
                    "Est. P&L",
                    "Observed UTC",
                    "Action",
                  ].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {[...active, ...s.studyResults].map((x) => (
                  <tr key={x.id + x.requested}>
                    <td>{x.id}</td>
                    <td>{x.status}</td>
                    <td>{money(x.amount)}</td>
                    <td>{money(x.entry, true)}</td>
                    <td>{money(x.price, true)}</td>
                    <td>{pct(x.net)}</td>
                    <td className={tone(x.pnl ?? 0)}>{money(x.pnl)}</td>
                    <td>
                      {stamp(x.time)}
                      {s.studies?.[x.id] === x && s.time - x.time > 300
                        ? " · stale"
                        : ""}
                    </td>
                    <td>
                      {s.studies?.[x.id] === x && (
                        <div className="flex">
                          {x.status === "Tracking" && (
                            <button
                              className="green"
                              disabled={busy}
                              onClick={() => submit(x.id, "exit")}
                            >
                              Exit
                            </button>
                          )}
                          <button
                            className="red"
                            disabled={busy}
                            onClick={() => submit(x.id, "cancel")}
                          >
                            Cancel
                          </button>
                        </div>
                      )}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </section>
      <section className="panel card lab">
        <div className="flex wrap">
          <strong>Global meme markets</strong>
          <input
            type="search"
            value={query}
            onChange={(e) => search(e.target.value)}
            placeholder="Filter this page"
            aria-label="Filter global markets"
          />
          <div className="flex end">
            <button
              className="secondary"
              disabled={page <= 1}
              onClick={() => {
                search("");
                setPage(page - 1);
              }}
            >
              Previous
            </button>
            <span>Page {page}</span>
            <button
              className="secondary"
              disabled={!data?.more}
              onClick={() => {
                search("");
                setPage(page + 1);
              }}
            >
              Next
            </button>
          </div>
        </div>
        <p>
          CoinGecko meme category by 24h volume · updated every two minutes.
          Only matched Kraken markets support paper orders.
        </p>
        {err && (
          <div role="alert" className="flex wrap amber">
            {err}
            <button className="secondary" onClick={() => refresh((v) => v + 1)}>
              Retry
            </button>
          </div>
        )}
        {!err && !data && <p role="status">Loading market prices…</p>}
        {list?.length === 0 && <p>No priced coins match this page.</p>}
        {!!list?.length && (
          <div className="scroll marketTable" key={page}>
            <table>
              <thead>
                <tr>
                  {[
                    "Token",
                    "CoinGecko ID",
                    "USD price",
                    "24h",
                    "24h volume",
                    "Price UTC",
                    "Paper market",
                    "Research",
                  ].map((k) => (
                    <th key={k}>{k}</th>
                  ))}
                </tr>
              </thead>
              <tbody>
                {list.map((x) => {
                  const stale = s.time - x.time > 300,
                    market = x.kraken;
                  const reason = s.studies?.[x.id]
                    ? "Active"
                    : stale
                      ? "Stale"
                      : !x.volume
                        ? "No volume"
                        : active.length >= 10
                          ? "At limit"
                          : "";
                  return (
                    <tr key={x.id}>
                      <td>
                        <b title={x.name}>
                          {market && <Coin sym={market} size={20} />}
                          {x.symbol}
                        </b>
                      </td>
                      <td>{x.id}</td>
                      <td>{money(x.price, true)}</td>
                      <td className={tone(x.change ?? 0)}>{pct(x.change)}</td>
                      <td>{short(x.volume)}</td>
                      <td className={stale ? "amber" : ""}>{clock(x.time)}</td>
                      <td>
                        {market && s.quotes[market] ? (
                          <button className="blue" onClick={() => open(market)}>
                            {market}/USD <ArrowUpRight size={14} />
                          </button>
                        ) : (
                          "—"
                        )}
                      </td>
                      <td>
                        <button
                          className="memeTab"
                          disabled={
                            !!reason ||
                            busy ||
                            !s.running ||
                            !s.fresh ||
                            +amount < 1 ||
                            +amount > 10000
                          }
                          onClick={() => submit(x.id, "simulate")}
                        >
                          {reason || "Simulate"}
                        </button>
                      </td>
                    </tr>
                  );
                })}
              </tbody>
            </table>
          </div>
        )}
      </section>
    </>
  );
}
