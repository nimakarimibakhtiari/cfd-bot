# CFD bot

A trend-following bot for a **demo** CFD account, plus a connector that lets Claude see its signals, search X through Grok, and read what hedge funds, US politicians and big futures traders report.

**It has no real-money mode.** It has losing years, and nothing here guarantees a profit. Most retail CFD accounts lose money.

## How it has done

Simulated with the same code that runs the bot, after estimated spreads, slippage and contract rolls, with all position limits on.

| Period | Return a year | Worst fall | Months up | Trades won |
|---|---|---|---|---|
| 1980–1999 | 8.1% | -15% | 62% | 27% |
| 2000–2020 (design period) | 6.8% | -13% | 64% | 24% |
| 2021–Mar 2024 | 8.6% | -11% | 62% | 20% |
| **Apr 2024–Jun 2026** (second data source, 20 markets) | **0.4%** | **-14%** | 56% | |

- **The newest period is much weaker than the rest.** SG Trend, a hedge fund index, made 1.2% a year over the same months, and S&P 500 futures 17%.
- The second source also gives lower numbers for earlier years: 6.0% for 2012–2020 and 3.8% for 2021–Mar 2024.
- 23 of the 25 years from 2000 to March 2024 were up. The worst was 2018, at -7.1%.
- It wins about 1 trade in 4. The average win is about 10 times the average loss.
- If the future edge is half the past one, there is about a 1 in 3 chance of a losing year, and about a 1 in 7 chance of hitting the 15% halt within three years.

### Against hedge funds

Compared with the SG Trend index, which tracks large trend-following hedge funds. The bot's row joins the two data sources in April 2024.

| | Bot, simulated | SG Trend, as published | SG Trend, without interest on cash |
|---|---|---|---|
| 2000–Jun 2026, a year | 6.4% | 5.7% | 3.7% |
| Worst fall | -14% | -23% | -30% |
| 2021–Jun 2026, a year | 5.2% | 8.2% | 4.7% |

This flatters the bot. The index is what real funds earned after fees. The bot's figures are a simulation, and it was designed on 2000–2020.

### Risk level

`risk_level` scales every position. It does not make the bot smarter: gains and losses grow together.

| `risk_level` | 2000–Jun 2026, a year | Worst fall | Chance of a 25% fall within 3 years* | Chance of hitting the 15% halt within 3 years* |
|---|---|---|---|---|
| 1.0 (default) | 6.4% | -14% | 1% | 15% |
| 1.25 | 8.0% | -17% | 3% | 32% |
| 1.5 (maximum) | 9.6% | -20% | 8% | 50% |

*Assuming half the past edge. Returns ignore the halt, which would have closed everything in September 2008 at levels 1.25 and 1.5.

### What the strategy is

Trend trades in 30 markets, plus a steady 15% holding in the S&P 500. Changes smaller than 1% of the account are skipped, which cuts trading from about 10 orders a day to under 2.

**Carry filter (new in 1.4).** Carry is what a market pays you to hold it, read from the price gap between neighbouring futures contracts. When carry points against a trade, the trade is halved. This raised return per unit of risk in 1980–1999, 2000–2010, 2011–2020 and 2021–Mar 2024, and at every setting tried. It lowered it in Apr 2024–Jun 2026 (0.4% a year with the filter, 1.9% without), which is too short a period to outweigh the other 44 years but is worth watching.

### Tried and left out

| Idea | What happened |
|---|---|
| Copying big futures speculators (CFTC) | Lost money in all four periods from 1988 to 2024 |
| Betting against them | Better in older data, slightly worse in the newest |
| Carry as a signal of its own | No better than using it as a filter |
| 54 markets instead of 30 | Smaller falls but no better return per unit of risk, because the exposure limit spreads thinner |
| Trend speed that follows volatility, trend that fades at extremes, trend direction only | Mixed: better in some periods, worse in others |
| Ranking commodities by carry, relative momentum | Small or no gain |
| Trading less often (wider bands) | Better on familiar years, worse on 1980–1991 |
| Mixed core of shares, bonds and gold | No clear gain over the S&P 500 alone |
| Faster trend, 2-year trend, less size in wild markets | No clear gain |
| Stock picking on value, quality, growth and momentum | 3.8% a year after fees in 2021–2026, against 9.7% for the S&P 500 |
| Copying US politicians after disclosure | No statistically reliable edge, 2014–2018 |
| Cutting size on bad news | No reliable gain |
| Machine learning | Best in design, lost money afterwards |
| 32 more changes on top of 1.4: other signals, speeds, weights, filters, 54 markets, caps on dollar bets, a VIX futures trade, calendar effects | None passed the rule set in advance |

