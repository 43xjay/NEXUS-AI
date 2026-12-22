# NEXUS AI implementation report

**Release status — functional paper build with experimental real-money adapters. Full production acceptance remains open.** No funded account was connected, no live session authorized and no real transaction or subscription created.

## Windows and training update

The Windows x64 package bundles the website, Python 3.14.11, a loopback launcher, an optional read-only Kraken account viewer and three research models. This edition explicitly disables real-money routing. No personal account was connected. The hosted preview does not accept credentials. Public data and signed private fixtures were tested separately.

The input data consisted of 2,193,824 unique one-minute bars across BTC, ETH, SOL, XRP, ADA and DOGE from Kraken's first three quarterly 2026 archives. Each market was simulated separately from $10,000. All models used the same costs, fixed hyperparameters and default rules. July through September results were reviewed for K1 before the second training round, so the shared test window is not a fresh independent trial for the expanded version.

| Model | Training examples | Original entries | Filtered entries | July–September results after modeled costs |
| --- | ---: | ---: | ---: | --- |
| K1 | 4,742 | 159 | 9 | BTC −0.0106%, ETH +0.0698%, SOL −0.2604% |
| K2 | 6,997 | 312 | 4 | BTC −0.0624%, ETH +0.0537%, XRP +0.0094%, no SOL or ADA trades |
| D1 | 216 | 28 | 5 | DOGE −0.1655%, compared with −0.7901% using the original rules |

Most of the loss reduction came from skipping entries. These samples are too small to establish positive expectancy. The models remain advisory and can only affect simulations in the lab. DOGE is the only supported meme asset in this study. Solana profiles remain discovery only. No continuous self-training process is running.

## Delivered

