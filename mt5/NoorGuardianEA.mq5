//+------------------------------------------------------------------+
//|                                              NoorGuardianEA.mq5  |
//|                        Copyright 2026, Noor Digital Architect     |
//|                                             https://www.mql5.com  |
//+------------------------------------------------------------------+
#property copyright "Noor Digital Architect"
#property link      "https://www.mql5.com"
#property version   "4.00"
#property strict

#include <Trade\Trade.mqh>

// --- RISK MANAGEMENT SETTINGS ---
input group "=== Risk Management ==="
input double RiskPerTrade = 1.0;         // Risk per trade (%)
input double DefaultRiskReward = 2.0;    // Default RR Ratio (if TP not set) - Optional

// --- TRAILING STOP ---
input group "=== Trailing Stop ==="
input bool   UseTrailingStop = false;    // Activate Global Trail
input int    TrailPoints     = 200;      // Trail Distance (Points)
input int    TrailStep       = 50;       // Trail Step (Points)

// --- SCREENSHOTS ---
input group "=== Journaling ==="
input bool   ScreenshotOnEntry = true;   // Snap on Open
input bool   ScreenshotOnExit  = true;   // Snap on Close
input int    ScreenshotWidth   = 1920;
input int    ScreenshotHeight  = 1080;

input group "=== Daily Limits ==="
input int MaxDailyTrades = 15;           // Max trades per day
input double MaxDailyLossPercent = 2.0;  // Max daily loss (% of balance)
input double MaxDailyDrawdownDist = 5.0; // Max drawdown from daily peak (%)

input group "=== Trade Settings ==="
input double FixedLotSize = 0.01;        // Fallback Fixed Lot Size
input int DefaultStopLossPoints = 500;   // Fallback SL in points
input int Slippage = 20;

input group "=== Psychology / Revenge ==="
input int CooldownMinutes = 30;          // Cooldown after losing trade (min)
input int MaxConsecutiveLosses = 3;      // Lock day after X losses in a row

input group "=== Time Filter ==="
input string StartTime = "00:00";        // Start Trading (Server Time)
input string EndTime   = "23:59";        // Stop Trading (Server Time)

input group "=== Expert Settings ==="
input int    MagicNumber = 112233;       // EA Magic Number

// --- GLOBALS ---
string commandFile  = "command.txt";
string responseFile  = "response.txt";
string heartbeatFile = "heartbeat.txt";
string stateFile     = "guardian_state.bin";

CTrade trade;

struct DailyState {
   datetime lastReset;
   int      tradesTaken;
   double   dailyPnL;
   double   dailyHighEquity;
   int      consecutiveLosses;
   datetime cooldownUntil;
   bool     isLocked;
};

DailyState state;

// Alerts Tracking
struct AlertTracker {
   ulong ticket;
   bool  alertSent12; // 1:1.2 alert
};
AlertTracker alerts[];

// Throttle SaveState
datetime lastStateSave = 0;
int      SAVE_INTERVAL = 5;

//+------------------------------------------------------------------+
//| Expert initialization function                                   |
//+------------------------------------------------------------------+
int OnInit()
  {
   Print("💠 NoorGuardian v4.0: Advanced Risk Engine Active.");
   LoadState();
   CheckDailyReset();
   WriteHeartbeat();
   EventSetTimer(1);
   return(INIT_SUCCEEDED);
  }

void OnDeinit(const int reason)
  {
   SaveState();
   EventKillTimer();
   Print("💠 NoorGuardian: Shutdown. Reason: ", reason);
  }

//+------------------------------------------------------------------+
//| Expert tick function                                              |
//+------------------------------------------------------------------+
void OnTick()
  {
   // Trailing Drawdown Check
   double equity = AccountInfoDouble(ACCOUNT_EQUITY);
   if(equity > state.dailyHighEquity)
      state.dailyHighEquity = equity;

   // Hard Stop
   if(state.dailyHighEquity > 0)
     {
      double currentDD = (state.dailyHighEquity - equity) / state.dailyHighEquity * 100.0;
      if(currentDD >= MaxDailyDrawdownDist && !state.isLocked)
        {
         LockTrading("Daily Drawdown Limit Hit: " + DoubleToString(currentDD, 2) + "%");
         CloseAllPositions();
        }
     }
     
   // Check Alerts & Trail
   ManagePositions();

   // Throttled Persistence
   if(TimeCurrent() - lastStateSave >= SAVE_INTERVAL)
     {
      SaveState();
      lastStateSave = TimeCurrent();
     }
  }

