# Architecture and roadmap
Single-operator local terminal. A single FastAPI process serves the built strict React/TypeScript SPA and a same-origin API. Vite builds static assets without a second runtime. SQLAlchemy supports SQLite locally and PostgreSQL in Compose. No broker required for a single writer. Browser clients receive invalidation via WebSocket and can poll over HTTP.

Public Kraken spot quotes and OHLC → validated cache → quantitative features → strategy proposals → independent safety and risk gate → delayed paper broker → transactional ledger and journal. Process restart disarms execution. Demo uses its own account and deterministic generated candles. Historical replay runs in isolation, advancing one bar at a time. Read-only Solana discovery uses DEX Screener plus optional Solana RPC. No model or external metadata authorizes fills. No credentials required for public data or simulation. Use a local password for private deployments, DATABASE_URL for Postgres and optional SOLANA_RPC_URL for chain evidence. No wallet secrets. Real execution would require separately scoped credentials, permission review and reconciliation.

## Delivery sequence
1. Foundation, documented boundaries and persistent state.
2. Provider and event contracts, continuous ingestion and demo.
3. Indicators, strategies, safety, risk, transactional paper fills and recovery.
4. Terminal, avatar, explorer, chart, monitoring and controls.
5. Isolated historical replay, performance comparisons and configuration.
6. Evaluate optional integrations independently of execution.
7. Harden auth, packaging, operator documentation and recovery.
8. Run unit, integration, browser and deployment checks. Report actual gaps.

## Implemented system

The client is a Vite-built React SPA, with strict TypeScript, locally bundled fonts and SVG/CSS animation. FastAPI owns browser sessions and serves static assets and the API. SQLAlchemy Core manages connections and transactional state. A single AsyncIO process owns mutation order. Worker tasks poll Kraken, listen for tickers, discover DEX profiles, generate deterministic demo candles, monitor freshness and run the independent live controller. A separate thread handles bounded historical experiments. This design does not support multiple writers. For horizontal scaling, separate the broker under a database-enforced lease before adding processes.

| Path | Responsibility |
| --- | --- |
| server/market.py | Positive finite prices, timestamp and candle validation, public providers, simulated samples, SPL evidence |
| server/quant.py | Typed configuration, features, regimes and long-only proposals |
| server/broker.py | Decimal marks and cost basis, sizing, exits and paper fills |
| server/engine.py | Market event processing, account state, pending orders, safety pauses and audit records |
| server/store.py and migrations | SQLite or PostgreSQL transaction boundary, snapshots, candle history and journals |
| server/replay.py | Closed-bar chronological evaluation, independent periods and strategy comparisons |
| server/sizing.py | Public two-venue comparison using the same minimum and quantity arithmetic as live entry |
| server/live.py and venues.py | Time-limited authorization, live risk checks, venue authentication, preview, dispatch and confirmation |
| server/main.py | Server lifecycle, cookie sessions, API and socket |
| ui | Typed API models, terminal shell, charts, agent, pages and live authorization |
| tests | Deterministic domain tests, API and browser workflows, isolated venue fixtures |

## Market assumptions

Kraken AssetPairs refreshes approximately every 15 minutes. A batched Ticker request runs roughly every five seconds. A separate worker refreshes 720-bar OHLC windows in groups of three distinct pairs, requesting recent changes after warm-up. Held and pending markets have refresh priority. A missing active book disarms the engine. Independent thin or invalid books are omitted. The final provisional row never enters paper signals or replay. HTTP Date timestamps denote feed responses, not individual fills. Change is since midnight UTC, and 24h volume is base volume times VWAP. Price from the last trade can differ from the executable book. Depth is the smaller top bid/ask quantity times last price, not whole-book dollar depth. The quote expires in 20 seconds. Missing, crossed or nonfinite data fail validation. Timestamp duplicates are ignored. The current minute is excluded from indicators. Default history requires 60 consecutive closed one-minute candles with a recent final bar. Public WebSocket ticker updates can modify the displayed current candle only. The client also refreshes candles over REST. Network failures use capped exponential backoff.