**Settings do not matter much.** 120 versions with every setting scrambled at once gave a Sharpe ratio (return per unit of risk) between 0.90 and 1.14 over 1980–Mar 2024, typically 1.02. This means the result is not a lucky setting. It does not mean the future will match the past.

**One idea to watch.** Holding government bonds for the last five trading days of each month helped in 2000–2020 and Apr 2024–Jun 2026, but not in 1980–1999 or 2021–Mar 2024. It is not in the bot.

**Replay of the real daily job.** 3,033 weekdays from July 2014 to June 2026, using real contract prices for 20 markets, ran with no errors and no halts, including the Covid crash and the month oil went negative. Its daily results matched the backtest closely (correlation 0.98–0.99).

| | Replay, a year | Backtest, a year |
|---|---|---|
| Jul 2014–Jun 2017 | 2.7% | 3.6% |
| Jul 2017–Jun 2020 | 3.3% | 3.9% |
| Jul 2020–Jun 2023 | 6.0% | 4.4% |
| Jul 2023–Jun 2026 | 4.1% | 2.9% |

This is the closest thing to a live result so far: about 4% a year, with a worst fall of 14%.

## What to expect from paper trading

Simulated from 1980–Mar 2024 results.

| After | Normal range if the edge is as good as the past | Chance of being down | If there is no edge at all |
|---|---|---|---|
| 3 months | -4% to +8% | 29% | -6% to +6% |
| 6 months | -5% to +12% | 23% | -8% to +8% |
| 12 months | -5% to +20% | 16% | -12% to +12% |
| 24 months | -3% to +35% | 9% | -16% to +17% |

The ranges overlap a lot, so a few good or bad months prove nothing. A loss of more than 5% after 12 months, or more than 3% after 24, is a reason to doubt the bot.

## Set up