//+------------------------------------------------------------------+
//| Timer function                                                   |
//+------------------------------------------------------------------+
void OnTimer()
  {
   WriteHeartbeat();
   CheckDailyReset();
   CheckForCommand();
  }

//+------------------------------------------------------------------+
//| Transaction monitoring for Receipts                              |
//+------------------------------------------------------------------+
void OnTradeTransaction(const MqlTradeTransaction &trans, 
                        const MqlTradeRequest &request, 
                        const MqlTradeResult &result)
  {
   // We care about closed deals
   if(trans.type == TRADE_TRANSACTION_DEAL_ADD)
     {
      long deal_entry = 0;
      if(HistoryDealGetInteger(trans.deal, DEAL_ENTRY, deal_entry))
        {
         if(deal_entry == DEAL_ENTRY_OUT || deal_entry == DEAL_ENTRY_INOUT)
           {
            // A position was closed (fully or partially)
            string sym = HistoryDealGetString(trans.deal, DEAL_SYMBOL);
            double vol = HistoryDealGetDouble(trans.deal, DEAL_VOLUME);
            double profit = HistoryDealGetDouble(trans.deal, DEAL_PROFIT);
            double price = HistoryDealGetDouble(trans.deal, DEAL_PRICE);
            
            // Format: RECEIPT|SYMBOL|VOL|PROFIT|PRICE
            string msg = "RECEIPT|" + sym + "|" + DoubleToString(vol, 2) + "|" + DoubleToString(profit, 2) + "|" + DoubleToString(price, 5);
            SendResponse(msg);
           }
        }
     }
  }

//+------------------------------------------------------------------+
//| Alert System                                                     |
//+------------------------------------------------------------------+
void ManagePositions()
  {
   int total = PositionsTotal();
   for(int i=0; i<total; i++)
     {
      ulong ticket = PositionGetTicket(i);
      if(ticket <= 0) continue;
      
      string symbol = PositionGetString(POSITION_SYMBOL);
      long type = PositionGetInteger(POSITION_TYPE);
      
      // -- TRAILING STOP --
      if(UseTrailingStop && TrailPoints > 0)
        {
         double currentSL = PositionGetDouble(POSITION_SL);
         double currentTP = PositionGetDouble(POSITION_TP);
         double currentPrice = PositionGetDouble(POSITION_PRICE_CURRENT);
         double point = SymbolInfoDouble(symbol, SYMBOL_POINT);
         int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
         
         double newSL = 0;
         
         if(type == POSITION_TYPE_BUY)
           {
            if(currentPrice - (TrailPoints * point) > currentSL + (TrailStep * point))
               newSL = currentPrice - (TrailPoints * point);
           }
         else
           {
            if(currentPrice + (TrailPoints * point) < currentSL - (TrailStep * point) || currentSL == 0)
               newSL = currentPrice + (TrailPoints * point);
           }
           
         if(newSL != 0)
           {
             if(trade.PositionModify(ticket, NormalizeDouble(newSL, digits), currentTP))
               SendResponse("🛡️ Trailed SL #" + IntegerToString(ticket));
           }
        }
      
      // -- ALERTS --
      double sl = PositionGetDouble(POSITION_SL);
      double openPrice = PositionGetDouble(POSITION_PRICE_OPEN);
      double currentPrice = PositionGetDouble(POSITION_PRICE_CURRENT);
      
      if(sl == 0) continue;
      
      double riskDist = MathAbs(openPrice - sl);
      if(riskDist == 0) continue;
      
      double profitDist = 0;
      if(type == POSITION_TYPE_BUY)
         profitDist = currentPrice - openPrice;
      else
         profitDist = openPrice - currentPrice;
         
      double rMultiple = profitDist / riskDist;
      
      if(rMultiple >= 1.2)
        {
         if(!HasAlertBeenSent(ticket))
           {
            SendResponse("ALERT:" + IntegerToString(ticket) + ":" + symbol + ":" + DoubleToString(rMultiple, 2));
            MarkAlertSent(ticket);
           }
        }
     }
  }
  
