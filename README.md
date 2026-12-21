# CFD bot

A trend-following bot for a **demo** CFD account, plus a connector that lets Claude see its signals, search X through Grok, and read what hedge funds, US politicians and big futures traders report.

**It has no real-money mode.** It has losing years, and nothing here guarantees a profit. Most retail CFD accounts lose money.

## How it has done

Simulated with the same code that runs the bot, after estimated spreads, slippage and contract rolls, with all position limits on.

| Period | Return a year | Worst fall | Months up | Trades won |
|---|---|---|---|---|
| 1980–1999 | 6.7% | -17% | 64% | 26% |
| 2000–2020 (design period) | 5.7% | -15% | 60% | 23% |
| 2021–Mar 2024 | 5.9% | -13% | 64% | 20% |

- 22 of the 25 years from 2000 to March 2024 were up. The worst was 2018, at -7.1%.
- It wins about 1 trade in 4. The average win is about 7 times the average loss.
- With costs doubled, 2021–Mar 2024 falls to 5.1% a year.
- **Newer data was bad.** A related version of the strategy, tested on currencies and oil only, lost about 8% a year from April 2024 to December 2026.
- The drawdown limit would have halted the bot in September 2008.

### Tried and left out

| Idea | What happened |
|---|---|
| Copying big futures speculators (CFTC) | Lost money in all four periods from 1988 to 2024 |
| Betting against them | Helped older data, hurt the newest |
| Trading less often (wider bands) | Better on familiar years, worse on 1980–1991 |
| Copying US politicians after disclosure | No statistically reliable edge, 2014–2018 |
| Cutting size on bad news | No reliable gain |
| Machine learning | Best in design, lost money afterwards |

## Set up

Needs Python 3.11 or newer.

```bash
python -m venv .venv && source .venv/bin/activate     # Windows: .venv\Scripts\activate
pip install -e ".[dev]"
cp .env.example .env
python -m pytest
```

Fill in `.env` for the parts you use. Never commit it or paste keys into a chat.

| Setting | Used for | Where to get it |
|---|---|---|
| `XAI_API_KEY` | News and trader posts from X | console.x.ai (paid by use) |
| `SEC_CONTACT` | Fund filings | Your own email address. The SEC asks callers to identify themselves |
| `IG_DEMO_*` | Prices and demo trading | IG: My Account > Settings > API keys, on the demo account |

## Run it

1. **Prices.** Fill in `epic`, `price_epic`, `expiry` and `gbp_per_point` for each market in `config.toml`:
   ```toml
   [markets.GOLD]
   class = "metal"
   epic = "..."            # dated contract to trade: cfdbot find "gold"
   price_epic = "..."      # undated market, used for price history
   expiry = "MAR-27"
   gbp_per_point = 1.0     # pounds gained when IG's quoted price rises by 1, for 1 contract
   ```
   Run `cfdbot check` and compare with the deal ticket on IG's site. A wrong `gbp_per_point` means wrong position sizes. Then run `cfdbot backfill`. IG allows 10,000 price points a week, so 30 markets take two weekly runs.
   With your own data instead: `cfdbot import prices.csv` (a date column, then one column per market name).
2. **Paper first.** `cfdbot run` uses a pretend £10,000 account.
3. **IG demo.** Set `mode = "ig-demo"` and run `cfdbot run`.
4. **Every weekday**, after the US close:
   ```cron
   CRON_TZ=Europe/London
   30 22 * * 1-5  cd /path/to/cfd-bot && .venv/bin/cfdbot update && .venv/bin/cfdbot run
   ```

`cfdbot signals`, `status` and `report` show what it is doing.

### Jobs only you can do
- **Rolling contracts.** The bot does not roll dated contracts. Before each expiry, close the old position and update `epic` and `expiry`.
- **Restarting after a halt.** Find out why it stopped, then run `cfdbot resume`.
- **Small accounts.** Many positions are only 2–5% of the account. Ones below IG's minimum size are skipped, so a small account will not match the results above.

## Connect it to Claude

In the Claude desktop app's MCP settings file:

```json
{"mcpServers": {"cfd-bot": {"command": "/path/to/cfd-bot/.venv/bin/cfdbot-mcp"}}}
```

| Tool | What it does |
|---|---|
| `bot_status`, `todays_signals` | Account, positions, what the strategy wants and why |
| `market_news` | Grok searches X for market news and logs it for later scoring |
| `trader_posts` | What named X accounts say they are trading |
| `fund_moves` | What Berkshire, Bridgewater, Citadel and others bought and sold last quarter |
| `politician_trades` | US House members' disclosed trades |
| `speculator_positions` | How crowded a futures market is |
| `run_paper_day`, `halt_trading` | Run the pretend account, or stop the bot |

The connector cannot place broker orders, loosen a limit or restart a halted bot.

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
```

## Not proven yet

The IG, xAI, SEC, CFTC and House connections were tested against stand-ins, not the real services. Try each one by hand first.