Needs Python 3.11 or newer.

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
python -m pytest
```

On Windows, in PowerShell:

```powershell
py -3 -m venv .venv
.venv\Scripts\python -m pip install -e ".[dev]"
copy .env.example .env
.venv\Scripts\cfdbot update
.venv\Scripts\cfdbot run
.venv\Scripts\cfdbot status
```

Fill in `.env` for the parts you use. Never commit it or paste keys into a chat.

| Setting | Used for | Where to get it |
|---|---|---|
| `XAI_API_KEY` | News and trader posts from X | console.x.ai (paid by use) |
| `PERPLEXITY_API_KEY` | Research questions (`web_research`) | Perplexity's API settings (paid by use, separate from a Perplexity subscription) |
| `SEC_CONTACT` | Fund filings | Your own email address. The SEC asks callers to identify themselves |
| `IG_DEMO_*` | Prices and demo trading | IG: My Account > Settings > API keys, on the demo account |

## Run it

1. **Paper first. No broker or keys needed.** `cfdbot update` downloads free daily prices from Yahoo for 28 of the 30 markets (not the German and UK government bonds), plus carry for 24 of them, then `cfdbot run` trades a pretend £10,000 account.
   Yahoo's joined-up commodity prices jump at every contract change, so the bot follows one contract at a time and joins them properly when it moves to the next (new in 1.5). At the start it only has the current contract's history. In a check of 685 dates from 2014 to 2026, that pointed the wrong way 7% of the time against 15% for joined-up prices. Trading on joined-up prices would have cut return per unit of risk in all four test periods, for example from 1.07 to 0.87 in 1980–1999. Simulated on single contracts for 2012–2026, the bot made 4.1% a year against 4.6% on fully joined ones.
   **Missed days are fine.** In simulation, running it on only one weekday in five, or taking three weeks off every year, made no clear difference. Positions stay as they are in between, but the loss limits are only checked when it runs.
2. **IG demo prices.** Fill in `price_epic`, `contracts` and `gbp_per_point` for each market in `config.toml`:
   ```toml
   [markets.GOLD]
   class = "metal"
   price_epic = "..."      # undated market, used for price history: cfdbot find "gold"
   contracts = [           # dated contracts to trade, in date order
     {epic = "...", expiry = "MAR-27", expiry_date = "2027-03-19"},
     {epic = "...", expiry = "JUN-27", expiry_date = "2027-06-18"},
   ]
   gbp_per_point = 1.0     # pounds gained when IG's quoted price rises by 1, for 1 contract
   ```
   Run `cfdbot check` and compare with the deal ticket on IG's site. A wrong `gbp_per_point` means wrong position sizes. Then run `cfdbot backfill`. IG allows 10,000 price points a week, so 30 markets take two weekly runs.
   With your own data instead: `cfdbot import prices.csv` (a date column, then one column per market name).
3. **IG demo.** Set `mode = "ig-demo"` and run `cfdbot run`.
4. **Every weekday**, after the US close:
   ```cron
   CRON_TZ=Europe/London
   30 22 * * 1-5  cd /path/to/cfd-bot && .venv/bin/cfdbot update && .venv/bin/cfdbot run
   ```

`cfdbot signals`, `status` and `report` show what it is doing.

### Jobs only you can do
- **Adding new contracts.** The bot moves to the next listed contract 5 days before expiry. When the last one is within 14 days, `cfdbot status` shows it under `add_next_contract`. With nothing to move to, it closes the position.
- **Restarting after a halt.** Find out why it stopped, then run `cfdbot resume`.
- **Checking the account is big enough.** Positions below IG's minimum size are skipped. In simulation the bot coped when the smallest trade was up to 5% of the account (12 markets held, 5.1% a year). At 10% it held 4 markets and made 2.9%. At 20% it barely worked. So if IG's smallest trade in a market is worth £1,000, you would want about £20,000.

## Connect it to Claude

In the Claude desktop app's MCP settings file:

```json
{"mcpServers": {"cfd-bot": {"command": "/path/to/cfd-bot/.venv/bin/cfdbot-mcp"}}}
```

On Windows the command is `C:\\path\\to\\cfd-bot\\.venv\\Scripts\\cfdbot-mcp.exe` (double every backslash).

| Tool | What it does |
|---|---|
| `bot_status`, `todays_signals` | Account, positions, what the strategy wants and why |
| `market_news` | Grok searches X for market news and logs it for later scoring |
| `log_news` | Records news Claude read on X itself, with no Grok key |
| `web_research` | Asks Perplexity a question and returns the answer with its sources (needs `PERPLEXITY_API_KEY`) |
| `update_prices` | Downloads free prices for the pretend account |
| `trader_posts` | What named X accounts say they are trading |
| `fund_moves` | What Berkshire, Bridgewater, Citadel and others bought and sold last quarter |
| `politician_trades` | US House members' disclosed trades |
| `speculator_positions` | How crowded a futures market is |
| `run_paper_day`, `halt_trading` | Run the pretend account, or stop the bot |

The connector cannot place broker orders, loosen a limit or restart a halted bot.

News readings made by hand or by Claude are kept in `news_log/`. Load one with `cfdbot log-news news_log/2026-12-22.json`.

## Safety limits

Set in `config.toml` and applied after the strategy, whatever it wants:
- Total positions: at most 1.5 times the account. One market: at most 35%.
- Down 3% in a day: positions can only shrink.
- Down 15% from the peak: close everything and halt until you restart it.
- Old, missing or odd prices: that market is left alone.
- A rejected or unconfirmed order: halt.
- Every IG position carries an emergency stop about 8 normal days' movement away. It is not guaranteed, so a gap can jump past it.

## Rebuild the results

```bash
git clone --depth 1 https://github.com/robcarver17/pysystemtrade.git
python research/calibrate.py pysystemtrade/data/futures

git clone --depth 1 https://github.com/AJYS-Arc/futures_trend_following.git
pip install pyarrow
python research/fresh_exam.py futures_trend_following
```

## Not proven yet

The IG, xAI and Perplexity connections were tested against stand-ins, not the real services, because they need keys. The House download was run for real, and the SEC and CFTC formats were checked against live replies (all 15 fund IDs and all 10 CFTC markets). The price download, strategy and risk limits were run on live Yahoo prices on 22 December 2026 and worked for 28 of 28 markets. The positions they chose are in `forward/`, dated, so they can be scored later. Try the ones that need keys by hand first.

Scion (Burry) last filed for September 2025 and Pershing Square (Ackman) for March 2026 under these IDs. `fund_moves` says so when a fund has gone quiet.