bool HasAlertBeenSent(ulong ticket)
{
   for(int i=0; i<ArraySize(alerts); i++) {
      if(alerts[i].ticket == ticket) return alerts[i].alertSent12;
   }
   return false;
}

void MarkAlertSent(ulong ticket)
{
   int size = ArraySize(alerts);
   ArrayResize(alerts, size+1);
   alerts[size].ticket = ticket;
   alerts[size].alertSent12 = true;
}

//+------------------------------------------------------------------+
//| Command Processor                                                |
//+------------------------------------------------------------------+
void CheckForCommand()
  {
   if(!FileIsExist(commandFile, FILE_COMMON)) return;

   int handle = FileOpen(commandFile, FILE_READ | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(handle == INVALID_HANDLE) return;

   string cmd = FileReadString(handle);
   FileClose(handle);
   FileDelete(commandFile, FILE_COMMON);

   if(StringLen(cmd) > 0)
      ProcessCommand(cmd);
  }

void ProcessCommand(string cmd)
  {
   Print("💠 Command: ", cmd);
   string parts[];
   int count = StringSplit(cmd, '|', parts);
   string action = parts[0];

   // --- BASIC COMMANDS ---
   if(action == "GET_STATUS")     { SendStatus(); return; }
   if(action == "GET_POSITIONS")  { SendPositions(); return; }
   if(action == "CLOSE_ALL")      { CloseAllPositions(); SendResponse("🔄 Closed All."); return; }
   
   if(action == "CLOSE") {
      if(count >= 2) CloseTicket(StringToInteger(parts[1]));
      return;
   }
   
   if(action == "CLOSE_PARTIAL") {
      // CLOSE_PARTIAL|TICKET|PERCENT (0.5)
      if(count >= 3) ClosePartial(StringToInteger(parts[1]), StringToDouble(parts[2]));
      return;
   }
   
   if(action == "TRAIL_BE") {
      if(count >= 2) TrailToBE(StringToInteger(parts[1]));
      return;
   }
   
   if(action == "MODIFY_SL") {
      if(count >= 3) ModifySL(StringToInteger(parts[1]), StringToDouble(parts[2]));
      return;
   }
   
   if(action == "MODIFY_TP") {
      if(count >= 3) ModifyTP(StringToInteger(parts[1]), StringToDouble(parts[2]));
      return;
   }
   
   if(action == "CHART") {
      // CHART|SYMBOL|TIMEFRAME|COUNT
      if(count >= 4) {
         string sym = parts[1];
         int tf = (int)StringToInteger(parts[2]);
         int bars = (int)StringToInteger(parts[3]);
         SendChartData(sym, tf, bars);
      }
      return;
   }

   // --- TRADE COMMAND ---
   // Format: TRADE|ACTION|SYMBOL|SL|TP|VOL|MODE
   if(action == "TRADE")
     {
      if(state.isLocked || TimeCurrent() < state.cooldownUntil) {
         SendResponse("⛔ TRADING LOCKED / COOLDOWN.");
         return;
      }
      
      string dir    = parts[1];
      string symbol = parts[2];
      double sl     = StringToDouble(parts[3]);
      double tp     = StringToDouble(parts[4]);
      double vol    = StringToDouble(parts[5]);
      string mode   = parts[6]; // CALC_LOT or CALC_SL
      
      ENUM_ORDER_TYPE type = (dir == "BUY") ? ORDER_TYPE_BUY : ORDER_TYPE_SELL;
      ExecuteTradeV2(symbol, type, sl, tp, vol, mode);
     }
  }

//+------------------------------------------------------------------+
//| Advanced Trade Execution                                         |
//+------------------------------------------------------------------+
void ExecuteTradeV2(string symbol, ENUM_ORDER_TYPE type, double inputSL, double inputTP, double inputVol, string mode)
  {
   if(!SymbolSelect(symbol, true)) { SendResponse("❌ Symbol error: " + symbol); return; }
   
   double price = (type == ORDER_TYPE_BUY) ? SymbolInfoDouble(symbol, SYMBOL_ASK) : SymbolInfoDouble(symbol, SYMBOL_BID);
   double point = SymbolInfoDouble(symbol, SYMBOL_POINT);
   int digits = (int)SymbolInfoInteger(symbol, SYMBOL_DIGITS);
   
   double finalVol = 0;
   double finalSL = 0;
   double finalTP = inputTP; // If 0 (OPEN), stays 0
   
   double balance = AccountInfoDouble(ACCOUNT_BALANCE);
   double riskMoney = balance * (RiskPerTrade / 100.0);
   
   double tickValue = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_VALUE);
   double tickSize = SymbolInfoDouble(symbol, SYMBOL_TRADE_TICK_SIZE);
   if (tickSize == 0 || tickValue == 0) return;
   double pointValue = tickValue * (point / tickSize); // Value of 1 point movement per 1 lot

   // --- MODE 1: CALC_SL (User provides Volume) ---
   if(mode == "CALC_SL")
     {
      finalVol = inputVol;
      if(finalVol <= 0) finalVol = FixedLotSize;
      
      // RiskMoney = Volume * StopPoints * PointValue
      // StopPoints = RiskMoney / (Volume * PointValue)
      
      if(finalVol > 0 && pointValue > 0) {
         double stopPoints = riskMoney / (finalVol * pointValue);
         
         if(type == ORDER_TYPE_BUY)
            finalSL = price - (stopPoints * point);
         else
            finalSL = price + (stopPoints * point);
      }
     }
   
   // --- MODE 2: CALC_LOT (User provides SL Price) ---
   else 
     {
      finalSL = inputSL;
      if(finalSL <= 0) {
         // Fallback to default points if user sent 0 (which shouldn't happen in this mode but safe to handle)
         double pts = DefaultStopLossPoints * point;
         finalSL = (type == ORDER_TYPE_BUY) ? price - pts : price + pts;
      }
      
      double stopPoints = MathAbs(price - finalSL) / point;
      if(stopPoints > 0 && pointValue > 0)
         finalVol = riskMoney / (stopPoints * pointValue);
     }

   // --- Validate Volume ---
   double minLot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MIN);
   double maxLot = SymbolInfoDouble(symbol, SYMBOL_VOLUME_MAX);
   double step   = SymbolInfoDouble(symbol, SYMBOL_VOLUME_STEP);
   
   finalVol = MathMax(minLot, MathMin(maxLot, finalVol));
   finalVol = NormalizeDouble(MathFloor(finalVol / step) * step, 2);
   
   // --- EXECUTE ---
   MqlTradeRequest request = {};
   MqlTradeResult  result  = {};
   
   request.action = TRADE_ACTION_DEAL;
   request.symbol = symbol;
   request.volume = finalVol;
   request.type   = type;
   request.price  = NormalizeDouble(price, digits);
   request.sl     = NormalizeDouble(finalSL, digits);
   request.tp     = NormalizeDouble(finalTP, digits);
   request.magic  = MagicNumber;
   request.deviation = Slippage;
   request.comment = "NoorV4";
   
   if(OrderSend(request, result)) {
      string msg = "✅ Executed: " + symbol + " " + DoubleToString(finalVol, 2) + " Lots";
      if(mode == "CALC_SL") msg += " (Auto SL)";
      else msg += " (Auto Vol)";
      SendResponse(msg);
      state.tradesTaken++;
      SaveState();
      
      if(ScreenshotOnEntry) CaptureChart(symbol, "ENTRY_" + IntegerToString(result.order));
   } else {
      SendResponse("❌ Failed: " + IntegerToString(result.retcode));
   }
  }

