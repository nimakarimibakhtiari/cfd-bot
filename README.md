# CFD bot

Three methods, plus a connector that lets Claude see their signals, search X through Grok, and read what hedge funds, US politicians and big futures traders report.

- **Trend bot:** holds 34 markets for weeks. Pretend money and IG demo only.
- **Same-day method:** trades the Nasdaq 100 and is always out before the US close. It can run on a prop firm's test or funded account (MetaTrader 5), on Capital.com, or in NinjaTrader.
- **ISA method:** the S&P 500 and gold in a Trading 212 Stocks ISA, sized so each carries equal risk.

**All of them have losing years, and nothing here guarantees a profit.** Most retail CFD accounts lose money, and most people who buy prop-firm tests never get paid.

## The ISA bot (new in 2.2, better in 2.3)

Holds Vanguard S&P 500 (VUAG) and iShares Physical Gold (SGLN) in a Trading 212 Stocks ISA. The calmer of the two gets the bigger share, so that each carries equal risk: usually about half each, never more than three quarters. Once a month, and whenever new money arrives, it sets the shares again. An ISA bans CFDs, borrowing and betting on falls, so the other methods here cannot run in one.

**It does not make 10% a month, and nothing tested does.** In pounds, after fees, January 2005 to December 2026:

| | Average month | Months down | Worst fall | £300 after two years: worst, middle, best |
|---|---|---|---|---|
| **Half S&P 500, half gold (used)** | 1.0% | 36% | -16% | £287, £380, £533 |
| S&P 500 only | 0.95% | 38% | -36% | £222, £387, £510 |
| Nasdaq only | 1.3% | 40% | -34% | £256, £423, £574 |
| 3x Nasdaq above its 200-day average | 1.6% | 38% | -57% | £181, £459, £1,168 |
| 3x Nasdaq, always held | 1.8% | 41% | -92% | £47, £571, £1,889 |

- 13 rules were tried, with the pass mark written first: earn more than the plain one with no deeper fall, in 2 of 3 periods, at normal and doubled costs. **None passed.** The other eight are in `research/isa_ideas.py`.
- **No rule averaged 10% a month over any two-year stretch.** That would turn £300 into £2,955. The best any of them did was £1,889, and the same rule also turned £300 into £47.
- Gold and US shares both did very well in these years. Expect less. The 2x and 3x funds are estimates, because most did not exist for the whole period.
- Trading 212's own Pies can hold the same two funds without a bot.

**With £100 a week added** (£300 to start, middle result, from half as good as the past to as good as the past, `research/topups.py`):

| | You put in | ISA gain | Same-day Nasdaq on your own CFD account |
|---|---|---|---|
| 1 year | £5,300 | £130 to £320 | £30 to £90 |
| 5 years | £25,400 | £3,900 to £9,500 | £1,000 to £2,400 |
| 10 years | £50,600 | £12,900 to £40,600 | £3,900 to £10,000 |

Top-ups are invested at the next weekday run, up to `use_gbp` in total. Set `use_gbp` to the most you would ever put in.

**Round 2, 1 January 2027: 12 more rules, one kept.** The pass mark was written first and included 2001 to 2004, years not used for this before.

- **Kept: equal risk instead of plain halves.** Return per unit of risk better in all 4 periods, by 0.04 to 0.19. It then passed a second exam: all 5 other ways of measuring risk (20 to 250 days) and all 5 pairs of other markets were better too. On the real funds since May 2012: 11.5% a year instead of 10.9%, worst fall 13% instead of 16%. **It is a small gain:** the middle result after five years hardly moves. It mostly helps in bad stretches.
- **Dropped:** 60/40 and 40/60, adding the Nasdaq, world shares, silver, keeping 10% in cash, leaving shares below their 200-day average, leaning towards the recent winner, capping the risk, and changing the shares only every quarter or every January.
- The table above and the top-up table are for plain halves. The model gives about 0.9 points a year more than the real funds did since 2012, so read them as slightly too good.

**Set it up.** In the Trading 212 app switch to Practice, then Settings > API (Beta) > Generate API key, and let it see the account and portfolio and place orders. Then double-click `windows\ISA 1 put in practice keys and start.cmd` and paste the two parts there. Never paste them in a chat. `ISA 2 check.cmd` shows how it is doing and never trades. `ISA 4 stop.cmd` stops it and sells nothing.

