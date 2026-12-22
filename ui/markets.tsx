import { useState } from "react";
import { Check, Layers3, ShoppingBasket } from "lucide-react";
import { money, type Config, type Props, type State } from "./api";
import { Coin } from "./visual";

function toggle(selected: string[], symbol: string) {
  return selected.includes(symbol)
    ? selected.filter((x) => x !== symbol)
    : [...selected, symbol];
}

function CoinPicker({
  s,
  selected,
  change,
  manual = false,
}: {
  s: State;
  selected: string[];
  change: (symbols: string[]) => void;
  manual?: boolean;
}) {
  const pending = Object.values(s.account.pending);
  const [search, setSearch] = useState("");
  const match = (sym: string) =>
    (sym + " " + s.markets[sym])
      .toLowerCase()
      .includes(search.trim().toLowerCase());
  return (
    <div className="marketPicker">
      {s.memeCoins.length > 10 && (
        <input
          type="search"
          placeholder="Filter by name or symbol"
          aria-label="Filter coins"
          value={search}
          onChange={(e) => setSearch(e.target.value)}
        />
      )}
      {[false, true].map((meme) => (
        <div key={String(meme)}>
          <h3>{meme ? "Meme coins" : "Other spot markets"}</h3>
          <div className="coinGrid">
            {Object.keys(s.markets)
              .filter((sym) => match(sym) && s.memeCoins.includes(sym) === meme)
              .map((sym) => {
                const active = selected.includes(sym);
                const held = s.account.positions[sym];
                const queued = pending.some((o) => o.symbol === sym);
                const status = held
                  ? "Held"
                  : queued
                    ? "Pending"
                    : !s.quotes[sym]
                      ? "Waiting"
                      : null;
                return (
                  <button
                    type="button"
                    key={sym}
                    aria-label={sym}
                    aria-pressed={active}
                    title={s.markets[sym]}
                    disabled={manual && !!status && !active}
                    onClick={() => change(toggle(selected, sym))}
                  >
                    <Coin sym={sym} size={21} />
                    {sym}
                    {manual && status ? (
                      <small className="end">{status}</small>
                    ) : active ? (
                      <Check className="end" size={15} />
                    ) : null}
                  </button>
                );
              })}
          </div>
        </div>
      ))}
    </div>
  );
}

export function Markets({
  s,
  cfg,
  edit,
}: {
  s: State;
  cfg: Config;
  edit: (c: Config) => void;
}) {
  const markets = Object.keys(s.markets);
  const choose = (markets: string[]) => edit({ ...cfg, markets });
  const presets: [string, string[]][] = [
    ["All coins", markets],
    ["Meme coins only", s.memeCoins],
    ["Exclude memes", markets.filter((sym) => !s.memeCoins.includes(sym))],
    ["Clear", []],
  ];
  return (
    <div className="marketConfig">
      <div className="flex wrap">
        <Layers3 className="blue" size={17} />
        <b>Automatic trading</b>
        <span className="green">
          {cfg.botChooses
            ? "All " + markets.length + " markets"
            : cfg.markets.length + " of " + markets.length + " coins"}
        </span>
      </div>
      <div
        className="flex wrap scannerTabs scopeTabs"
        role="group"
        aria-label="Coin selection"
      >
        <button
          type="button"
          className="secondary"
          aria-pressed={cfg.botChooses}
          onClick={() => edit({ ...cfg, botChooses: true, autoPick: true })}
        >
          Bot chooses
        </button>
        <button
          type="button"
          className="secondary"
          aria-pressed={!cfg.botChooses}
          onClick={() =>
            edit({ ...cfg, botChooses: false, paperTrials: false })
          }
        >
          Custom list
        </button>
      </div>
      <div className="autoConfig">
        {cfg.botChooses ? (
          <>
            <strong className="green">Automatic coin selection</strong>
            <p>
              The bot compares every supported{" "}
              {s.mode === "paper" ? "Kraken USD" : "demo"} market, including{" "}
              {s.memeCoins.length} meme coins. It can hold up to{" "}
              {Math.min(8, cfg.rules.slots)} at once. Each automatic pick can
              use up to{" "}
              {Math.min(
                cfg.rules.allocation,
                cfg.rules.exposure / Math.min(8, cfg.rules.slots),
              ).toLocaleString("en-US", { maximumFractionDigits: 3 })}
              % of equity before fees, subject to risk limits. Watching means no
              order has been placed.
            </p>
          </>
        ) : (
          <label>
            <input
              type="checkbox"
              checked={cfg.autoPick}
              onChange={(e) => edit({ ...cfg, autoPick: e.target.checked })}
            />
            Auto-pick
          </label>
        )}
        {s.mode === "paper" && cfg.botChooses && (
          <>
            <label>
              <input
                type="checkbox"
                checked={cfg.paperTrials}
                onChange={(e) =>
                  edit({ ...cfg, paperTrials: e.target.checked })
                }
              />
              Enable paper trials
            </label>
            <p>
              With fewer than eight matches, test strong momentum at a quarter
              of normal size. Requires confirmed gains over 3, 10 and 30
              minutes, sustained volume and a score of at least 70. Trials have
              no return estimate and can lose money.
            </p>
          </>
        )}
        <p>
          {cfg.autoPick
            ? "Standard entries need 8 similar periods and over 0.10% after spread, fees, slippage and an uncertainty deduction. Automatic positions expire after at most 15 minutes."
            : "Rank qualifying setups by strategy score. Automatic entries are still enabled for selected coins."}
        </p>
        <small>
          Pause to save changes. Open positions keep their exits while the bot
          runs. Estimates can be wrong.
        </small>
      </div>
      {!cfg.botChooses && (
        <>
          <div className="flex wrap">
            {presets.map(([label, symbols]) => (
              <button
                key={label}
                type="button"
                className="secondary"
                onClick={() => choose(symbols)}
              >
                {label}
              </button>
            ))}
          </div>
          <CoinPicker s={s} selected={cfg.markets} change={choose} />
        </>
      )}
      <p>
        Up to {cfg.botChooses ? Math.min(8, cfg.rules.slots) : cfg.rules.slots}{" "}
        positions · {cfg.rules.exposure}% total exposure. Meme coins share{" "}
        {cfg.rules.memeSlots} of those slots and up to {cfg.rules.memeExposure}%
        of equity. Adjust in Risk management.
      </p>
      {((!cfg.botChooses && !cfg.markets.length) ||
        !Object.keys(cfg.strategies).length) && (
        <p className="amber">
          Automatic entries are off. Manual simulation remains available.
        </p>
      )}
    </div>
  );
}