//+------------------------------------------------------------------+
//| Management Functions                                             |
//+------------------------------------------------------------------+
void CloseTicket(ulong ticket)
  {
   if(trade.PositionClose(ticket)) SendResponse("✅ Closed #" + IntegerToString(ticket));
   else SendResponse("❌ Failed to close #" + IntegerToString(ticket));
  }

void ClosePartial(ulong ticket, double percent)
  {
   if(PositionSelectByTicket(ticket))
     {
      double vol = PositionGetDouble(POSITION_VOLUME);
      double closeVol = NormalizeDouble(vol * percent, 2);
      
      // Ensure min lot
      double minLot = SymbolInfoDouble(PositionGetString(POSITION_SYMBOL), SYMBOL_VOLUME_MIN);
      double step = SymbolInfoDouble(PositionGetString(POSITION_SYMBOL), SYMBOL_VOLUME_STEP);
      closeVol = MathFloor(closeVol / step) * step;
      
      if(closeVol < minLot) closeVol = minLot; // Close min at least
      
      if(trade.PositionClosePartial(ticket, closeVol))
         SendResponse("✂️ Closed " + DoubleToString(closeVol, 2) + " lots on #" + IntegerToString(ticket));
     }
  }

void TrailToBE(ulong ticket)
  {
   if(PositionSelectByTicket(ticket))
     {
      double openPrice = PositionGetDouble(POSITION_PRICE_OPEN);
      double sl = PositionGetDouble(POSITION_SL);
      int digits = (int)SymbolInfoInteger(PositionGetString(POSITION_SYMBOL), SYMBOL_DIGITS);
      
      // Add a small buffer (e.g. 10 points) to cover comms
      double buffer = 10 * SymbolInfoDouble(PositionGetString(POSITION_SYMBOL), SYMBOL_POINT);
      double newSL = (PositionGetInteger(POSITION_TYPE) == POSITION_TYPE_BUY) ? openPrice + buffer : openPrice - buffer;
      
      if(MathAbs(sl - newSL) > buffer) // Only modify if significant change
        {
         if(trade.PositionModify(ticket, NormalizeDouble(newSL, digits), PositionGetDouble(POSITION_TP)))
            SendResponse("🛡️ Moved SL to BE #" + IntegerToString(ticket));
        }
     }
  }

