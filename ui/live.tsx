import { useState } from "react";
import { ShieldAlert, Lock, KeyRound, Power } from "lucide-react";
import {
  api,
  type Config,
  type LiveLimits,
  type Props,
  stamp,
  money,
  color,
} from "./api";
import { Sizing } from "./sizing";
import { Core } from "./visual";
import { ChartPanel } from "./dashboard";
type Review = {
  usd: string;
  mandate: LiveLimits;
  ticket: string;
  config: Config;
};
type AccountSnapshot = {
  venue: string;
  symbol: string;
  time: number;
  cash: string;
  base: string;
  permissions: string;
};
export function Live(p: Props) {
  const { s } = p,
    live = s.live,
    session = live.session;
  const [venue, pick] = useState("Coinbase"),
    [market, choose] = useState("SOL"),
    [account, store] = useState<AccountSnapshot>(),
    [review, set] = useState<Review>(),
    [note, notify] = useState(""),
    [busy, wait] = useState(false);
  const locked = !live.available[venue];
  function selectMarket(symbol: string) {
    store(undefined);
    notify("");
    choose(symbol);
  }
  async function act(path: string, data: unknown) {
    wait(true);
    notify("");
    try {
      store(undefined);
      if (path === "account") {
        store(await api<AccountSnapshot>("live/account", data));
      } else if (path === "prepare")
        set(await api<Review>("live/prepare", data));
      else {
        const result = await api<{ status?: string }>("live/" + path, data);
        set(undefined);
        notify(
          path === "reconcile"
            ? "Verified · " + result.status + " · trading remains stopped"
            : path === "stop"
              ? "Stop requested"
              : "Session authorized",
        );
      }
    } catch (e) {
      notify((e as Error).message);
      set(undefined);
    } finally {
      wait(false);
    }
  }
  const active = {
    ...p,
    sym: session.symbol ?? p.sym,
    s: {
      ...s,
      quotes: Object.fromEntries(
        Object.entries(s.quotes).filter(([k]) => k === session.symbol),
      ),
      account: { ...s.account, positions: {} },
      trades: [],
    },
  };
  return (
    <>
      <div className="flex wrap">
        <h1>Live trading</h1>
        <span className={"pill " + (live.running ? "red" : "amber")}>
          <i />
          {live.info}
        </span>
        <button className="secondary end" onClick={() => p.go("Dashboard")}>
          Paper dashboard
        </button>
      </div>
      {note && (
        <div role="alert" className="banner">
          {note}
        </div>
      )}
      {!live.running &&
        live.unresolved?.map((o) => (
          <section className="panel card recovery" key={o.id}>
            <div className="flex wrap">
              <ShieldAlert className="amber" />
              <h2>Order verification required</h2>
              <span className="badge amber">Trading locked</span>
            </div>
            <p>
              Check {o.venue} for the outcome before taking further action. A
              missing response can mean the order filled. Do not place it again.
            </p>
            <div className="data">
              {Object.entries({
                Venue: o.venue,
                Market: o.symbol + "/USD",
                "Attempt UTC": stamp(o.time),
                Requested: o.side + " " + o.qty,
                Limit: money(o.price, true),
                "Journal status": o.status,
              }).map(([k, v]) => (
                <div key={k}>
                  <small>{k}</small>
                  <b>{v}</b>
                </div>
              ))}
            </div>
            <div className="receiptIds">
              <div>
                Client order ID <code>{o.id}</code>
              </div>
              <div>
                Exchange order ID <code>{o.tx ?? "Awaiting lookup"}</code>
              </div>
            </div>
            {!o.maxFee ? (
              <p role="alert">
                This older entry lacks the required balance evidence. Keep
                trading off and review it offline.
              </p>
            ) : !live.recovery[o.venue] ? (
              <p>
                Read access is unavailable. Configure authenticated HTTPS and
                restricted account and order history access on the host. Live
                routing can stay off.
              </p>
            ) : (
              <div className="actions flex wrap">
                <button
                  className="secondary"
                  disabled={busy}
                  onClick={() => act("reconcile", { id: o.id })}
                >
                  {busy ? "Checking…" : "Check exchange records"}
                </button>
                <small>Read-only exchange check. No orders are sent.</small>
              </div>
            )}
          </section>
        ))}
      {session.venue && (
        <section className="panel card">
          <div className="flex wrap">
            <h2>
              {live.running ? "Real funds" : "Last session"} · {session.venue} ·{" "}
              {session.symbol}/USD
            </h2>
            {live.running && (
              <button className="danger end" onClick={() => act("stop", {})}>
                <Power />
                Stop live session
              </button>
            )}
          </div>
          <div className="data">
            {Object.entries({
              "Session equity": money(session.equity ?? session.cash),
              "Available USD": money(session.cash),
              [session.symbol + " held"]: session.base,
              "Buy spend": money(session.spent) + " / " + money(session.budget),
              "Max loss trigger": money(session.loss),
              "Last bid": money(session.mark, true),
              "Last quote UTC": session.time ? stamp(session.time) : "Waiting",
              "Ends UTC": stamp(session.until!),
            }).map(([k, v]) => (
              <div key={k}>
                <small>{k}</small>
                <b>{v}</b>
              </div>
            ))}
          </div>
          <p>
            {session.decision} {session.reason}
          </p>
          <p>
            Values reflect the last reconciled session, excluding unrelated
            holdings. Check the exchange for remaining assets when the session
            stops.
          </p>
        </section>
      )}
      {live.running ? (
        <>
          <p>
            Kraken reference prices and candles · {session.venue} execution
            book. Selecting a token opens the paper explorer. Stopping or expiry
            leaves positions at the venue.
          </p>
          <div className="livegrid">
            <Core
              {...p}
              sym={session.symbol ?? p.sym}
              liveFocus
              select={(symbol) => {
                p.select(symbol);
                p.go("Token explorer");
              }}
              s={{
                ...s,
                account: { ...s.account, positions: {} },
                focusSymbol: session.symbol ?? null,
                events: [],
              }}
            />
            <ChartPanel {...active} />
          </div>
        </>
      ) : (
        <>
          {!review && <Sizing s={s} market={market} select={selectMarket} />}
          <section className="panel card">
            <h2>Exchange authorization</h2>
            <div className="flex wrap">
              {Object.entries(live.available).map(([k, v]) => (
                <button
                  key={k}
                  disabled={busy}
                  className={venue === k ? "primary" : "secondary"}
                  onClick={() => {
                    store(undefined);
                    pick(k);
                    set(undefined);
                    notify("");
                  }}
                >
                  {v ? <KeyRound /> : <Lock />}
                  {k === "Coinbase" ? "Coinbase Advanced Trade" : "Kraken spot"}
                </button>
              ))}
            </div>
            {!review && (
              <div className="well">
                <div className="flex wrap">
                  <strong>
                    {locked
                      ? "Locked on this host"
                      : "Session authorization available"}
                  </strong>
                  <span className="badge blue">Account access</span>
                </div>
                {!live.recovery[venue] ? (
                  <p>
                    Use your own private HTTPS host. Start with view-only
                    credentials in your host’s secret manager for{" "}
                    {venue.toUpperCase()}_KEY and {venue.toUpperCase()}_SECRET.
                    Leave NEXUS_LIVE off. See SECURITY.md for permissions and
                    login settings. Never enter credentials in this form or in
                    chat.
                  </p>
                ) : (
                  <p>
                    Check permissions, open orders and balances without placing
                    an order. Access checks never authorize trading. A check
                    cancels any pending authorization review.
                  </p>
                )}
                <div className="flex wrap">
                  <label>
                    Spot market
                    <select
                      value={market}
                      disabled={busy}
                      onChange={(e) => selectMarket(e.target.value)}
                    >
                      {live.markets.map((x) => (
                        <option key={x} value={x}>
                          {x}/USD
                        </option>
                      ))}
                    </select>
                  </label>
                  <button
                    className="secondary"
                    disabled={!live.recovery[venue] || busy}
                    onClick={() => act("account", { venue, symbol: market })}
                  >
                    Check account access
                  </button>
                </div>
                {account &&
                  account.symbol === market &&
                  account.venue === venue && (
                    <div role="status">
                      <div className="data">
                        {Object.entries({
                          "Checked UTC": stamp(account.time),
                          "Key permissions": account.permissions,
                          "Available USD": money(account.cash),
                          [market + " units"]: account.base,
                          "Open orders": "None found",
                        }).map(([k, v]) => (
                          <div key={k}>
                            <small>{k}</small>
                            <b>{v}</b>
                          </div>
                        ))}
                      </div>
                      {(+account.base > 0 || +account.cash <= 0) && (
                        <p className="amber">
                          A session requires available USD and a zero starting{" "}
                          {market} balance.
                        </p>
                      )}
                      <p>
                        Account snapshot only. Verify current holdings on{" "}
                        {venue}.
                      </p>
                    </div>
                  )}
              </div>
            )}
            <p>
              Session limits for {market}/USD. The bot checks the exchange
              account before asking for authorization. It uses the saved
              strategies and risk limits from Paper, excluding meme momentum.
              The opening token balance must be zero.
            </p>
            {!review ? (
              <form
                key={venue}
                onSubmit={(e) => {
                  e.preventDefault();
                  const data = new FormData(e.currentTarget);
                  act("prepare", {
                    venue,
                    symbol: market,
                    ...Object.fromEntries(
                      Array.from(data.entries()).map(([k, v]) => [
                        k,
                        Number(v),
                      ]),
                    ),
                  });
                }}
              >
                <div className="inputs">
                  {Object.entries({
                    maxOrder: "Max per buy ($)",
                    budget: "Total buy budget ($)",
                    loss: "Loss trigger ($)",
                    minutes: "Duration (min)",
                    maxFee: "Max fee (%)",
                    slippage: "Max slippage (%)",
                  }).map(([k, v]) => (
                    <label key={k}>
                      {v}
                      <input
                        required
                        name={k}
                        type="number"
                        min={k === "minutes" ? 1 : 0.001}
                        step={k === "minutes" ? 1 : "any"}
                      />
                    </label>
                  ))}
                </div>
                <button
                  className="secondary actions"
                  disabled={
                    !!live.unresolved?.length ||
                    locked ||
                    account?.permissions === "View only" ||
                    busy ||
                    !s.fresh ||
                    s.running ||
                    s.otherRunning ||
                    s.emergency
                  }
                >
                  Verify account and review
                </button>
              </form>
            ) : (
              <div className="well">
                <h2>Authorize real orders · {venue}</h2>
                <p>
                  {review.mandate.symbol}/USD · {money(review.usd)} available ·
                  up to {money(review.mandate.maxOrder)} per buy and{" "}
                  {money(review.mandate.budget)} total buys for{" "}
                  {review.mandate.minutes} minutes. Loss trigger{" "}
                  {money(review.mandate.loss)}. Fee ceiling{" "}
                  {review.mandate.maxFee}%, slippage ceiling{" "}
                  {review.mandate.slippage}%.
                </p>
                <p>
                  Strategies {Object.keys(review.config.strategies).join(", ")}.
                  Stop {review.config.rules.stop}% · target{" "}
                  {review.config.rules.target}% · trailing{" "}
                  {review.config.rules.trail}%.
                </p>
                <form
                  onSubmit={(e) => {
                    e.preventDefault();
                    act("start", {
                      ticket: review.ticket,
                      confirmation: new FormData(e.currentTarget).get(
                        "confirm",
                      ),
                    });
                  }}
                >
                  <label className="wrap">
                    Type START LIVE {venue.toUpperCase()} within 60 seconds{" "}
                    <input name="confirm" autoComplete="off" required />
                  </label>
                  <div className="flex actions">
                    <button className="danger" disabled={busy}>
                      Authorize autonomous trading
                    </button>
                    <button type="button" onClick={() => set(undefined)}>
                      Cancel
                    </button>
                  </div>
                </form>
              </div>
            )}
          </section>
        </>
      )}
      <div className="banner flex">
        <ShieldAlert size={18} />
        Real orders can lose money. Stops depend on the host, liquidity and
        connectivity. They do not guarantee a price. Stopping the bot does not
        sell holdings.
      </div>
      <section className="panel card">
        <h2>Live order journal</h2>
        <div className="scroll">
          {!live.orders.length && <p>No live orders recorded</p>}
          {live.orders.map((o) => (
            <div key={o.id} className="log wrap">
              <time>{stamp(o.time)}</time>
              {o.venue}
              <strong className={color(o.side)}>
                {o.side} {o.symbol}
              </strong>
              {o.recovered && <span className="badge green">Reconciled</span>}
              {o.status} · {o.executed ?? "—"} units · {money(o.cost)} · fee{" "}
              {money(o.fee)} · {o.tx ?? o.id}
            </div>
          ))}
        </div>
      </section>
    </>
  );
}