**Real money** stays locked until practice has bought both funds. Then `ISA 3 switch to real money.cmd` asks you to type the loss you accept and for the real key. Raising `use_gbp` in `config.toml` locks it again.

It looks at 10:05am UK time every weekday, so the computer has to be on, or it runs when you next log in. It uses at most `use_gbp` of your money, never touches anything else in the account, never sends an order twice after a lost answer, and stops with a message if a fund, a currency or a price looks wrong. The bot's own code was run day by day on the funds' real prices since 2012 (`research/isa_replay.py`). It has not run against the real service yet, and Trading 212 calls its API a beta.

## The funded-account plan (1 January 2027)

Two methods on one account that charges **no overnight fee**:

1. **Same-day Nasdaq:** 1.5 times the account on a normal day, always out before the US close, at most 1.2% of the account lost in a session.
2. **Holding the S&P 500 and gold for weeks:** sized to 10% yearly risk, each closed after losing 0.8% of the account from its entry, then left alone until a new 20-day high.

On normal CFD accounts the overnight fee eats the second one. Two firms sell accounts without it: **FundedNext Stellar 2-Step with the Swap-Free and EA add-ons**, and **Fintokei ProTrader Swing**.

Simulated over two years, in pounds after fees, pot never topped up. "Half the past edge" is the fair guess.

| | Ever paid | Finish ahead | Lose most of the pot | Average a month |
|---|---|---|---|---|
| **£300, FundedNext 15K, half the past edge** | 67% | 60% | 26% | £25 |
| The same, real order, starts 2005–2025 | 81% | 77% | 8% | £44 |
| The same, since May 2024 | 73% | 64% | 26% | £29 |
| The same, no edge at all | 48% | 40% | 46% | £8 |
| £200, FundedNext 15K, half the past edge | 58% | 53% | 44% | £23 |
| £200, FundedNext 6K, half the past edge | 69% | 53% | 30% | £10 |
| £300, Fintokei 10K, half the past edge | 65% | 47% | 32% | £10 |
| £200, Fintokei 5K, half the past edge | 65% | 41% | 38% | £4 |

- **The average hides the shape.** With £300 on the 15K, the middle person is £284 up after two years, a quarter lose £247 or more, and a quarter make £1,196 or more. Money comes in during about 1 month in 8. The middle wait for the first payout is 11 months, and 2% are paid within 3.
- Once a 25K account is funded, the average is about £128 a month in the first year at half the edge. Only 30% of those accounts last the year.
- Both methods together: return per unit of risk 0.54, 0.31, 1.34, 1.31 and 0.61 over 2005–10, 2011–15, 2016–20, 2021–Apr 2024 and May 2024–2026. Worst fall 22% at full size. 2009, 2014, 2022 and 2026 were down years.
- Gold and US shares did very well in these years. Halving the edge is meant to allow for that, and it may not be enough.
- The figures assume the firm always pays and never changes a rule. Fintokei's 10K and 20K prices are estimates.

**An earlier version of this plan, from the same day, broke a rule.** It put its stop at 80% of the daily limit and used bigger trades in the test than afterwards. FundedNext lists risking all or nearly all of the daily limit on one trade as gambling. Kept inside the rules, that Nasdaq-only version has about a 39% chance of finishing ahead on £200, not 62%.

### Before paying

- **Nationality.** Fintokei and The5ers refuse citizens of Iran and some other countries, and FTMO refuses nationals of Iran, Syria, Myanmar and North Korea without EEA residency. FundedNext's CFD terms bar people living in Iran and do not list its citizens. Ask in writing if it could apply.
- **Ask FundedNext in writing** whether your own Python bot connected to MetaTrader counts as an EA, whether a payout cycle runs from one payout to the next, and whether holding the S&P and gold for weeks with stops is fine on a swap-free account. Its rules ban "one-sided betting" with no exit strategy. This plan has exits, but they decide.
- **Public code.** Fintokei bans public bots, and FundedNext caps one strategy across everyone using it. A public repository is a risk at both.

### Set it up (Windows)

1. **Start with a free demo, not the paid test.** Open a $15,000 MetaTrader 5 demo with a UK-regulated broker that offers the Nasdaq 100, S&P 500 and gold, and log in yourself. The bot never sees the password. FundedNext's own free trial bans bots. A broker's demo charges overnight fees, so the two holdings will look a little worse there.
2. Turn on **Algo Trading** in MetaTrader's toolbar.
3. Check the rules, stage and account size in `config.toml` under `[funded]`.
4. Double-click `windows\1 check funded account.cmd`. It says what is missing and never trades.
5. Double-click `windows\2 start every weekday.cmd`. `3 stop.cmd` stops it. Open holdings keep their stops at the broker.