DEX Screener latest profiles are sampled every 90 seconds. Up to 25 Solana addresses are batched, each represented by its most liquid returned base pair. New means newly observed in this set. Pair age is not token creation time. One rotating address is checked against finalized Solana RPC mint metadata and largest token accounts. Top ten accounts can include pools and custodians. This is not owner attribution. Missing evidence remains unknown, including developer ownership, locks, transfer taxes, clusters and sell restrictions. All DEX candidates are blocked from execution. No 24h DEX response is used to fill a trade.

## Scores, rules and execution

Let M be the percentage move over ten completed bars, V the last volume divided by the preceding 20-bar mean, T the 12/26 EMA percentage difference and I the normalized best bid minus ask quantity imbalance. Opportunity is the integer rounded to [0,100] from

```
40 + clamp(20 M, -22, 22) + min(18, 8 V) + clamp(40 T, -15, 15) + 5 I
```

Mean reversion uses min(100, -30 z) on qualifying negative 20-close z-scores. Unavailable history yields zero. Spot risk is the percentage of failed mandatory checks. Solana safety is 100 minus the percentage of unknown or failed checks. These are rule summaries, not probabilities. CLEAN refers exclusively to validated spot market conditions. RSI uses 14 simple changes. MACD uses a 9-bar EMA signal, ATR averages 14 true ranges and VWAP weights closing prices by bar volume over up to 120 bars. The exact six rule sets and regime thresholds are in quant.py. Strategy order is deterministic. The move versus cost test is heuristic, not a forecast. There is no LLM in the execution path.

Paper orders wait for a later timestamped quote. Buy quantity uses the ask plus the slippage ceiling. Sells use the bid. Modeled adverse slippage in percent is 0.025 + 0.4 × quantity / displayed size. At most one quarter of the top size fills, then the remainder cancels. Default fees are 0.4% per side. Spot settlement has no simulated blockchain fee. Cash, risk budget, total exposure and per-position caps bound sizing. One position per symbol. Stop, trailing and target triggers use the marked bid. No pyramiding. Pausing cancels pending paper orders, including exits. No resting orders survive a restart.

Simulation account snapshots include decimal strings. The journal records deposits, quote batches, changed signals, order transitions, fills, events, equity, versions, DEX snapshots and experiments. The candle key is source, symbol and timestamp. Data older than 30 days is pruned from candles only. No automatic journal deletion. Financial changes and their journal rows commit together. Reset creates a new account ID. Startup checks deposit plus signed fills minus costs against cash and quantities. Live dispatches have an independent journal with a unique client ID and status. See SECURITY.md for recovery.

Replay reads completed history, calculates features from prior bars and executes against each new open with a configured spread. It approximates book size as 5% of previous volume and scales recent volume to a day. It lacks historical trade counts, so the meme strategy cannot satisfy its count filter in replay. Training, validation and test use 50/30/20 of usable data. Three expanding-history forward periods start with fresh capital, fixed rules and disjoint evaluation windows. No fitting or automatic promotion occurs. Sharpe and Sortino are zero-benchmark, per-bar statistics, suppressed on short or degenerate samples. Net return includes marked open positions. Gross adds back fees only. Small samples and the fixed spot universe can introduce bias.

## Exchange checks and alerts

The calculator uses Kraken ticker data and AssetPairs metadata plus on-demand Coinbase public product and best-book snapshots. Product data refresh roughly every 15 minutes. The read path rejects product snapshots over 30 minutes old and books over 20 seconds old. Coinbase book reuse lasts up to ten seconds with a half-second request interval and a 60-second cooldown after a rate-limit response. Each provider can return a separate failure. A fresh primary market feed is required.

The USD cap is the balance multiplied by the smallest of the allocation fraction, exposure fraction and risk percentage divided by the total percentage loss allowance. That allowance sums the stop, twice the fee and slippage ceilings, and the spread threshold. The buy limit rounds down to a price tick. Estimated minimum quantity rounds up to cover both venue minimums and a sale after the modeled stop and slippage. Minimum cash includes the fee ceiling and rounds up to cents. The full proposed size must fit within one quarter of displayed bid and ask quantities. Actual venue checks also require account permissions, budgets, fresh data, strategy conditions, acceptable fees and order validation.

