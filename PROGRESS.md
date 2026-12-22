# Implementation log
Initialized a fresh repository under /workspace/nexus. Debian 13, Python 3.12, Node 24, Docker 29, Chromium. No reference video present. Reviewed Kraken public OHLC, ticker, WebSocket ticker, rate limits, DEX Screener profiles and Solana RPC references. Public REST samples returned data. See ARCHITECTURE.md for planned sequence.

## First integrated build
Resolved the supplied X recording, reviewed frames at 0–20s and the detailed 7.5s composition. Implemented an original curved animated token network with a two-eyed sphere and an account strip. Added REST/WS Kraken feed, Solana profiles, decimal broker, independent signal checks and isolated replay, terminal and account pages. Confirmed 12 public quotes, historical bars, WS and 20 Solana profiles during development. First desktop screenshot saved outside repo. Continue with adverse-condition tests, live-feed paper cycle, deployment and limitations report.

## Release checkpoint

- Paper workflow, animated responsive UI, six quantitative proposals, risk gate, persistent fills, authorization surfaces for Kraken and Coinbase, browser and backend tests, PostgreSQL smoke test and installation guides are in place.
- Verified 33 Python tests and three Playwright tests. Real public Kraken SOL pricing powered an isolated paper round trip. No account credentials were used. Preview runs on 3000 with real trading disabled.
- The later user preference is automatic execution after a single bounded real-account authorization. Keep live credentials off this workspace. Both providers remain experimental. Never bypass the manual review, per-session confirmation, emergency lock or unknown-order block.
- Next session should read REPORT.md, SECURITY.md and ARCHITECTURE.md. Prioritize independent private endpoint verification in a user-controlled test environment, reconciliation tooling, durable alerts and long-running reliability before considering funded use. No paid or real transaction was authorized for testing.

## Account access, sizing and recovery

- Added a public Coinbase and Kraken order size calculator for USD spot markets. The latest SOL/USD check at a hypothetical $33 and 4% allocation showed a $1.32 cap and estimated minimums of $1.03 on Coinbase and $2.90 on Kraken. Prices change. The shared sizing logic guards live entries against insufficient exit depth or value at a modeled stop. Generic paper orders remain independent of venue minimums.
- Added a read-only account check with secure session and origin checks. It runs with live routing disabled. Do not put credentials on this preview. Reconciliation now records pre-dispatch funds, checks identity and final receipts, and supports history lookup after a lost acknowledgement. Inconclusive evidence blocks new sessions. Recovery never resubmits, adopts assets or starts a session.
- Added indexed notifications in migration 003, persistent unread status, cursor-based acknowledgements and alerts for emergency and live events. The live avatar uses the selected session decision and order status.
- PyJWT upgraded from 2.13.0 to 2.15.1 after an advisory scan. Verified 60 backend tests, seven Chromium workflows, strict production build, npm production audit and pip-audit. The Docker build used a temporary cloud CA secret. SQLite and temporary isolated PostgreSQL 17 passed restart checks. A separate paper buy and sell with public Kraken SOL quotes reconciled, left zero open holdings and recorded the expected alert sequence. No funded orders, private exchange calls or paid services were used.
- Next work includes venue-specific paper sizing and fee schedules, long-running interruption tests and independent verification of private response formats and account restrictions on a privately controlled host. Review SECURITY.md before any account access. The live code is experimental and remains off.

## Windows package and model evaluation

- Built a self-contained x64 Windows ZIP with a loopback-only launcher, temporary login, isolated local ledger and browser signing for the optional read-only Kraken viewer. The preview and desktop builds have no funded trading access. A disclosed credential must be revoked and must never be reused.
- Trained K1, K2 and D1 on subsets of 2,193,824 one-minute Kraken bars from six pairs. Model lab and Backtesting expose the frozen research filters. See research/README.md and REPORT.md for validation windows, costs and results. The DOGE test lost 0.1655% with five filtered entries. No reliable evidence of positive returns. No automated retraining or order promotion.
- The strict production build, 68 Python tests, nine Chromium tests, npm production audit and Windows dependency audit passed. Checked the 1,199-entry Windows ZIP for integrity. Under Wine the packaged NEXUS.cmd started the embedded runtime, served the local site, verified login, SQLite and the trading lock and loaded all three models. Native Windows, the default browser handoff and a real account remain untested.
- Next steps include an independent later time period for model evaluation, a native Windows test, signed distribution and independent review before any private deployment. Keep secrets and account data out of source archives.

## Render packaging

- Added a free single-service Docker Blueprint, dynamic port handling, a hosted password requirement, secure cookies, HTTPS origin checks, a sign-in form and enforced paper-only operation. GET and HEAD on /health report worker availability independently from quote freshness.
- Validated render.yaml against the official schema. Verified a local Docker build using a build-time cloud CA mount, with the default command serving on PORT=10000. Local Chromium passed a login, secure cookie, WebSocket message, model report and logout check over a temporary HTTPS proxy. The full suite reports 71 Python and nine browser tests. No public deployment is implied by these local checks.
- The existing Render service uses the main branch. Check GitHub app installation scope before publication. Verify Render's deployment status, HTTPS login page, health and market feed after the first push. Never include hosted configuration values in Git.

