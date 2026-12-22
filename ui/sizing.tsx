import { useState } from "react";
import { Calculator, RefreshCw } from "lucide-react";
import { api, clock, money, pct, type State } from "./api";

type VenueEstimate = {
  venue: string;
  time?: number;
  productTime?: number;
  problem?: string;
  ask?: string;
  minimumUnits?: string;
  minOrder?: string;
  minCash?: string;
  cap?: string;
  quantity?: string;
};
type Comparison = {
  symbol: string;
  capital: string;
  time: number;
  allocation: number;
  stop: number;
  fee: number;
  slippage: number;
  venues: VenueEstimate[];
};

export function Sizing({
  s,
  market,
  select,
}: {
  s: State;
  market: string;
  select: (symbol: string) => void;
}) {
  const [capital, setCapital] = useState("33"),
    [comparison, show] = useState<Comparison>(),
    result = comparison?.symbol === market ? comparison : undefined,
    [busy, wait] = useState(false),
    [fault, error] = useState("");
  async function compare() {
    wait(true);
    error("");
    show(undefined);
    try {
      show(
        await api<Comparison>(
          "sizing/" + market + "?capital=" + encodeURIComponent(capital),
        ),
      );
    } catch (e) {
      error((e as Error).message);
    } finally {
      wait(false);
    }
  }
  return (
    <section className="panel card sizing">
      <div className="flex wrap">
        <Calculator className="blue" size={19} />
        <h2>Order size calculator</h2>
        <span className="badge blue">Public data</span>
      </div>
      <p>
        Compare spot minimums using a hypothetical USD balance and your saved
        risk limits. No account connection or trade required.
      </p>
      <form
        className="flex wrap"
        onSubmit={(e) => {
          e.preventDefault();
          compare();
        }}
      >
        <label>
          Pair
          <select
            disabled={busy}
            value={market}
            onChange={(e) => {
              select(e.target.value);
              show(undefined);
            }}
          >
            {s.live.markets.map((k) => (
              <option value={k} key={k}>
                {k}/USD
              </option>
            ))}
          </select>
        </label>
        <label>
          Starting balance
          <input
            required
            disabled={busy}
            type="number"
            min="1"
            max="1000000000"
            step=".01"
            value={capital}
            onChange={(e) => {
              setCapital(e.target.value);
              show(undefined);
            }}
          />
        </label>
        <div className="flex">
          {[33, 100, 500].map((n) => (
            <button
              key={n}
              type="button"
              className={+capital === n ? "preset chosenPreset" : "preset"}
              disabled={busy}
              onClick={() => {
                setCapital(String(n));
                show(undefined);
              }}
            >
              ${n}
            </button>
          ))}
        </div>
        <button className="secondary end" disabled={busy || !s.fresh}>
          {result && <RefreshCw />}
          {busy
            ? "Checking markets…"
            : result
              ? "Refresh estimates"
              : "Compare venues"}
        </button>
      </form>
      {!s.fresh && <p>Waiting for a connected market feed.</p>}
      {fault && (
        <p role="alert" className="red">
          {fault}
        </p>
      )}
      {result && (
        <>
          <div className="two comparisons">
            {result.venues.map((v) => {
              const stale =
                !s.fresh || (v.time !== undefined && s.time - v.time > 20);
              return (
                <article className="well" key={v.venue}>
                  <div className="flex wrap">
                    <strong>{v.venue}</strong>
                    <span
                      className={
                        "end badge " + (v.problem || stale ? "amber" : "green")
                      }
                    >
                      {stale
                        ? "Refresh required"
                        : v.problem
                          ? "Unavailable or limited"
                          : "Meets size checks"}
                    </span>
                  </div>
                  {v.time && (
                    <>
                      <div className="calcSummary">
                        <small>Minimum order incl. fee</small>
                        <b>{money(v.minOrder)}</b>
                      </div>
                      <dl>
                        {Object.entries({
                          "Your position cap": money(v.cap),
                          "Minimum balance at current limits": money(v.minCash),
                          ["Minimum " + result.symbol + " quantity"]:
                            v.minimumUnits,
                          "Best ask": money(v.ask, true),
                          "Quote UTC": clock(v.time),
                        }).map(([k, val]) => (
                          <div key={k}>
                            <dt>{k}</dt>
                            <dd>{val}</dd>
                          </div>
                        ))}
                      </dl>
                    </>
                  )}
                  {v.problem && <p className="amber">{v.problem}</p>}
                </article>
              );
            })}
          </div>
          <p>
            {result.symbol}/USD · {money(result.capital)} balance ·{" "}
            {pct(result.allocation).replace("+", "")} allocation ceiling ·{" "}
            {result.stop}% stop · {result.fee}% fee ceiling · {result.slippage}%
            slippage. Estimates include exchange rounding and a modeled sale at
            the stop. Prices, depth and actual fees can change. Size checks do
            not authorize orders.
          </p>
        </>
      )}
    </section>
  );
}