Account checks, authorization preparation, recovery and live order processing share one asynchronous lock. Account inspection cannot produce an authorization ticket. The append-only live journal stores a unique client ID, pre-dispatch balances, maximum fee, requested terms and each status transition. Final receipts require an exact asset balance and at most one cent of USD rounding discrepancy for a fill. Recovery queries a known exchange ID directly. For a lost acknowledgement, Kraken ClosedOrders is filtered by client ID from 60 seconds before the attempt. Coinbase order history is searched from 60 seconds before to 300 seconds after the attempt with a five-page ceiling. Missing, ambiguous or incomplete results keep the lock. A final result requires a separate order lookup and a fresh balance read. Operator recovery never calls order placement.

Migration 003 adds an indexed notification inbox. Non-scan event rows and their notifications share a transaction. The live order journal is independent, so an unresolved record remains visible even if a later alert write fails. Live events use the paper inbox. The separate demo inbox cannot acknowledge paper alerts. Acknowledgements update an inclusive sequence range within the requested mode. There is no historical backfill or automatic purge.

## Interfaces

Use /docs for the route index and /openapi.json for request definitions. Send JSON, an authenticated cookie when enabled and X-Nexus set to 1 for mutations. WebSocket /ws emits a revision integer in a JSON object on writes. Clients fetch state on invalidation and poll on disconnect. Frontend requests and state are defined in ui/api.ts.

- GET /api/{mode}/state returns the current ledger, health, quotes, decisions, checks, watchlist, DEX evidence, open positions, recent orders and notifications. Mode is paper or demo.
- GET /api/{mode}/bars/{symbol} returns source and arrays of UTC second, open, high, low, close and volume. GET /api/{mode}/history/{kind} returns recent journal entries including archived accounts.
- POST /api/{mode}/command handles start, pause, stop, unlock, close, config, reset, watch, order and cancel. Use a fresh request key on orders and close. Repeated order keys reject. POST /api/emergency disarms all modes.
- POST /api/{mode}/backtest accepts balance, symbol, spread and configuration. No orders leave replay.
- GET /api/sizing/{symbol}?capital=33 returns estimates and independent warnings for the two venues. The capital input is hypothetical USD with at most two decimals.
- GET /api/{mode}/notifications accepts an optional exclusive before sequence. Each page contains up to 50 entries plus unread and more. POST /api/{mode}/notifications/read takes the newest received sequence in through.
- POST /api/live/account takes venue and symbol. POST /api/live/reconcile takes only a journal client UUID in id. Both require a secure operator session with the configured origin and the corresponding host credentials. They work while routing is off.
- POST /api/login and /api/logout manage the single operator. POST /api/live/prepare, /api/live/start and /api/live/stop are independent of paper commands. No arbitrary provider URL or order payload is accepted from a browser.

## Official integration references

