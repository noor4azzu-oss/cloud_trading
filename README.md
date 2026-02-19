# Noor Trading Bridge & Guardian EA

A powerful, interactive trading system that connects **Telegram** to **MetaTrader 5 (MT5)**. Manage your trades, monitor live PnL, and enforce strict risk management rules directly from your phone.

![Status](https://img.shields.io/badge/Status-Production--Ready-brightgreen)
![License](https://img.shields.io/badge/License-MIT-blue)
![Version](https://img.shields.io/badge/Version-5.1-orange)

## 💠 Features

### 🐍 Python Bridge (Telegram Interface)
- **Live PnL Dashboard**: Auto-updating summary of all open positions.
- **Interactive Trade Management**: 
  - Open new trades (Market orders).
  - Edit Stop Loss (SL) and Take Profit (TP).
  - Close positions partially (50%) or fully.
  - Move SL to Break-Even (BE).
- **Advanced Risk Calculator**:
  - **🛡️ Mode 1 (Calc Lot)**: Input SL price → Bot calculates lot size based on % risk.
  - **⚖️ Mode 2 (Calc SL)**: Input lot size → Bot calculates SL price based on % risk.

### 📈 MetaTrader 5 Expert Advisor (Guardian EA)
- **Hard-Coded Risk Management**:
  - Max daily trades and daily loss limits.
  - Trailing Drawdown protection.
  - Psychological cooldown after losing trades.
- **Automated Actions**:
  - Global Trailing Stop.
  - Profit alerts at specific R:R milestones (e.g., 1:1.2).
  - Automatic screenshots on entry and exit.

---

## 🚀 Setup Guide

### 1. Telegram Bot Setup
1. Message [@BotFather](https://t.me/botfather) on Telegram.
2. Create a new bot and copy the **API Token**.
3. Get your **Telegram User ID** (use [@userinfobot](https://t.me/userinfobot)).

### 2. MetaTrader 5 Configuration
1. Open MT5.
2. Go to `Tools` -> `Options` -> `Expert Advisors`.
3. Enable **"Allow Algorithmic Trading"** and **"Allow DLL imports"**.
4. Copy `mt5/NoorGuardianEA.mq5` into your MT5 `Experts` folder.
5. Compile and attach it to a chart (any symbol, any timeframe).

### 3. Python Bridge Installation
1. Ensure you have Python 3.8+ installed.
2. Install dependencies:
   ```bash
   pip install -r bridge/requirements.txt
   ```
3. Set your environment variables (recommended) or edit the placeholders in `bridge/noor_bridge.py`:
   - `BOT_TOKEN`: Your Telegram Bot Token.
   - `NOOR_USER_ID`: Your Telegram User ID.

### 4. Running the System
1. Start the Python bridge:
   ```bash
   python bridge/noor_bridge.py
   ```
2. Your Telegram bot will now respond to commands. Type `/start` to see the menu.

---

## 🛠️ Configuration

### MetaTrader 5 (EA Inputs)
- **RiskPerTrade**: % of balance to risk per trade.
- **MaxDailyLossPercent**: Stop trading if daily loss hits this %.
- **UseTrailingStop**: Enable/Disable global trailing.

### Python Bridge (noor_bridge.py)
- **TRADING_SYMBOLS**: List of symbols you want to trade (e.g., XAUUSD, BTCUSD).
- **MT5_FILES_PATH**: The bridge communicates via files. Ensure this points to your MT5 Common Files folder.

---

## ⚠️ Disclaimer
Trading carries significant risk. This software is for educational purposes. Use it on a demo account first. The authors are not responsible for any financial losses.

## 📄 License
This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.
