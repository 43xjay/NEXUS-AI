import { useEffect, useState } from "react";
import { BrainCircuit, ArrowRight } from "lucide-react";
import { api, stamp, money, tone, type Props } from "./api";
import { Coin } from "./visual";
type Row = {
  symbol: string;
  period: string;
  variant: string;
  entries: number;
  net: number;
  drawdown: number;
  fees: number;
  open: boolean;
};
type Results = {
  version: string;
  rows: number;
  examples: number;
  initial: number;
  features: string[];
  importance: number[];
  dates: string[];
  results: Row[];
};
type Research = {
  reports: Results[];
  observations: {
    symbol: string;
    model: string;
    net: number;
    strategy: string;
    time: number;
    verdict: string;
  }[];
};
export function ModelLab({ s, go, select }: Props) {
  const [data, show] = useState<Research>(),
    [version, pick] = useState("K2"),
    [period, set] = useState("Test");
  const [fault, fail] = useState("");
  useEffect(() => {
    let active = true;
    async function load() {
      try {
        const r = await api<Research>("research");
        if (active) {
          show(r);
          fail("");
        }
      } catch {
        if (active) {
          fail("Model history is unavailable. Retrying…");
          show(undefined);
        }
      }
    }
    load();
    const timer = setInterval(load, 10000);
    return () => {
      active = false;
      clearInterval(timer);
    };
  }, []);
  const m = data?.reports.find((r) => r.version === version);
  if (!m || !data) return <p>{fault || "Loading research…"}</p>;
  const original = m.results.filter(
    (i) => i.period === period && i.variant === "Original",
  );
  const filtered = m.results.filter(
    (i) => i.period === period && i.variant === "Filtered",
  );
  const count = (items: Row[]) => items.reduce((n, x) => n + x.entries, 0);
  const obs = data.observations.filter((o) => o.model === version);
  return (
    <>
      <section className="panel card research">
        <div className="flex wrap">
          <BrainCircuit className="blue" />
          <h2>Entry filters</h2>
          <span className="badge amber">Research only</span>
          <div className="flex wrap end">
            {data.reports.map((report) => (
              <button
                key={report.version}
                className={report.version === version ? "primary" : "secondary"}
                onClick={() => pick(report.version)}
              >
                {report.version} ·{" "}
                {report.version === "D1"
                  ? "DOGE"
                  : report.version === "K2"
                    ? "5 markets"
                    : "3 markets"}
              </button>
            ))}
          </div>
        </div>
        <p>
          Each model uses 60 boosted trees to estimate the net return of an
          entry proposed by the default strategies. It skips estimates at or
          below zero in simulation. It cannot place orders.
        </p>
        <div className="data">
          {Object.entries({
            "Kraken 1m candles": m.rows.toLocaleString("en-US"),
            "Training examples": m.examples.toLocaleString("en-US"),
            "Original entries": count(original),
            "Filtered entries": count(filtered),
          }).map(([label, value]) => (
            <div key={label}>
              <small>{label}</small>
              <b>{value}</b>
            </div>
          ))}
        </div>
        <div className="flex wrap">
          <h2>Historical comparison</h2>
          <div className="flex end">
            {["Validation", "Test"].map((p) => (
              <button
                className={p === period ? "primary" : "secondary"}
                key={p}
                onClick={() => set(p)}
              >
                {p}
              </button>
            ))}
          </div>
        </div>
        <p>
          {period === "Test"
            ? "July – September 2026"
            : version === "K1"
              ? "May – June 2026"
              : "June 2026"}{" "}
          · Each market starts with {money(m.initial)}. Returns include
          simulated costs.
        </p>
        <div className="scroll">
          <table>
            <thead>
              <tr>
                {[
                  "Market",
                  "Entries",
                  "Original net",
                  "Filtered net",
                  "Filtered drawdown",
                  "Filtered fees",
                ].map((k) => (
                  <th key={k}>{k}</th>
                ))}
              </tr>
            </thead>
            <tbody>
              {filtered.map((f) => {
                const ref = original.find((a) => a.symbol === f.symbol)!;
                return (
                  <tr key={f.symbol}>
                    <td>
                      <button
                        onClick={() => {
                          select(f.symbol);
                          go("Backtesting");
                        }}
                      >
                        <Coin sym={f.symbol} />
                        {f.symbol}
                      </button>
                    </td>
                    <td>
                      {ref.entries} → {f.entries}
                    </td>
                    <td className={tone(ref.net)}>{ref.net.toFixed(4)}%</td>
                    <td className={tone(f.net)}>
                      {f.entries ? f.net.toFixed(4) + "%" : "No trades"}
                    </td>
                    <td>{f.drawdown.toFixed(3)}%</td>
                    <td>{money(f.fees)}</td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
        <p className="amber">
          Too few filtered trades to establish profitability. Reducing losses by
          holding cash does not demonstrate a profitable strategy.
        </p>
        <details className="alertFilters">
          <summary>Training dates, inputs and costs</summary>
          <p>
            Training from {m.dates[0]} until {m.dates[1]} UTC, excluding the end
            date. Labels use up to three hours of subsequent prices and exclude
            gaps and split boundaries. The models share some data. The later
            round reused the same July–September evaluation window.
          </p>
          <p>
            Inputs include {m.features.join(", ")}. The replay uses 0.4% fees
            per side, a 0.08% spread and volume-based slippage. Historical
            order-book depth is estimated. These results are simulations.
          </p>
        </details>
      </section>
      <section className="panel card research">
        <div className="flex wrap">
          <h2>Current paper signals · {version}</h2>
          <button className="secondary end" onClick={() => go("Backtesting")}>
            Run a replay <ArrowRight size={15} />
          </button>
        </div>
        {s.mode === "demo" ? (
          <p>Switch to Paper trading to see genuine Kraken signals.</p>
        ) : !s.fresh ? (
          <p>Waiting for fresh Kraken data.</p>
        ) : obs.length ? (
          obs.map((o) => (
            <div className="log wrap" key={o.symbol}>
              <b>
                {o.symbol} · {o.strategy}
              </b>
              {o.verdict} · Modeled net {o.net.toFixed(3)}%{" "}
              <time>{stamp(o.time)} UTC</time>
            </div>
          ))
        ) : (
          <p>
            Waiting for an eligible buy signal with 120 closed candles. Existing
            orders and risk settings stay unchanged.
          </p>
        )}
      </section>
    </>
  );
}