[Kraken OHLC](https://docs.kraken.com/api/docs/rest-api/get-ohlc-data/), [ticker](https://docs.kraken.com/api/docs/rest-api/get-ticker-information/), [WebSocket](https://docs.kraken.com/api/docs/websocket-v2/ticker/), [rate limits](https://support.kraken.com/articles/206548367-what-are-the-api-rate-limits-), [permissions](https://docs.kraken.com/api-reference/account-data/get-api-key-info), [authentication](https://docs.kraken.com/api/docs/guides/spot-rest-auth/), [orders](https://docs.kraken.com/api/docs/rest-api/add-order/), [Coinbase permissions](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/data-api/get-api-key-permissions), [Coinbase preview](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/orders/preview-orders), [Coinbase orders](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/orders/create-order), [DEX Screener](https://docs.dexscreener.com/api/reference), [Solana mint accounts](https://solana.com/docs/rpc/http/getaccountinfo) and [largest accounts](https://solana.com/docs/rpc/http/gettokenlargestaccounts).

Additional references include [Kraken closed orders](https://docs.kraken.com/api-reference/account-data/get-closed-orders), [Kraken pair metadata](https://docs.kraken.com/api/docs/rest-api/get-tradable-asset-pairs/), [Coinbase order history](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/orders/list-orders), [order details](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/orders/get-order), [public product](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/public/get-public-product) and [public book](https://docs.cdp.coinbase.com/api-reference/advanced-trade-api/rest-api/public/get-public-product-book).

## Desktop and research extensions

The Windows launcher uses the existing application server and SQLite under the signed-in Windows user's local application data. An exclusive file lock prevents simultaneous instances writing this account. A random application login is single use and the listener binds only to IPv4 loopback. Same-origin requests and a constrained content policy isolate the local page. The browser signs a form-encoded nonce for two fixed Kraken paths with Web Crypto. The local relay checks request scope, key identity, permission allowlist and returned numeric amounts. The private API secret and account response are excluded from the local journal. This viewer is distinct from server-side exchange adapters.

GET /api/research returns stored time splits, simulation summaries and second opinions on supported buy proposals from the paper feed. Models are numeric regression trees with a fixed input schema, stored in JSON. There is no executable model deserialization. The model can filter hypothetical entries in isolated replays. It has no route into the order dispatcher. The training manifest records each archive, member and digest. The research README describes the procedure. The [Kraken public OHLCVT archives](https://support.kraken.com/articles/360047124832-downloadable-historical-ohlcvt-open-high-low-close-volume-trades-data), [authentication](https://docs.kraken.com/api/docs/guides/spot-rest-auth/), [key permissions](https://docs.kraken.com/api-reference/account-data/get-api-key-info) and [balances](https://docs.kraken.com/api/docs/rest-api/get-account-balance/) are the relevant integration references.

## Multiple simultaneous simulation positions

One worker ranks candidates across the complete quote snapshot. It queues several validated proposals in one commit and checks the next quote separately for each order. Market selection affects automatic entries, not exits. A single manual basket uses POST /api/{mode}/command with action basket, two or more distinct symbols in symbols, a fresh key, confirm set to true and an optional USD amount per coin. Queue validation is atomic, execution is independent. Repeating the basket key cannot resubmit. Every pending buy reserves its allowed gross value, fee allowance and slot, including the meme sublimits. An order excludes its own reservation during revalidation. Sells release capacity only after a fill. Existing accounts keep their pre-upgrade market selection. The funded venue allowlist is separate and explicit.


## Meme coverage and selection

The versioned catalog joins [CoinGecko meme markets](https://docs.coingecko.com/reference/coins-markets) with the [Kraken exchange ticker feed](https://docs.coingecko.com/reference/exchanges-id-tickers) using unique coin IDs, followed by [Kraken online USD spot identities](https://docs.kraken.com/api/docs/rest-api/get-tradable-asset-pairs/). XDG maps to DOGE. The product worker rechecks each exact pair key. Token thumbnails use the captured URLs in ui/coins/sources.json. Logos identify their respective projects. They are served locally.

Run `.venv/bin/python research/refresh_memes.py` from the repository root to regenerate the catalog using keyless public endpoints. Review additions, removals and logo identity changes before release. Preserve any symbol in an existing configuration, version or position until a migration explicitly retires it. New listings are visible through live CoinGecko pages before catalog approval. This snapshot cannot establish exhaustive global coverage. Reported volume and rank can change while paginating.

The numerical Auto-pick selector in server/selection.py is a simulation heuristic. It applies only to qualifying strategy setups. Within the trailing 500 settled one-minute bars it compares signed ten-minute momentum, average relative high-low range and log relative volume. Similarity requires each deviation to stay within its configured code tolerance. It keeps up to 20 nearest cases with disjoint outcome windows after the last gap. It reserves the latest 11 observations for the current context. History must have positive volume in each outcome bar. Standard entries require eight cases. If the first search returns fewer, the system tries up to 719 completed bars and uses the larger sample. A valid result from the first search is always retained. Replay uses the same extended data for the signal while retaining the original 500-bar volume model. Enter at the next open and measure up to 15 minutes, shortened by expiry. Stops take precedence when a candle crosses both limits. Use the worse opening price on a gap below a stop and cap a winning return at the target.

The rank is the mean historical return minus current spread, twice the configured fee and slippage ceiling, and one sample standard error. Require more than 0.10 percentage points after deductions. This is a conservative ranking rule, without probability calibration or an out-of-sample profitability claim. Outcomes share market conditions. Historical bar stops can differ from sampled quote exits. The picker does not update the trained research models. The broker applies the original independent limits, rechecks subsequent signals, and keeps the selected expiry on each automatic position. Live preparation explicitly excludes the simulation selector.

GET /api/memes?page=1 uses authenticated, rate-limited 100-row pages, a 16-page cache and 120-second TTL. POST /api/memes/test accepts a recent category ID, action simulate, exit or cancel, and optional amount. It accepts no price from the caller. The worker batches up to ten IDs about every 65 seconds. Simulations wait for strictly newer observations with provider timestamps within five minutes. The entry request expires after ten minutes without an observation. The next reference price after an exit request is used. Marked P&L deducts the greater of 2% or the configured spread ceiling plus two fees and two slippage allowances. This is a price experiment with no order book, wallet or ledger impact. Pausing and restarting cancel open experiments. Research results are journaled separately under study_result.

## Automatic coin selection

New paper configurations set botChooses to true. Legacy configurations and Demo default to their existing lists. In Bot chooses mode the effective universe is the full reviewed market catalog for that simulation. The saved markets list stays separate. Each fresh snapshot is ranked across the available universe by adjusted return, then score and symbol. Auto-pick is mandatory in this mode. Each strategy, risk check, allocation cap and exit rule still applies. A proposal denied a reservation can compete again when capacity opens. Existing orders must still wait for a later quote and pass signal and account checks. The funded adapter clears the simulation selection and trial flags and retains its independent single-market allowlist.

POST /api/{mode}/command with action choose applies only while paused without pending orders. It uses the server's current strategies, limits and custom list and records the previous version. The command never starts the bot. The selection object in GET /api/{mode}/state reports the effective market count, counts with continuous history and passing checks, unreserved buy candidates and ranked setups. Stale feeds suppress proposals. Orders tagged botChoice and the event journal distinguish automatic reservations from actual fills.

## Eight simultaneous picks

The default simulation position limit is eight. Bot chooses respects any tighter saved limit and counts all positions and pending buys against capacity. A pending sell holds its slot until the fill. Ranking by adjusted return and next-quote revalidation remain unchanged. Each automatic order uses the smaller of independent broker limits and one equal share of the overall exposure limit. Meme orders also share the separate meme budget across the permitted number of meme positions. Replay uses the same per-entry sizing for this mode. Manually entered amounts and the funded single-market adapter retain their own limits.

The selection snapshot reports limit, candidates and watching. For Bot chooses, it runs ranked buys through the broker on a private account copy to preview simultaneous capacity. It then checks screened HOLDs in score order against the remaining space for display. Neither preview nor watching mutates the real account or submits orders. The chooseEight command switches to automatic selection and sets the position limit to eight, versioning the previous settings. It requires a paused simulation without pending orders and does not start trading.


## Paper entry diagnostics and optional trials

The selection groups in GET /api/{mode}/state partition the enabled markets once per snapshot. Held or pending symbols are separate. Missing or stale quotes and gaps, failed market checks, risk constraints, missing strategy signals, insufficient movement, sparse history and below-margin estimates are distinct from eligible entries. Screening continues while trading is paused. A preview does not reserve capacity.

POST /api/paper/command accepts enableTrials and disableTrials only when paused, without pending orders, with Bot chooses enabled. The server changes only the paperTrials flag on its current configuration and journals the previous version. The flag defaults to false, clears on custom selection and is disabled by the funded adapter. Trials work on Kraken paper quotes and in replay. They never override a completed below-margin estimate, disable any broker limit or weaken the recheck before a paper fill.

An otherwise qualifying non-mean-reversion setup with fewer than eight matches can enter an experimental paper trade only if all of the following hold.

- 150 consecutive settled minutes and at least 12 of the most recent 15 minutes traded. Latest volume at least equals the preceding 20-bar mean.
- Entry score at least 70 and at least the configured strategy minimum. EMA12 exceeds EMA26. Price closes above VWAP and above its values three and thirty minutes ago.
- Ten-minute gain and profit target both exceed spread, two fees, two slippage allowances and 0.10 percentage points. This is a backward-looking filter. No profit estimate is assigned.

Standard qualifying estimates rank first. Trials follow by score then symbol, receive at most a quarter of the normal budget and expire on the same horizon. The broker computes this fraction before capping against its prior reservation at fill. A change between trial and standard cancels the original proposal. Trial flags continue through positions, partial exits and the journal. Pausing cancels pending paper orders and retains existing positions.
