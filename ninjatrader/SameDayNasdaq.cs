// The same-day Nasdaq method for NinjaTrader 8, for prop accounts such as LucidFlex that want everything flat each afternoon.
// Same rules as cfdbot/sameday.py. Put it on a 1-minute MNQ chart with at least 40 days loaded. Run it on NinjaTrader's own Sim101 account first.
#region Using declarations
using System;
using System.Collections.Generic;
using System.ComponentModel.DataAnnotations;
using System.Linq;
using NinjaTrader.Cbi;
using NinjaTrader.Data;
using NinjaTrader.NinjaScript;
#endregion

namespace NinjaTrader.NinjaScript.Strategies
{
    public class SameDayNasdaq : Strategy
    {
        private const int Lookback = 14, First = 30, Last = 360, Step = 30, Out = 385;
        // US market holidays and short days, from nyse.com. Add the new year when it is published: after the last date it stops trading.
        private static readonly HashSet<string> Closed = new HashSet<string> { "2027-01-01", "2027-01-18", "2027-02-15", "2027-03-26", "2027-05-31", "2027-06-18", "2027-07-05", "2027-09-06", "2027-11-25", "2027-11-26", "2027-12-24" };
        private static readonly DateTime CalendarEnds = new DateTime(2027, 12, 31);

        private TimeZoneInfo newYork;
        private List<double[]> past;                 // one row per full day: |price / open - 1| at each half hour
        private double[] today;
        private DateTime day;
        private double dayOpen, lastClose, prevClose, dayStartProfit, liveStartProfit;
        private int bars, done;
        private bool stopped, liveStarted, finished;

        [NinjaScriptProperty] [Range(1, 20)] [Display(Name = "Micro contracts", Order = 1, GroupName = "Size")]
        public int Contracts { get; set; }
        [NinjaScriptProperty] [Range(50, 100000)] [Display(Name = "Stop for the day after losing ($)", Order = 2, GroupName = "Limits")]
        public double MaxDayLoss { get; set; }
        [NinjaScriptProperty] [Range(50, 100000)] [Display(Name = "Stop for good after losing ($)", Order = 3, GroupName = "Limits")]
        public double MaxTotalLoss { get; set; }

        protected override void OnStateChange()
        {
            if (State == State.SetDefaults)
            {
                Name = "SameDayNasdaq";
                Description = "Trades with the day's move when it is bigger than usual. Flat before the close.";
                Calculate = Calculate.OnBarClose;
                EntriesPerDirection = 1;
                EntryHandling = EntryHandling.AllEntries;
                IsExitOnSessionCloseStrategy = true;
                ExitOnSessionCloseSeconds = 900;
                StartBehavior = StartBehavior.WaitUntilFlat;
                RealtimeErrorHandling = RealtimeErrorHandling.StopCancelClose;
                BarsRequiredToTrade = 1;
                Contracts = 1; MaxDayLoss = 1000; MaxTotalLoss = 1900;
            }
            else if (State == State.Configure)
                SetStopLoss(CalculationMode.Percent, 0.035);          // held by the platform in case the logic stops running
            else if (State == State.DataLoaded)
            {
                newYork = TimeZoneInfo.FindSystemTimeZoneById("Eastern Standard Time");
                past = new List<double[]>(); today = null; day = DateTime.MinValue;
            }
        }

        private double Profit() { return SystemPerformance.AllTrades.TradesPerformance.Currency.CumProfit + Position.GetUnrealizedProfitLoss(PerformanceUnit.Currency, Close[0]); }

        private void Flat(string why)
        {
            if (Position.MarketPosition == MarketPosition.Long) ExitLong(why, "");
            else if (Position.MarketPosition == MarketPosition.Short) ExitShort(why, "");
        }

        protected override void OnBarUpdate()
        {
            if (BarsPeriod.BarsPeriodType != BarsPeriodType.Minute || BarsPeriod.Value != 1) { Print("SameDayNasdaq needs a 1-minute chart."); return; }
            DateTime t = TimeZoneInfo.ConvertTime(Time[0], NinjaTrader.Core.Globals.GeneralOptions.TimeZoneInfo, newYork);     // a bar is stamped with its end
            int k = t.Hour * 60 + t.Minute - 570;
            if (k < 1 || k > 390) { if (Position.MarketPosition != MarketPosition.Flat) Flat("Outside hours"); return; }

            if (State == State.Realtime && !liveStarted) { liveStarted = true; liveStartProfit = Profit(); }
            if (t.Date != day)
            {
                day = t.Date; today = new double[(Last - First) / Step + 1]; done = 0; bars = 0; stopped = false; finished = false;
                dayOpen = k <= 3 ? Open[0] : 0;                       // no true open, no trades today
                lastClose = Close[0]; dayStartProfit = Profit();
            }
            bars++;
            int due = -1;
            while (done < today.Length && First + done * Step <= k)     // fills a half hour whose last minute had no trades with the price before it
            {
                int slot = First + done * Step;
                today[done] = dayOpen > 0 ? Math.Abs((slot == k ? Close[0] : lastClose) / dayOpen - 1) : double.NaN;
                if (k - slot <= 5) due = done;
                done++;
            }
            lastClose = Close[0];

            bool closed = Closed.Contains(day.ToString("yyyy-MM-dd"));
            if (State == State.Realtime && day > CalendarEnds) { Flat("Calendar ended"); Print("SameDayNasdaq: add the new year's holidays."); return; }
            if (!stopped && (Profit() - dayStartProfit <= -MaxDayLoss || (liveStarted && Profit() - liveStartProfit <= -MaxTotalLoss))) { stopped = true; Flat("Loss limit"); }
            if (k >= Out) Flat("End of day");
            else if (due >= 0 && !stopped && !closed && dayOpen > 0 && prevClose > 0 && past.Count >= Lookback)
            {
                double usual = 0;
                for (int i = past.Count - Lookback; i < past.Count; i++) usual += past[i][due] / Lookback;
                double p = Close[0], up = Math.Max(dayOpen, prevClose) * (1 + usual), low = Math.Min(dayOpen, prevClose) * (1 - usual);
                if (p > up) { if (Position.MarketPosition != MarketPosition.Long) EnterLong(Contracts, "Long"); }
                else if (p < low) { if (Position.MarketPosition != MarketPosition.Short) EnterShort(Contracts, "Short"); }
                else Flat("Back inside");
            }

            if (k >= 390 && !finished)                                 // a full day goes into the history. Short days do not
            {
                finished = true;
                if (bars >= 330 && dayOpen > 0 && !closed) { past.Add(today.ToArray()); if (past.Count > 60) past.RemoveAt(0); prevClose = Close[0]; }
            }
        }
    }
}