## Render release verification

- Published the reviewed source snapshot to main at d0a096f. Render reported this deployment live on the existing free Docker service. Verified HTTP 200 for the homepage, four compiled assets and GET and HEAD /health. Both worker health and market freshness were true at the check. The portfolio and research endpoints rejected unsigned requests with HTTP 401.
- Desktop and mobile Chromium checks found the sign-in form at 1320 and 375 pixels without overflow. Reran the production build, 71 server tests, nine Chromium workflows and npm production audit successfully. The authenticated production session remains untested. The operator can retrieve NEXUS_PASSWORD in the service's Environment panel. Never share the password or exchange keys.
- The hosted service is simulation only. Monitor data availability separately from uptime. Free storage remains ephemeral, so preserve any needed results before restarting or redeploying.

## Multi-coin and meme simulation

- Expanded Kraken and Demo to 18 USD pairs. Verified AssetPairs, Ticker and candle history for all 18. Added automatic coin selection, seven meme markets, scanner baskets, nested position and capital limits, reservations and micro-price display.
- 80 backend and ten Chromium tests passed, including simultaneous automatic SOL, PEPE and SHIB entries, manual baskets, exit monitoring, duplicate prevention, adverse liquidity, risk limits and restart. Production build and npm production audit passed. Independent paper test on public quotes completed four buys and four exits in a temporary account. See REPORT.md for an earlier incomplete exit. Real routing was never activated.
- Verify the public build, health and fresh quotes after deploying. The authenticated remote account and native Windows are outside this test run.
- Release 78d07df went live on Render. Verified the deployed asset names, sign-in screen, fresh market health and 401 responses for unauthenticated account and research requests. Restored the local preview's system CA and standard Cloud proxy settings. Observed 18 live quotes, switched the radar to PEPE and inspected the automatic coin picker. Verified the updated Windows ZIP contents and integrity. Native Windows and the authenticated Render session were not tested.

## 2026-12-22 · Auto-pick, expanded paper markets and global meme experiments

- Matched 65 meme identities across CoinGecko and Kraken USD spot pairs. The paper scanner received 76 books and candle histories in an isolated test. The new product and candle workers refresh active listings and confirmed bars. Demo keeps its original 18 assets and existing saved selections remain unchanged.
- Auto-pick filters strategy proposals using up to 20 similar historical returns with non-overlapping outcome windows. It subtracts costs and a sample uncertainty deduction and requires more than 0.10 percentage points of remaining return. Paper-only ranking never promotes assets into funded sessions. The independent broker still reserves simultaneous orders and enforces risk caps.
- Manually tested a paper FARTCOIN, AVAX and BTC round trip with authentic Kraken data, including six fills, fees and reconciliation. Separately started and closed an APEPE price experiment on two later CoinGecko observations. The global lab made no changes to trading balances. No positive return prediction has been validated.
- The production build, 90 backend cases, 11 Chromium workflows and npm production audit passed on the first full run. A later repeat caught a test teardown race in a mocked account response. Moved fixture loading before route installation. Checked the fresh-data scanner, token icons, global lab and a 375px dashboard in Chromium. See the release entry below for the final rerun.
- Open limits include the public API quotas, possible incomplete category listings, reviewed catalog additions, separate non-executable reference simulations, Free instance sleep and ledger loss, and untested native Windows. Preserve existing account selections during upgrades. Review README, ARCHITECTURE and REPORT before continuing. Run the release suite and verify the deployed asset hashes, login protection and health after publishing. Do not run funded trades.
- Final rerun after the fixture change passed the build, all 90 Python tests, 11 Chromium tests and production npm audit. The Windows zip integrity check passed for 1,232 files including the reviewed catalog. No native Windows runtime test.
- Published d76bb34 to GitHub main. Render reported the deployment live. The four deployed script and stylesheet files matched the tested build byte for byte. Verified the released UI contains Auto-pick and Global meme lab, the public health response reported fresh market data, and account, model and meme queries returned 401 without login. Confirmed the password screen at 1360px and 375px in Chromium. Did not sign in to or trade on the hosted account. The refreshed Cloud preview also received 76 prices.

## 2026-12-22 · Bot chooses

- New paper accounts default to automatic selection across all supported Kraken USD markets. Existing lists stay intact. Dashboard action choose uses current server settings while paused and does not start the engine. See Strategies for Bot chooses and Custom list. Live preparation excludes both simulation selectors.
- Added dashboard coverage, pending choices, a scanner link and selection diagnostics. The current chart never restricts automatic entries. Proposals that could not reserve risk capacity are reconsidered on later quotes. Canceled orders remain canceled.
- Verified 94 Python tests, 11 Chromium flows, strict frontend production build and npm production audit. Added controlled cases covering selection outside a saved list, highest net estimate, freed slots, emergency stop, restart, disabled strategies, zero meme slots and older accounts. Fresh temporary paper account in Chromium received 76 genuine Kraken quotes. Verified one-click start, automatic analysis, mobile widths down to 360px and pause. No entry qualified during the test. Rebuilt and checked the Windows ZIP, without a native Windows run.
- Publication checks pending. No hosted login, private exchange access, funded trade or validated return estimate.