void ModifySL(ulong ticket, double price)
{
   if(PositionSelectByTicket(ticket)) {
       int digits = (int)SymbolInfoInteger(PositionGetString(POSITION_SYMBOL), SYMBOL_DIGITS);
       if(trade.PositionModify(ticket, NormalizeDouble(price, digits), PositionGetDouble(POSITION_TP)))
           SendResponse("✅ SL Updated #" + IntegerToString(ticket));
       else
           SendResponse("❌ SL Update Failed #" + IntegerToString(ticket));
   }
}

void ModifyTP(ulong ticket, double price)
{
   if(PositionSelectByTicket(ticket)) {
       int digits = (int)SymbolInfoInteger(PositionGetString(POSITION_SYMBOL), SYMBOL_DIGITS);
       if(trade.PositionModify(ticket, PositionGetDouble(POSITION_SL), NormalizeDouble(price, digits)))
           SendResponse("✅ TP Updated #" + IntegerToString(ticket));
       else
           SendResponse("❌ TP Update Failed #" + IntegerToString(ticket));
   }
}

//+------------------------------------------------------------------+
//| Helpers                                                          |
//+------------------------------------------------------------------+
void WriteHeartbeat()
  {
   int h = FileOpen(heartbeatFile, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h != INVALID_HANDLE) {
      FileWrite(h, TimeToString(TimeCurrent()));
      FileClose(h);
   }
  }

void SendResponse(string msg)
  {
   int h = FileOpen(responseFile, FILE_WRITE | FILE_TXT | FILE_ANSI | FILE_COMMON);
   if(h != INVALID_HANDLE) {
      FileWrite(h, msg);
      FileClose(h);
   }
  }

int CloseAllPositions()
  {
   int closed = 0;
   for(int i = PositionsTotal() - 1; i >= 0; i--) {
      ulong ticket = PositionGetTicket(i);
      if(ticket > 0 && trade.PositionClose(ticket)) closed++;
   }
   return closed;
  }
  
void LockTrading(string reason)
  {
   state.isLocked = true;
   SendResponse("⛔ " + reason);
   SaveState();
  }

void CheckDailyReset()
  {
   datetime todayStart = iTime(_Symbol, PERIOD_D1, 0);
   if(state.lastReset < todayStart) {
      state.lastReset = TimeCurrent();
      state.tradesTaken = 0;
      state.dailyPnL = 0;
      state.consecutiveLosses = 0;
      state.dailyHighEquity = AccountInfoDouble(ACCOUNT_EQUITY);
      state.isLocked = false;
      state.cooldownUntil = 0;
      // Clear alert tracker
      ArrayResize(alerts, 0);
      SaveState();
   }
  }