The computer must be on, with you logged in to Windows, from 1:15pm to 9pm UK time. The bot stops it from falling asleep by itself, but closing a laptop's lid can still do that. **The worst thing to do is switch it off while a Nasdaq trade is open:** the stop stays with the broker, but the trade then runs overnight, and a price jump can go past the stop.

What the bot does by itself: never risks more than 1.2% of the account on a same-day trade, keeps all stops together under 3%, keeps the same size in every stage, decides 6 minutes after the half hour to stay clear of big news and trades 3 minutes later, shrinks near the loss line, closes everything the moment a test target is reached, closes everything when a payout is due and waits for you to ask for it, says when an account is as good as lost, and puts a message on the screen for each of these and whenever it stops. After a refused order, a lost connection, a MetaTrader restart or a crash it carries on by itself. It notices when MetaTrader's Algo Trading button is off. It tells you when it missed days or could not get prices. It refuses real-money accounts.

Research: `research/swapfree.py`, `swapfree_accounts.py` and `final_plan.py`. Tried and left out: trend-following on 15 cash markets without fees (too weak in 2016–2024), and six share indices plus gold at the same risk (not better in every period).

**The bot's own code through 61 whole accounts on real minute prices** (version 2.1, Nasdaq, S&P and gold, one FundedNext 15K test each, two years). "Things going wrong" means, each day, a 3% chance the computer is off, 2% that it dies mid-session, 4% that the connection drops for half an hour and 3% that MetaTrader restarts, plus 3% of orders refused and 1% done but reported as failed. Those rates are guesses, set high on purpose.

| | Paid at least once | Average paid | Accounts lost by breaking a limit | Deepest day |
|---|---|---|---|---|
| Starts 2007–2018, nothing going wrong | 57% | $1,443 | 0 of 35 | -4.5% |
| The same, things going wrong | 51% | $1,210 | 0 of 35 | -4.2% |
| The same, old version 2.0.2 | 46% | $1,137 | 4 of 35 | -9.9% |
| Starts 2018–June 2024, nothing going wrong | 100% | $2,963 | 0 of 26 | -3.8% |
| The same, things going wrong | 92% | $2,753 | 0 of 26 | -3.8% |
| The same, old version 2.0.2 | 88% | $2,051 | 4 of 26 | -6.8% |

**Do not expect the 2018–2024 rows.** Gold and US shares soared, the same-day method was published from prices up to 2024, and the overlapping starts are really only three or four separate stretches. Accounts started from mid-2024 earned far less. The table at the top, at half the past edge, is still the fair guess.

**Round 3, 1 January 2027: 11 more ideas, none kept.** Holding shares only overnight, the Nasdaq only overnight, gold only outside New York hours, taking payouts later, leaving a cushion in, FundedNext's cheaper Lite accounts and paid extras, Bitcoin and Ether trend (2.6, 1.3, 0.8, then 0.05 since May 2024), turn of the month, the run-up to Fed meetings, currencies in their own daytime, and bigger positions. A first account of 25K instead of 15K is a choice, not an improvement: with £300 the average goes from £23 to £35 a month, and the chance of losing most of it from 27% to 41%.

**Round 4, 1 January 2027: 3 more ideas, none kept.** Trading bigger after jumpy weeks and smaller after calm ones (0.56 became 0.50). FundedNext Pro, the firm's growth plan: after four payouts that each came from at least 4% growth, your share goes from 80% to 90% and the account grows by 25% per qualifying cycle. Waiting for 4% before each payout raises the average (from £23 to £24 a month over two years, from £34 to £42 over four), but 57% finish ahead after two years instead of 59%, and money comes in about a third less often. Waiting only once the fees are earned back gave the same answer. It also depends on FundedNext counting a cycle from payout to payout, which its page does not say. A second FundedNext account running the same bot is banned: no copying between a funded account and a test, or between two funded ones, even your own.

**Round 5, 1 January 2027: one small change kept, nine ideas dropped.**

- **Kept: wait 3 minutes between the signal and the trade.** Return per unit of risk on the Nasdaq 0.45 to 0.59 at normal costs and 0.13 to 0.27 at doubled, better in 4 of 5 periods, and better on 7 of 8 other price sets. Through the bot's own code, with nothing going wrong:

