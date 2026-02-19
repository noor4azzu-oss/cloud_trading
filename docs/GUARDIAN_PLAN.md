# Project: 24/7 Cloud Trading VPS - Manual Guardian

## Objective
Develop a **Telegram-Controlled Trading Interface** with a **"Guardian" EA** that enforces strict risk management to prevent emotional trading (FOMO, revenge, over-leveraging).

## Architecture
- **Control:** Telegram Bot (Python Bridge) acts as the *only* user interface.
- **Execution:** MT5 EA (Guardian) executes trades and enforces limits.
- **Logic:**
    - **Manual Entry:** User clicks [BUY] / [SELL] on Telegram.
    - **Guardian Shield:** EA rejects trade if limits are hit.
    - **Exit:** User clicks [CLOSE] or EA hits SL/TP/Trailing.

## Risk Management Rules (The Guardian)

### 1. Daily Limits
- **Max Trades:** 3-5 per day.
- **Max Daily Loss:** Hard stop at X% or $Y loss.
- **Max Daily Drawdown:** Trailing from daily high.

### 2. Monthly Protection
- **Max Monthly Loss:** Hard stop for the month.
- **Profit Lock:** If >10% gain, lock X% (don't give it back).

### 3. Trade Constraints
- **Lot Size:** Fixed max lot (no manual override).
- **Risk Per Trade:** Auto-calc lot based on % risk (1-2%).

### 4. Psychological Guardrails
- **Revenge Prevention:** Mandatory cooldown (15-30m) after a loss.
- **Streak Stop:** Lock day after X consecutive losses.
- **Equity Guard:** Hard stop if account drops X% from peak.

### 5. Time & News
- **Session Filter:** Only trade specific hours (e.g., London/NY).
- **News Filter:** Disable trading during high-impact events.

## Telegram Interface Features
- **Dashboard:** Live PnL, Daily Stats, Limit Status (e.g., "Trades Left: 2").
- **Controls:** [BUY 0.1] [SELL 0.1] [CLOSE ALL] [BREAKEVEN].
- **Settings:** Menu to Enable/Disable rules dynamically.
