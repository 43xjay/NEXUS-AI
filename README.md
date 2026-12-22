# NEXUS AI

Single-operator cryptocurrency terminal. The default account is **paper**, using public Kraken prices and simulated USD. Opening the site never starts real orders. The sample generator lives only in Demo. There is no claim of profitability. Read [REPORT.md](REPORT.md) for verification boundaries and [SECURITY.md](SECURITY.md) before handling money.

## Host the website on Render

[![Deploy to Render](https://render.com/images/deploy-to-render-button.svg)](https://render.com/deploy?repo=https://github.com/43xjay/NEXUS-AI)

Use the button for a new service, or use the manual settings below. Choose one method to avoid duplicate services. The Blueprint uses one free Docker web service in Ohio with no paid resources or exchange credentials. Supply a unique random `NEXUS_PASSWORD` of 20–256 characters in Render. Keep it in your password manager.

| New Web Service field | Setting |
| --- | --- |
| Repository and branch | `43xjay/NEXUS-AI` on `main` |
| Name | `nexus-ai-43xjay` or an available name |
| Language | Docker |
| Region and compute | Ohio, Free |
| Root Directory | Leave blank |
| Dockerfile Path | `./Dockerfile` |
| Docker Build Context Directory | `.` |
| Docker Command | Leave blank. The image starts the API and serves the compiled website on the assigned port. |
| Health Check Path | `/health` |
| Environment Variables | `NEXUS_PASSWORD` set privately, `COOKIE_SECURE` set to `1`, `NEXUS_LIVE` set to `off` |

If you see a Go command or a required Start Command, change Language to Docker. Choose **Deploy Web Service**. Once the status is **Live**, open the HTTPS address shown in Render and sign in using the operator password. The first public quotes can take a minute. Render blocks money movement in this app. Never add exchange keys to this service.

For an uptime monitor use HTTP GET or HEAD on the service URL ending in `/health`. The public check returns HTTP 200 when workers are healthy and HTTP 503 for a worker failure. The separate `market` field in GET responses reports quote freshness. During an upstream outage it can be false on a healthy web service. No login or secrets are needed for monitoring.

**Free plan limitation.** [Render Free](https://render.com/docs/free) can sleep after 15 minutes without incoming traffic. The default SQLite ledger and settings can be lost at sleep, restart or redeploy. Use the Windows or local Docker edition for persistent paper history, or configure an independently provisioned durable database using `DATABASE_URL` with the `postgresql+psycopg://` driver. Never share a database between running instances. An uptime monitor cannot guarantee continuous trading or save the ledger.

## Windows desktop edition

If you downloaded **Nexus-Windows.zip**, use File Explorer to extract the entire archive. Open the Nexus folder and double-click **NEXUS.cmd**. On Windows 10 or 11 x64 the bundled Python runtime serves the site on your own PC and opens the default browser. Keep the console open. Ctrl+C stops the local service. Read the included instructions and use a current, trusted browser profile.

The desktop edition opens **Kraken account**. For an optional read-only balance check use a dedicated Kraken Pro key with only Query Funds permission. Never reuse a key disclosed in chat. Disconnect before leaving the PC. Choose Paper dashboard to work with simulated funds without credentials. Desktop mode blocks all real orders. The hosted preview has no key input. See [SECURITY.md](SECURITY.md) for details.

**Model lab** compares three frozen research models using real Kraken history. **Backtesting** also runs supported filters on the current Kraken window. Read [research/README.md](research/README.md) before interpreting these results. The research models do not control orders.

## Start the source edition

Install Docker with Compose v2, extract the project, open a terminal in the directory containing docker-compose.yml and run

```sh
docker compose up --build
```

Open **http://localhost:3000**. The first build requires internet access. Wait for the first quote and approximately 20–60 seconds for all histories to load. Compose binds the site to loopback, keeps the database in the ledger volume and restarts the process after interruption. Use Ctrl+C to stop or add -d for background operation. Use `docker compose down` to stop a detached deployment. Removing the volume destroys the ledger.

Windows users can run the same command in PowerShell with Docker Desktop using Linux containers and WSL2. For source development use Ubuntu under WSL2, keep the files in the Linux filesystem and use the Linux instructions. On a Linux server keep port 3000 private and terminate TLS at a restricted reverse proxy. See the production script and security guide.

## First run

1. Leave Paper trading selected for genuine public data. No credentials are needed. If the feed cannot connect, choose Demo in the top menu to use synthetic sample data with a separate ledger. Setting NEXUS_OFFLINE=1 disables external market calls. Leave it blank to reconnect. A nonempty value, including 0, means offline.
2. Use Settings to choose $33, $100, $500, $10,000 or a custom starting balance. Reset archives the previous account after confirmation. The initial $10,000 is virtual. Choose Strategies to set entry thresholds and Risk management to edit limits. Save while paused.
3. Click Start bot. The host continues independently of browser windows. HOLD and REJECT are expected. Chart times are UTC. Market radar changes compare to Kraken's UTC daily opening price. Select an icon to change the chart. Open the chart arrow for the explorer, checks and paper ticket.
4. For a manual paper test, disable all strategies, save, start, and use Token explorer. Leave USD empty for risk sizing or specify a smaller amount. A blank limit submits a simulated market order. Positions shows pending orders and cancellation. Wait for the next eligible quote. Sell in the explorer or Positions. The generic paper broker does not enforce a specific venue’s minimum sizes. A small simulated fill can be below the real venue minimum. Inspect Trade history and Portfolio. Re-enable strategies if desired.
5. Emergency stop disarms both ledgers and the live session. It cancels pending simulated orders. It does not liquidate positions. Unlock each simulation separately. The confirmed Close all flow in Positions applies to that simulated account only. A live fill already sent may still settle. Verify the venue directly.
6. Backtesting uses the selected feed's closed bars, separate capital and a chosen configuration version. Inspect periods, comparisons and CSV trades. Short samples cannot establish profitability. For real-money support see [SECURITY.md](SECURITY.md). This release has **no verified funded trading path**.

## Multiple coins and meme coins

New Paper accounts start paused with **Bot chooses** on. Click **Start bot** to let NEXUS select up to eight simultaneous paper positions from all 76 supported Kraken USD markets, including 65 meme coins. **View scan** shows market coverage and the estimates for qualifying setups. Selecting a chart, watchlist or radar filter leaves trading scope unchanged.

If your existing account says **Custom list**, pause and click **Let bot choose** on the dashboard. Your custom list, enabled strategies and risk limits are preserved. If you see fewer than eight slots, click **Use 8 slots** while paused to set the position limit to eight. Start the bot when ready. With all strategies disabled, automatic entries remain off. To narrow the scope again, use **Strategies → Custom list** while paused, select coins individually or use a preset, then save. Existing positions retain their exit rules while the bot is running. Demo stays isolated with 18 synthetic markets.

- **Bot chooses** always uses Auto-pick. It compares similar periods in the most recent 500 completed one-minute candles. When fewer than eight matches are available, it searches up to 719 closed candles. Standard entries need at least eight non-overlapping historical outcomes. The average must clear the spread, two fees, two slippage allowances, one standard error and another 0.10 percentage points. The bot ranks the remaining estimates, applies risk limits and rechecks each proposal before a simulated fill. Automatic positions under Auto-pick use a maximum 15-minute exit horizon. The bot can choose several coins or wait in cash. In Custom list, disabling Auto-pick restores ranking by strategy score. Pause or disable all strategies to turn automatic entries off.
- **Paper trials** are optional and off by default. In Paper trading with Bot chooses, pause, select **Enable paper trials**, then **Start bot**. If fewer than eight matching periods are available, a strong momentum setup can enter at one quarter of the usual simulated size. Trials have no expected return estimate. The first historical comparison lost simulated money. A valid estimate below the entry margin always blocks a buy. To turn trials off, pause and select **Use strict mode**. The setting persists while the ledger exists. Neither action closes positions. Paused positions have no automatic exits.
- **View scan → Latest scan** groups the selected coins by the reason for their latest status. Click a group to see the individual decisions. The top control says **Pause** while the worker is running. A fresh feed can refresh the watchlist even when trading is paused.
- **Dashboard slots** show holdings first and pending buys second. **Preview** indicates a proposed entry based on current checks. **Watching** highlights a screened coin whose strategy has no qualifying entry. It has no order and reserves no funds. **Open** means there is no eligible coin for that slot. The bot can stay entirely in cash.
- **Market scanner → Kraken spot** shows quote and history coverage, candidate estimates when available and links to each decision. A high score does not guarantee a buy. Even a positive estimate can lose money. Quotes, spreads and liquidity can change before orders fill.
- **Market scanner → Global meme lab** lists the CoinGecko meme category by volume. Start the paper bot, enter a virtual USD amount and choose **Simulate** on up to ten coins, including coins outside Kraken. For isolated research without automatic spot entries, choose **Strategies → Custom list → Clear** and save before starting. Each experiment uses the next fresh CoinGecko observation and an assumed cost of at least 2% round trip. Stop and target rules use the sampled price move. Choose **Exit** for the next observation, or **Cancel** to discard the running experiment. Pausing cancels open experiments. Results stay separate from exchange-style paper trades. Missing volume, stale quotes, provider limits and site sleep can interrupt simulations. A token ID or category membership says nothing about on-chain safety, price impact or sellability.
- **Risk management** defaults to eight positions and 20% combined exposure. Bot chooses splits this cap across the slots, so each new automatic entry is capped at 2.5% of equity by default before fees. Lower allocation and risk limits always apply. Up to two positions and 6% of equity may be in meme coins, within those overall limits. Zero meme slots blocks all new meme buys. Pending buys reserve capacity. Positions awaiting sale still count.
- The [reviewed market catalog](server/meme_catalog.json) includes DOGE, FARTCOIN, TRUMP, BONK, WIF, PEPE and SHIB. Online status, depth, volume and fresh history determine actual eligibility. SUI is not classed as a meme coin. Any selected coin can qualify under ordinary strategies. Meme momentum additionally requires a meme pair, a ten-minute rise above 1%, relative volume above 2× and more than 5,000 trades in 24 hours. New accounts use a minimum score of 70 for that strategy. The replay window lacks a full day's trade count, so Meme momentum cannot fire in historical replay. The D1 model only covers DOGE.
- **Market scanner → Buy multiple coins** submits manual simulated market buys while the engine is running. Choose two or more coins and enter USD per coin or leave the field blank for risk sizing. A manual order does not require an automatic strategy signal. Every leg must pass the risk checks to queue. Actual simulated fills depend on the following quote for each coin. Check **Positions** for pending, rejected and partial orders. A close request can leave a position open if liquidity falls or a check fails.
- The new markets do not expand the real-money allowlist. Hosted execution is paper or demo only. Solana discovery remains observation only.

## Exchanges and alerts

- Open **Live trading → Order size calculator** to compare Coinbase Advanced Trade and Kraken spot using public prices. Choose a pair and enter a hypothetical balance. This action never reads your account. It uses your saved Paper risk settings, including the fee ceiling. Check the UTC timestamps and refresh the estimates as prices change. A green result covers sizing checks only.
- **Check account access** is available on a privately secured server with restricted keys. It works with live routing off and reports a timestamped balance snapshot. Start with view-only access. Follow [SECURITY.md](SECURITY.md) for exact permissions. Never put keys in a preview or send them in chat.
- The bell opens a persistent inbox. Paper and live events share an inbox. Demo has a separate inbox. The unread count includes hidden categories. **Mark all as read** includes older pages and hidden categories up to the latest alert loaded at the time you clicked. The database keeps the entries. Live and emergency categories are always enabled. The inbox receives new events after migration and does not import earlier activity.
- If a live order is unresolved, keep execution off and check your venue directly. **Live trading → Check exchange records** attempts read-only verification. This operation never resubmits the order or resumes trading. Follow the incident procedure in [SECURITY.md](SECURITY.md).

## Local development

Python 3.12 with venv, Node 24 and npm are the tested toolchain. Run `./scripts/dev.sh` to create .venv, install pinned backend packages and locked frontend dependencies, build the app and serve on loopback. This script uses the process environment. Compose reads .env automatically. Do not put secrets into .env.

For frontend hot reload, keep the API running at 127.0.0.1:3000 and run `npm run dev` in a second terminal. Use http://127.0.0.1:5173 for paper development only. Run `npm run build` again to refresh the static production build. For automated checks after setup

```sh
npx playwright install chromium
./scripts/check.sh
```

On Linux with a system browser set CHROMIUM=/usr/bin/chromium instead of downloading Chromium. The tests create isolated databases under .runtime. Install pip-audit in the shell's tooling environment to add the Python advisory check. Never point tests at a funded account or production database.

## Storage, configuration and recovery

- Default SQLite is nexus.db in source mode and /data/nexus.db in Compose. The server applies the idempotent SQL files in migrations at startup. Use exactly one process, one Uvicorn worker and one replica. Back up the whole stopped database before changing versions. Plan disk capacity for an append-only journal and monitor disk use.
- Optional PostgreSQL 17 uses the postgres profile. Supply POSTGRES_PASSWORD and a matching DATABASE_URL in the host environment using a secret manager. Use postgresql+psycopg://nexus:PASSWORD@postgres:5432/nexus with the password URL encoded. Run `docker compose --profile postgres up -d --wait postgres` then `docker compose up --build app`. Changing databases creates a separate account history. The app does not transfer balances between stores.
- PORT sets the published local port. SOLANA_RPC_URL overrides public RPC. Sufficient shared endpoint quota is not guaranteed. Leave it at the public default for keyless setup. See .env.example for available flags.
- GET /health reports worker integrity and market freshness separately. GET /docs and /openapi.json provide REST discovery. See [ARCHITECTURE.md](ARCHITECTURE.md) for protocol details and calculations.
- If markets stay empty, verify outbound HTTPS, clock sync, regional access, proxies and certificate trust. Kraken WebSocket failure falls back to REST. Rate limiting backs off. A data failure pauses execution. Wait for recovery and reconcile before restarting. DEX discovery is independent.
- If verification fails, inspect System health, Activity log and `docker compose logs app`. Preserve the journal. Do not reset accounts to conceal discrepancies. A restart always disarms trading. An inactive host cannot monitor positions, execute exits or deliver events.
- No subscription or LLM API is required. TradingView Lightweight Charts™ is used for charts, with attribution to [TradingView](https://www.tradingview.com/). Token graphics come from Web3 Icons. Fonts are Inter and JetBrains Mono.