| | Paid at least once | Average paid | Lost by breaking a limit | Deepest day |
|---|---|---|---|---|
| Starts 2007-2018, no wait | 57% | $1,452 | 0 of 35 | -4.5% |
| Starts 2007-2018, 3-minute wait | 77% | $1,685 | 0 of 35 | -4.2% |
| Starts 2018-June 2024, no wait | 100% | $2,970 | 0 of 26 | -3.8% |
| Starts 2018-June 2024, 3-minute wait | 100% | $3,597 | 0 of 26 | -3.9% |

  The starts overlap, so this is a handful of separate stretches and not 61. The table at the top has not been raised for it.
- **Dropped: a trained filter** that guesses which same-day trades will pay. It looked good on the Nasdaq, then failed its final exam on Pepperstone's own prices from mid-2020 to 2026: luck does as well 19.8% of the time (needed 5%), and the trades it liked beat the ones it skipped in only 7 of 13 markets. Closed for good.
- **Dropped:** needing the S&P 500 to agree, needing heavy volume, trained trade sizes, other splits of the risk, trading the Nasdaq and S&P together, a 200-day average on the holdings, and Bitcoin or silver as a third holding.
- **Other firms:** Funded Trading Plus and City Traders Imperium gave worse odds than FundedNext 15K. QT Funded, Alpha Capital, Maven and FundingPips were ruled out by their rules, fees or payout record.
- **Your own £300 in the same bot** averages about £1.50 a month at best, and loses a little after a CFD broker's overnight fees (`research/own_money.py`).

### How the same-day method has done

Return per unit of risk (Sharpe ratio) after costs, deciding 6 minutes past the half hour:

| 2005–11 | 2012–15 | 2016–20 | 2021–Apr 2024 | May 2024–Dec 2026 |
|---|---|---|---|---|
| -0.05 | 0.56 | 0.98 | 1.48 | 0.26 |

It comes from a published study of 2007–2024 (Zarattini, Aziz and Barbon), and **has been much weaker since that study was published**. The bot's own code was replayed minute by minute on real prices and matched the research (correlation 0.97 for 2016–2026), as long as the spread is scaled to the price. Charged at today's 1.8 points on 2016–2020 prices, most of the gain in those years disappears, so a wide spread matters.

Tried and left out: the same method on the S&P 500 and 25 other markets, the last half hour, opening-range breakouts, buying weak closes, splitting the trade over six decision minutes, the study's average-price exit (better at normal costs, not at doubled ones), and shrinking trades as the loss limit gets closer (fewer wins, no safer overall).

Kept: closing the moment a test target is reached. It raised the chance of finishing ahead in all six checks, for example from 53% to 59% on 2005–2020 at half the edge.

### AlgoXFlow's Discord alerts

`cfdbot alerts` scores their public log against real option prices, for someone who is one or two five-minute bars late. Their log shows 73% winners averaging +28% a trade (410 trades, August to December 2026), but not when each alert was sent. If you pay 5% more and sell 5% lower than they say, that becomes +16%. At 10% it is +5%, and at 15% a loss. Wait for 100 scored trades before paying for it.

## How it has done

Simulated with the same code that runs the bot, after IG's published spreads (22 December 2026), slippage and contract changes, with all position limits on.

| Period | Return a year | Worst fall | Months up | Trades won |
|---|---|---|---|---|
| 1980–1999 | 8.7% | -16% | 63% | 28% |
| 2000–2020 (design period) | 6.9% | -13% | 64% | 23% |
| 2021–Mar 2024 | 8.7% | -10% | 67% | 20% |
| **Apr 2024–Jun 2026** (second data source, 21 markets) | **-0.1%** | **-14%** | | |

- **The newest period is much weaker than the rest.** SG Trend, a hedge fund index, made 1.2% a year over the same months, and S&P 500 futures 17%.
- The second source also gives lower numbers for earlier years: 5.8% for 2012–2020 and 3.6% for 2021–Mar 2024.
- 23 of the 25 years from 2000 to March 2024 were up. The worst was 2018, at -7.4%.
- It wins about 1 trade in 4. The average win is about 10 times the average loss.
- If the future edge is half the past one, there is about a 1 in 3 chance of a losing year, and about a 1 in 5 chance of hitting the 15% halt within three years.