export function Basket({ s, cmd, go }: Props) {
  const [selected, change] = useState<string[]>([]),
    [amount, setAmount] = useState(""),
    [busy, wait] = useState(false);
  const rules = s.config.rules;
  const pending = Object.values(s.account.pending)
    .filter((o) => o.side === "BUY")
    .map((o) => o.symbol);
  const held = Object.keys(s.account.positions);
  const used = [...held, ...pending];
  const free = Math.max(0, rules.slots - used.length);
  const memes = selected.filter((x) => s.memeCoins.includes(x));
  const memeFree = Math.max(
    0,
    Math.min(
      free,
      rules.memeSlots - used.filter((x) => s.memeCoins.includes(x)).length,
    ),
  );
  const problem = !s.running
    ? "Start the bot to submit simulated orders."
    : !s.fresh
      ? "Waiting for fresh quotes."
      : selected.some((x) => used.includes(x))
        ? "Remove held or pending coins."
        : selected.length < 2
          ? "Select at least two coins."
          : selected.length > free
            ? "Not enough open slots."
            : memes.length > memeFree
              ? "Meme position limit reached."
              : "";
  const mode = s.mode === "paper" ? "paper" : "demo";
  return (
    <details className="panel basket">
      <summary>
        <ShoppingBasket size={18} className="green" />
        Buy multiple coins{" "}
        <small>
          {mode} · {free} slots free · {memeFree} for memes
        </small>
      </summary>
      <form
        onSubmit={async (e) => {
          e.preventDefault();
          if (
            problem ||
            busy ||
            !confirm(
              "Queue " +
                mode +
                " buys for " +
                selected.join(", ") +
                " at " +
                (amount ? money(amount) : "the allowed risk size") +
                " per coin? Fills can differ or fail.",
            )
          )
            return;
          wait(true);
          try {
            if (
              await cmd("basket", {
                symbols: selected,
                amount: Number(amount),
                confirm: true,
              })
            ) {
              change([]);
              setAmount("");
              go("Positions");
            }
          } finally {
            wait(false);
          }
        }}
      >
        <p>
          These are manual simulated market orders. All coins must pass risk
          checks before any order is queued. Each fills independently on a later
          quote.
        </p>
        <CoinPicker s={s} selected={selected} change={change} manual />
        <div className="flex wrap">
          <label>
            USD per coin
            <input
              type="number"
              step="0.01"
              min="0.01"
              value={amount}
              onChange={(e) => setAmount(e.target.value)}
              placeholder="Risk sized"
            />
          </label>
          <button className="primary" disabled={!!problem || busy}>
            Queue {selected.length} {mode} buys
          </button>
          {selected.length > 0 && (
            <button
              type="button"
              className="secondary"
              onClick={() => change([])}
            >
              Clear
            </button>
          )}
        </div>
        <p role="status">
          {problem ||
            (amount
              ? money(+amount * selected.length) + " total before fees"
              : "Each coin uses its remaining risk allowance.")}
        </p>
      </form>
    </details>
  );
}
