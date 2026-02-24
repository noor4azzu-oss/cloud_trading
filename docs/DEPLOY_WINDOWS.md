# 💠 Cloud Trading VPS: Windows Setup Guide

**Target:** Windows VPS (Server 2019/2022)  
**Objective:** Deploy a 24/7 automated trading system controlled by Telegram.

---

## 📂 Included Files (in `scripts/`)
1.  `noor_bridge.py` - The Brain (Python script).
2.  `NoorCloudEA.mq5` - The Hands (MQL5 EA).
3.  `requirements.txt` - Python dependencies.

---

## 🚀 Step 1: Prepare Your VPS
Connect to your Windows VPS via Remote Desktop (RDP).

1.  **Install Python:**
    - Download Python from [python.org](https://www.python.org/downloads/).
    - **CRITICAL:** Check the box **"Add Python to PATH"** during installation.
    - Verify by opening Command Prompt and typing: `python --version`

2.  **Install MetaTrader 5:**
    - Download and install MT5 from your broker or MetaQuotes.
    - Log in to your trading account.
    - Enable AutoTrading (Algo Trading button ON).

---

## 🛠 Step 2: Set Up the Bridge (Python)
1.  Create a folder (e.g., `C:\Noor`).
2.  Copy `noor_bridge.py` and `requirements.txt` into it.
3.  Open Command Prompt in that folder:
    ```cmd
    cd C:\Noor
    pip install -r requirements.txt
    ```
4.  **Edit Configuration:**
    - Right-click `noor_bridge.py` -> Edit with Notepad/IDLE.
    - Replace `YOUR_TELEGRAM_BOT_TOKEN` with your bot token.
    - Save and close.

---

## 🤖 Step 3: Install the EA (MQL5)
1.  In MT5, go to **File -> Open Data Folder**.
2.  Navigate to `MQL5\Experts`.
3.  Copy `NoorCloudEA.mq5` into this folder.
4.  Restart MT5 (or right-click "Experts" in Navigator -> Refresh).
5.  **Compile:** Double-click the EA to open MetaEditor, then click **Compile**.
6.  **Attach:** Drag the EA onto a chart (e.g., XAUUSD M1).
    - Ensure "Allow Algo Trading" is checked in the EA properties.

---

## 🔗 Step 4: Go Live!
1.  In your Command Prompt (`C:\Noor`), run:
    ```cmd
    python noor_bridge.py
    ```
2.  Open Telegram and message your bot: `/status`
    - You should see: **"✅ MT5 Connection: ACTIVE"**

---

## 💡 Pro Tip: Run in Background
To keep the bridge running even if you close the terminal window:
1.  Rename `noor_bridge.py` to `noor_bridge.pyw` (optional).
2.  Or use Windows Task Scheduler to start it on boot.