### Against hedge funds

Compared with the SG Trend index, which tracks large trend-following hedge funds. The bot's row joins the two data sources in April 2024.

| | Bot, simulated | SG Trend, as published | SG Trend, without interest on cash |
|---|---|---|---|
| 2000–Jun 2026, a year | 6.5% | 5.7% | 3.7% |
| Worst fall | -14% | -23% | -30% |
| 2021–Jun 2026, a year | 5.1% | 8.2% | 4.7% |

This flatters the bot. The index is what real funds earned after fees. The bot's figures are a simulation, and it was designed on 2000–2020.

### Risk level

`risk_level` scales every position. It does not make the bot smarter: gains and losses grow together.

| `risk_level` | 2000–Jun 2026, a year | Worst fall | Chance of a 25% fall within 3 years* | Chance of hitting the 15% halt within 3 years* |
|---|---|---|---|---|
| 1.0 (default) | 6.5% | -14% | 1% | 21% |
| 1.25 | 8.2% | -17% | 6% | 37% |
| 1.5 (maximum) | 9.8% | -20% | 13% | 54% |

*Assuming half the past edge. Returns ignore the halt, which would have closed everything in September 2008 at levels 1.25 and 1.5.

### What the strategy is

Trend trades in 34 markets, plus a steady 15% holding in the S&P 500. Changes smaller than 1% of the account are skipped, which cuts trading from about 10 orders a day to under 2.

**Carry filter (new in 1.4).** Carry is what a market pays you to hold it, read from the price gap between neighbouring futures contracts. When carry points against a trade, the trade is halved. This raised return per unit of risk in 1980–1999, 2000–2010, 2011–2020 and 2021–Mar 2024, and at every setting tried. It lowered it in Apr 2024–Jun 2026 (0.4% a year with the filter, 1.9% without), which is too short a period to outweigh the other 44 years but is worth watching.

**Four more bond markets, and a slightly higher limit (new in 1.8).** US 5-year, German 5-year, Italian and French government bonds joined the list. Against the 30-market version, return per unit of risk was better in 1990–1999, 2000–2010, 2011–2020 and 2021–Mar 2024. Bonds move little, so they need large positions, and under the old limit of 1.5 times the account they squeezed everything else. The limit is now 1.75. In simulation that restored the return with the same worst fall. On the second data source the higher limit made no real difference, and the change has not been proven on new data.

**What was wrong before 1.8.** The pretend account had no prices at all for German and UK bonds. It read currencies from spot prices, which leave out interest, and US share futures from a series that jumps at every contract change. In the two years to December 2026 that overstated a long position by about 4% a year in the S&P 500, the yen and the Swiss franc, and understated the Mexican peso by nearly 5%. The bot now follows single contracts for those too. In simulation, spot prices would have cut return per unit of risk in all four periods, for example from 1.12 to 0.97 in 2000–2010.

### Tried and left out

| Idea | What happened |
|---|---|
| Copying big futures speculators (CFTC) | Lost money in all four periods from 1988 to 2024 |
| Betting against them | Better in older data, slightly worse in the newest |
| Carry as a signal of its own | No better than using it as a filter |
| 54 markets instead of 30 | Smaller falls but no better return per unit of risk. Only the extra bonds earned their place |
| Trend speed that follows volatility, trend that fades at extremes, trend direction only | Mixed: better in some periods, worse in others |
| Ranking commodities by carry, relative momentum | Small or no gain |
| Trading less often (wider bands) | Better on familiar years, worse on 1980–1991 |
| Mixed core of shares, bonds and gold | No clear gain over the S&P 500 alone |
| Faster trend, 2-year trend, less size in wild markets | No clear gain |
| Stock picking on value, quality, growth and momentum | 3.8% a year after fees in 2021–2026, against 9.7% for the S&P 500 |
| Copying US politicians after disclosure | 8.2% a year against 11.2% for the S&P 500, 2013–2026 (see below) |
| Cutting size on bad news | No reliable gain |
| Machine learning | Best in design, lost money afterwards |
| Letting a computer tune 40 settings at once (7 runs, about 8,500 trials) | Looked superb on the years it learnt from (1.5 to 1.6), then did worse than the shipped settings on years it had not seen (0.80 against 1.07 in 1996–Mar 2024) |
| Tuning only 6 to 12 settings, or moving part of the way | The best on past years was worse in all five later tests |
| Extra energy, farm, share and currency markets | Mixed or no gain |
| 32 more changes on top of 1.4: other signals, speeds, weights, filters, 54 markets, caps on dollar bets, a VIX futures trade, calendar effects | None passed the rule set in advance |