- Original desktop and mobile terminal based on the supplied [21-second X reference](https://x.com/0xfrantmex/status/2135154030791782491/video/1). White floating avatar with blinking eyes, animated curved network, market-linked decisions, opening balance strip, chart, token radar, signals and event log. The recording identifies its run as paper. Its profit curve was not copied.
- React, TypeScript and Vite frontend, FastAPI worker and REST/WebSocket service, SQLite and optional PostgreSQL migrations, Docker deployment, startup scripts, security and API documentation. Dashboard and 13 additional navigation destinations.
- 76 Kraken USD markets including 65 matched meme coins, closed-bar features, six deterministic strategies, safety and risk gates, simulated market and limit orders, delay, slippage, partial fills, cost basis, equity and event history. Demo samples and real-data paper mode have different accounts. Solana profiles are research only.
- Replay with configurable capital, time splits, fixed-parameter walk-forward windows, comparative metrics and CSV export. Manual configuration versions and rollback. Persistent local inbox with per-mode read state, category filters and an unread badge. Live and emergency alerts stay enabled.
- Separate, disabled Coinbase Advanced Trade and Kraken spot code paths for explicit session authorization, venue constraints, previews, fill-or-kill orders and reconciliation. One venue, one pair and one time-limited authorization at a time. Public minimum-size comparison, read-only account checks and operator-initiated recovery for lost acknowledgements. See SECURITY.md.

## Multi-coin simulation update

Automatic entry selection and manual baskets support several coins per quote cycle. The broker reserves cash, exposure and position slots across pending buys and enforces nested meme limits. The live venue allowlist is unchanged. The dedicated strategy checks spot trading activity. The frozen research models only cover their original instruments.

A public Kraken test queued four simulated buys. Three exits filled and one position remained on the first run. The run did not retain enough evidence to identify that exit's cause. A repeat with detailed order logging bought PENGU, PEPE, BTC and ETH with $1 per coin, recorded all eight simulated fills, reconciled cash and left zero positions. Cash changed from $10,000 to $9,999.966375 after costs. A separate automated test removed depth for one leg and verified that it failed independently. No real funds were used.

## Auto-pick and global meme simulations

This release matched 65 meme identities from the CoinGecko category to online Kraken USD spot markets. The scanner received all 76 quotes and candle histories on an isolated server. A manual $1-per-coin simulation opened FARTCOIN, AVAX and BTC, closed all three and reconciled the account with $9,999.969846 remaining from $10,000. Those trades tested execution. They were not Auto-pick selections. In a separate experiment two genuine APEPE reference updates were flat, so a $33 simulation returned −$0.66 after the assumed 2% cost. That experiment left the trading ledger unchanged.

Automated tests use controlled historical sequences to verify simultaneous selections, a stronger net estimate beating a higher score, negative estimates, missing observations, loss of evidence before a fill, cancellation and reconciliation. No profitable live-market Auto-pick trade was verified. Further out-of-sample testing is needed. Public CoinGecko access can throttle. The global lab cannot estimate executable liquidity. The selected Kraken universe requires a reviewed catalog refresh for new members. No subscriptions or funded trades were activated.

## Bot chooses

A new paper account can start with one click and automatically compare all supported markets. Existing users can choose the same scope from the dashboard without clearing a saved custom list. A controlled test with a BTC-only list and a single position slot switched to Bot chooses and selected TRUMP based on the larger cost-adjusted estimate. Another test canceled that reservation and confirmed the next eligible coin received the available slot. These controlled data demonstrate selection and accounting behavior. Future returns remain unknown.

## Eight automatic picks

Bot chooses now reserves up to eight simultaneous paper positions. New accounts use a 20% total exposure cap, with at most 2.5% per automatic pick before fees and two meme slots by default. Existing saved limits remain intact. While paused, Use 8 slots changes the slot count and keeps the other limits. Watching indicates a screened coin with no order.

In a controlled simulation the eight highest-ranked qualifying candidates filled, a ninth was blocked and the account reconciled after restart. A separate test exercised eight meme positions with explicitly adjusted limits. In an isolated browser test with genuine Kraken data, 76 markets received quotes and histories. Eight coins appeared under Watching. No entry qualified during that run. Live trading remains restricted to one authorized pair.

## Entry diagnosis and optional paper trials

The earlier comparison often found too few similar periods. The standard search now widens from 500 to 719 completed one-minute bars only when needed. A controlled extended-history test verified an additional qualifying standard buy, a later fill and account reconciliation. A separate test verified that negative estimates remain blocked. Paper trials are off by default. The added option tests strong momentum when no historical estimate is available. It uses quarter-sized simulated orders while retaining broker limits. Live preparation explicitly clears this option.

We compared both settings on 76 independent Kraken USD replays using one virtual $10,000 account per market and 719 settled one-minute bars per account on 22 December 2026 UTC. The simulator used a modeled 0.08% spread, size based on prior volume and the standard fee and slippage model. Strict mode gave zero entries. Enabling trials gave 14 entries in 13 markets and 25 sale fills including partial exits. The combined realized result after costs was a **loss of $5.26**. These sums describe independent single-market tests. They do not model a shared eight-slot portfolio. This period informed development and provides no independent validation of returns. More frequent entries can increase losses.

An isolated browser test with current public data verified trial controls, 76 complete market histories, live scan groups, eight watched coins, responsive layout, pause and return to strict mode. During that snapshot 60 markets failed mandatory checks and the other 16 had no strategy signal. No order qualified. The operator's hosted account was not used.

## Verified here

| Check | Evidence |
| --- | --- |
| Build | Strict TypeScript and Vite production build passed. Nonfatal bundler warnings about Lucide client directives. |
| Python | 105 unittest cases passed, including an autonomous breakout, independent rejections, fees, partial fills, cancellation, stale and duplicate data, crash exit, database outage, restart, reconciliation, auth, socket updates, replay, public minimum calculations, isolated request signing, read-only permissions, interrupted orders, receipt mismatch, notification races and live control fixtures. FastAPI TestClient produced a deprecation warning for its httpx integration. |
| Browser | Fourteen Playwright flows passed on Chromium. Covered automatic selection, demo switching, chart selection, delayed candle history, responsive widths 360–1440, settings, invalid sizing, simulated buy and sell, history, emergency stop, replay, search, watchlist, locked venues, shared market selection, alert persistence and simulated private account, order verification and live avatar states. Also verified the browser signing path against independent test signatures, disconnect behavior and model selection. Separate navigation sweep reached 14 destinations without page errors. |
| Public feeds | Observed Kraken REST quotes, one-minute candles, WebSocket ticker traffic, DEX Screener profiles and Coinbase public SOL-USD product and book responses. Data availability and latency vary. SPL evidence was not verified for every token. |
| Public size comparison | With a hypothetical $33 and a 4% cap, the proposed maximum was $1.32. At the captured SOL/USD quotes of $57.56 on Kraken and $57.54 on Coinbase, modeled minimum buy costs were $2.90 and $1.03 respectively. These estimates include rounding, a 0.5% fee ceiling, 0.2% slippage and a modeled sale at a 1.5% stop. Prices change and actual fees and eligibility remain unknown. |
| Paper round trip | A separate $100 account used genuine Kraken SOL quotes and a manual $1 simulated buy followed by a sell. Both were recorded after later quotes. Final cash $99.9911695351, simulated fees $0.0079826397. Emergency stop then locked the account. A second isolated run on the release build finished with $99.9918619533. The latest run finished with $99.9915162546 and $0.0079840321 simulated fees. Both fills reconciled, the inbox recorded both trades and emergency stop, and the live journal was empty. The generic paper broker allows sub-minimum sizes. This test verifies the simulated ledger only. |
| Deployment | Docker Compose syntax validated. Container built, served health and received quotes using a temporary build and runtime CA mount for the cloud proxy. First bare build hit proxy certificate errors. Corrected non-root source ownership. The latest container passed SQLite startup and restart checks. A temporary network-isolated PostgreSQL 17 database passed migration, snapshot write, inbox creation, acknowledgement and restart checks. The Windows binary runtime started under Wine with an isolated database and verified local HTTP login and trading lock. Browser checks used Linux Chromium. Native Windows, the default browser association, a real Kraken account and long-running operation remain unverified. |
| Security | The first pip-audit scan flagged 15 advisories for PyJWT 2.13.0. After pinning 2.15.1, pip-audit on requirements.txt and npm audit --omit=dev reported no known vulnerabilities at test time. Signing tests used short-lived local test keys with a mock transport. No penetration test or exchange certification was performed. |

## Dependencies and costs

No paid AI, blockchain subscription or exchange key is needed for demo, public feeds, paper trading or replay. Public access can be restricted and quotas may change. No billable service was purchased. Compute, network and storage costs depend on the host. Funded trading incurs venue-specific fees, spread, slippage and potential capital loss. No actual live cost was measured. Real sessions require separately supplied venue credentials, private HTTPS infrastructure, a strong operator password, explicit budgets and account authorization.

## Remaining work and limitations

1. Private venue validation and fills remain untested. The fixture suite does not establish that a specific account, region or product accepts these instructions. No exchange sandbox certification. Spot orders only. Review rate limits, fee currency, rounding and order support with the venue. Host-monitored exits can fail. Expiry or shutdown can leave holdings. Uncertain orders block sessions. Operator checks can verify a final receipt from venue history. Missing or inconsistent evidence requires manual investigation. The preview has no account access and no order permissions. Do not entrust funds to this build without independent review.
2. No Solana swaps, wallet signing, DEX network-fee simulation or complete scam detection. Mint and concentration checks depend on RPC responses. Unknown critical evidence prevents DEX entries. No Jupiter, Birdeye, CoinGecko, social feeds or advanced wallet clustering.
3. The agent uses rules and measured indicators. No external language model, self-modifying code, automatic optimization, regime-specific promotion, Telegram, email or Discord. No evidence of positive expectancy. Interactive replay is constrained by the latest Kraken window and proxy liquidity. There is no full historical order book or survivorship correction.
4. Single operator and process. No replicated workers, Redis, TimescaleDB, multiuser role management, independently supervised risk daemon or unattended recovery of unresolved live orders. Simulation history is journal based. The UI displays recent entries, and some analysis is limited to the latest 500 fills. Journal retention and backups are operational responsibilities.
5. The visual composition is an original adaptation of the portrait video. The interface uses an SVG network and separate scanner rather than reproducing the video's coin race, vault physics and mechanical arms exactly. Accessibility, sustained performance and all adverse exchange scenarios have not been independently validated.