// --- State Persistence ---
void SaveState()
  {
   int h = FileOpen(stateFile, FILE_WRITE | FILE_BIN | FILE_COMMON);
   if(h != INVALID_HANDLE) {
      FileWriteStruct(h, state);
      FileClose(h);
   }
  }

void LoadState()
  {
   if(FileIsExist(stateFile, FILE_COMMON)) {
      int h = FileOpen(stateFile, FILE_READ | FILE_BIN | FILE_COMMON);
      if(h != INVALID_HANDLE) {
         FileReadStruct(h, state);
         FileClose(h);
      }
   } else {
      state.lastReset = 0;
      state.tradesTaken = 0;
      state.dailyPnL = 0;
      state.dailyHighEquity = AccountInfoDouble(ACCOUNT_EQUITY);
      state.isLocked = false;
   }
  }
  
void SendStatus()
  {
   double bal = AccountInfoDouble(ACCOUNT_BALANCE);
   string msg = "📊 Status: Bal " + DoubleToString(bal, 2);
   SendResponse(msg);
  }
  
void SendPositions()
{
   int total = PositionsTotal();
   if(total == 0) { SendResponse("active_positions:[]"); return; }
   
   string output = "active_positions:";
   for(int i=0; i<total; i++) {
      ulong t = PositionGetTicket(i);
      if(t > 0) {
         string sym = PositionGetString(POSITION_SYMBOL);
         long type = PositionGetInteger(POSITION_TYPE);
         double vol = PositionGetDouble(POSITION_VOLUME);
         double profit = PositionGetDouble(POSITION_PROFIT);
         double currentPrice = PositionGetDouble(POSITION_PRICE_CURRENT);
         string dir = (type == POSITION_TYPE_BUY) ? "BUY" : "SELL";
         string line = IntegerToString(t) + "," + sym + "," + dir + "," + DoubleToString(vol, 2) + "," + DoubleToString(profit, 2) + "," + DoubleToString(currentPrice, (int)SymbolInfoInteger(sym, SYMBOL_DIGITS));
         if(i > 0) output += ";";
         output += line;
      }
   }
   SendResponse(output);
}

void CaptureChart(string symbol, string tag)
{
   string filename = "SHOTS\\" + tag + "_" + TimeToString(TimeCurrent(), TIME_DATE|TIME_MINUTES) + ".png";
   StringReplace(filename, ":", "-");
   
   if(ChartScreenShot(0, filename, ScreenshotWidth, ScreenshotHeight, ALIGN_CENTER))
      Print("📸 Saved: ", filename);
   else
      Print("❌ Shot Failed: ", GetLastError());
}

void SendChartData(string symbol, int timeframe, int count)
{
   ENUM_TIMEFRAMES tf = PERIOD_M15;
   if(timeframe == 1) tf = PERIOD_M1;
   else if(timeframe == 5) tf = PERIOD_M5;
   else if(timeframe == 15) tf = PERIOD_M15;
   else if(timeframe == 30) tf = PERIOD_M30;
   else if(timeframe == 60) tf = PERIOD_H1;
   else if(timeframe == 240) tf = PERIOD_H4;
   else if(timeframe == 1440) tf = PERIOD_D1;
   else tf = (ENUM_TIMEFRAMES)timeframe;

   MqlRates rates[];
   ArraySetAsSeries(rates, true);
   int copied = CopyRates(symbol, tf, 0, count, rates);
   
   if(copied > 0)
     {
      string output = "CHART_DATA|" + symbol + "|" + IntegerToString(timeframe) + "|";
      for(int i = 0; i < copied; i++)
        {
         // Order: time,open,high,low,close
         string line = TimeToString(rates[i].time, TIME_DATE|TIME_MINUTES) + "," + 
                       DoubleToString(rates[i].open, 5) + "," + 
                       DoubleToString(rates[i].high, 5) + "," + 
                       DoubleToString(rates[i].low, 5) + "," + 
                       DoubleToString(rates[i].close, 5);
         
         if(i > 0) output += ";";
         output += line;
        }
      SendResponse(output);
     }
   else
     {
      SendResponse("❌ CHART_FAIL|" + symbol);
     }
}