**Settings do not matter much.** 120 versions with every setting scrambled at once gave a Sharpe ratio (return per unit of risk) between 0.90 and 1.14 over 1980–Mar 2024, typically 1.02. This means the result is not a lucky setting. It does not mean the future will match the past.

**One idea to watch.** Holding government bonds for the last five trading days of each month helped in 2000–2020 and Apr 2024–Jun 2026, but not in 1980–1999 or 2021–Mar 2024. It is not in the bot.

**Replay of the real daily job.** 3,040 weekdays from July 2014 to June 2026, using real contract prices for the 20 markets that have them, ran with no failed downloads, errors or halts, including the Covid crash and the month oil went negative. This used the 1.8 prices and costs, with the older position limit of 1.5.

| | Replay, a year | Worst fall |
|---|---|---|
| Jul 2014–Jun 2017 | 2.3% | -7% |
| Jul 2017–Jun 2020 | 2.9% | -11% |
| Jul 2020–Jun 2023 | 7.1% | -13% |
| Jul 2023–Jun 2026 | 2.7% | -14% |

This is the closest thing to a live result so far: about 3.7% a year, without the extra bond markets.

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

1. **Paper first. No broker or keys needed.** `cfdbot update` downloads free daily prices from Yahoo for all 34 markets, plus carry for the 26 with listed contracts, then `cfdbot run` trades a pretend £10,000 account.
   Yahoo's joined-up futures prices jump at every contract change, so the bot follows one contract at a time and joins them properly when it moves to the next. European bonds have no free futures prices, so a government bond fund divided by a cash fund stands in. Its monthly moves matched the futures closely in 2013–Mar 2024 (correlation 0.92 to 0.99).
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
   Run `cfdbot check` and compare with the deal ticket on IG's site. A wrong `gbp_per_point` means wrong position sizes. Then run `cfdbot backfill`. IG allows 10,000 price points a week, so 34 markets take two weekly runs.
   With your own data instead: `cfdbot import prices.csv` (a date column, then one column per market name).
3. **IG demo.** Set `mode = "ig-demo"` and run `cfdbot run`.
4. **Every weekday**, after the US close (on Windows, `windows\daily.ps1`):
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
| `companion_readings` | Index fund and Bitcoin readings to hold beside the bot |
| `politician_trades` | Trades reported by US senators, representatives, the President and senior officials |
| `uk_politician_holdings` | Shareholdings registered by MPs and peers |
| `politician_updates` | Everything politicians newly reported since the last check |
| `scan_watchlist`, `watchlist_status` | Have Grok read the 2,000 X accounts, and see whether they have proved useful |
| `speculator_positions` | How crowded a futures market is |
| `run_paper_day`, `halt_trading` | Run the pretend account, or stop the bot |

The connector cannot place broker orders, loosen a limit or restart a halted bot.

News readings made by hand or by Claude are kept in `news_log/`. Load one with `cfdbot log-news news_log/2026-12-22.json`.

## Beside the bot

Nothing added to the strategy has beaten it, but what sits next to it matters a lot. Simulated on monthly results with interest on cash, before tax and fund fees:

| | 2000–Jun 2026 | Worst fall | Last 10 years | Worst fall |
|---|---|---|---|---|
| S&P 500 fund only | 8.2% | -51% | 15.4% | -24% |
| Cash + bot | 8.4% | -10% | 6.5% | -8% |
| **60% fund, 40% cash, bot on top** | 12.4% | -35% | 14.4% | -17% |
| The same, fund uses the crash rule | 13.3% | -17% | 12.3% | -17% |
| The same as the last line, if the bot has no edge at all | 6.3% | -23% | 5.4% | -23% |

This works because CFDs only need part of the account as margin, so the same money backs both. It also means both can fall together, and total exposure is well above 100%. `cfdbot status` tracks the 60% version next to the bot.

`cfdbot companions` gives two readings, for information only:

- **Index fund crash rule.** Hold, unless US unemployment is above its 12-month average **and** the S&P 500 is below its 10-month average. Over 1950–Jan 2025 all 25 nearby settings beat plain holding for the risk taken, with a worst fall of -30% instead of -51%. It is insurance: it paid in 1970–86 and 2000–09 and cost return in the other decades. In the last five years false alarms cut the fund from 13.3% to 8.2% a year.
- **Bitcoin.** The bot's own trend score, long only, at most 10% of the account. It added in most years since 2015, but 2017 did most of the work, and picking Bitcoin at all uses hindsight. UK retail customers cannot trade crypto CFDs, so this means coins or an exchange-traded note.

### Tested in December 2026 and rejected

| Idea | Result |
|---|---|
| Averaging 12 randomly set versions of the bot | About the same. Slightly worse before 2010, slightly better since |
| Relearning signal weights every year, sizing by agreement, cutting risk after losses | No better |
| VIX for sizing, VIX curve, credit stress or 200-day average for timing shares | No better, or lower return |
| Trading on short-term rate direction, growth or inflation trends | No better, growth and inflation trends hurt |
| Company insiders' buying (243 months of SEC data) | Did not predict the S&P 500 |
| Wikipedia views of pages like "Recession" | Predict the size of moves, not direction, and add nothing to the VIX |
| Tone of 176 Federal Reserve statements | No reliable effect after the statement day |

## The X watchlist

`cfdbot/watchlist.txt` holds 1,000 people and 1,000 companies or institutions. "Top" means people whose public role can move markets, ranked by followers inside each group, not the most-followed accounts on X. Handles come from Wikidata and each was checked to exist on X on 22 December 2026. The groups are a rough sort, so some former office holders are in there. Edit the file freely.

`cfdbot watch` (needs `XAI_API_KEY`) reads the core accounts every day and works through the rest in turn. xAI charges for every post it fetches, so the scan stops at `daily_usd` in `config.toml` (it can go over by one search). Only public posts about markets, business or policy are used.

**What it can do to trades.** Nothing at first. Each day's view is recorded and scored against the next day's prices. After 120 scored days, and only if the score is strong (t above 2.5), it may halve trades it disagrees with. It can never open, grow or flip one. Set `can_cut_size = false` to switch that off.

## The politician watch

`cfdbot politicians` shows what is new since the last check. No key needed.

| Who | What they must report | Covered |
|---|---|---|
| US Senate, House, President, senior officials | Every trade above $1,000, within 45 days | Yes, through Kadoa's open dataset of the official filings |
| UK MPs | Holdings above £70,000 or 15% of a company, within 28 days. No trades | Yes, Parliament's own API |
| UK peers | Shareholdings, also no trades | Yes, Parliament's own API |
| UK ministers | A list of interests twice a year. As MPs or peers they are on the registers above | Through those registers |
| EU Parliament | A declaration of private interests as a PDF. No trades | No |

**Does copying them work?** Tested on 37,559 share purchases by members of Congress, 2013–2026, bought only after they became public and held for six months, before CFD fees:

| Copying | A year | S&P 500 |
|---|---|---|
| All of Congress | 8.2% | 11.2% |
| Senate only | 10.6% | 11.3% |
| White House and cabinet | 10.5% | 14.3% |
| Purchases of $50,000 or more | 10.6% | 11.3% |
| Stocks they sold | 8.9% | 11.2% |
| Stocks bought by 3 or more members in 30 days | 15.4% | 11.0% |
| The same, without the 10 most-bought stocks | 6.7% | 9.1% |

The one good-looking line was a bet on Microsoft, Apple, Nvidia and a few others. Net buying by Congress did not predict the S&P 500 either. So this is information only and does not touch trades. About 10% of purchases had no price history, often because the company is gone, so the real results are probably a little worse.

## Safety limits

Set in `config.toml` and applied after the strategy, whatever it wants:
- Total positions: at most 1.75 times the account. One market: at most 35%.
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

The IG, xAI and Perplexity connections were tested against stand-ins, not the real services, because they need keys. The US politician download was run for real, and the SEC, CFTC and UK Parliament formats were checked against live replies (all 15 fund IDs and all 10 CFTC markets). The price download, strategy and risk limits were run on live Yahoo prices on 22 December 2026 and worked for 28 of 28 markets. The new prices in 1.8 were also checked live that day for all 34. The positions they chose are in `forward/`, dated, so they can be scored later. Try the ones that need keys by hand first.

Scion (Burry) last filed for September 2025 and Pershing Square (Ackman) for March 2026 under these IDs. `fund_moves` says so when a fund has gone quiet.
