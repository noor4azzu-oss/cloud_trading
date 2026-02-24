"""
💠 Noor Trading Bridge v5.0 (Live PnL + Trade Mgmt)
Connects Telegram <-> MT5 via File Exchange with Advanced UI

Features:
- Live PnL Dashboard (Auto-Updating Message)
- Interactive Trade Management (Edit SL/TP)
- Multi-Symbol Support
- Advanced Risk Management
- Smart Alerts
"""

import telebot
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton, BotCommand
import os
import sys
import time
import logging
import signal
import threading
import pandas as pd
import mplfinance as mpf
import matplotlib
matplotlib.use('Agg') # Headless mode for VPS
from io import BytesIO
from datetime import datetime
from logging.handlers import RotatingFileHandler
from dotenv import load_dotenv

# Load environment variables from .env if it exists
load_dotenv()

# ═══════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════

TOKEN = os.environ.get("BOT_TOKEN")
_user_id_str = os.environ.get("NOOR_USER_ID")
ALLOWED_USER_ID = int(_user_id_str) if _user_id_str else None

if not TOKEN or not ALLOWED_USER_ID:
    print("❌ ERROR: BOT_TOKEN and NOOR_USER_ID must be set in the .env file.")
    sys.exit(1)

TRADING_SYMBOLS = ["XAUUSD", "BTCUSD", "ETHUSD", "EURUSD", "GBPUSD", "US30", "NAS100"]

# Path detection for MT5 Common Files
appdata = os.getenv("APPDATA")
if appdata:
    # Windows standard path
    MT5_FILES_PATH = os.path.join(appdata, "MetaQuotes", "Terminal", "Common", "Files")
else:
    # Fallback/Linux/Manual path
    MT5_FILES_PATH = os.environ.get("MT5_FILES_PATH")
    if not MT5_FILES_PATH:
        # Default for Windows if APPDATA is weirdly missing
        MT5_FILES_PATH = r"C:\Users\Administrator\AppData\Roaming\MetaQuotes\Terminal\Common\Files"
        if not os.path.exists(MT5_FILES_PATH):
             # For Linux VPS, users often use a relative path or a specific home dir
             MT5_FILES_PATH = os.path.join(os.getcwd(), "mt5_files")

if not os.path.exists(MT5_FILES_PATH):
    try:
        os.makedirs(MT5_FILES_PATH, exist_ok=True)
        print(f"Created MT5 directory: {MT5_FILES_PATH}")
    except:
        print(f"Warning: Could not create/access MT5 path: {MT5_FILES_PATH}")

POLL_INTERVAL = 1.0

# ═══════════════════════════════════════════════════════════════
# LOGGING
# ═══════════════════════════════════════════════════════════════

logger = logging.getLogger("NoorBridge")
logger.setLevel(logging.INFO)
handler = logging.StreamHandler(sys.stdout)
handler.setFormatter(logging.Formatter("%(asctime)s [%(levelname)s] %(message)s"))
logger.addHandler(handler)

# ═══════════════════════════════════════════════════════════════
# TELEGRAM BOT & STATE
# ═══════════════════════════════════════════════════════════════

# Check Token
if not TOKEN:
    logger.error("❌ Invalid BOT_TOKEN. Please set it in .env or your environment variables.")
    sys.exit(1)

logger.info(f"Initializing bot with token: {TOKEN[:10]}...")
bot = telebot.TeleBot(TOKEN, parse_mode="Markdown")

# Register Bot Commands Menu
try:
    bot.set_my_commands([
        BotCommand("start", "Show the main trading terminal menu"),
        BotCommand("chart", "Generate a live chart (e.g., /chart XAUUSD 15)"),
        BotCommand("help", "Show the main trading terminal menu")
    ])
except Exception as e:
    logger.error(f"Failed to set bot commands: {e}")

# State Management
# { chat_id: { 'step': str, 'symbol': str, 'action': str, 'sl': float, 'tp': float, 'vol': float, 'mode': str } }
user_state = {}
dashboard_message_id = None # Store ID of the live dashboard message

def get_state(chat_id):
    return user_state.get(chat_id, {}).get('step')

def update_state(chat_id, **kwargs):
    if chat_id not in user_state:
        user_state[chat_id] = {}
    user_state[chat_id].update(kwargs)

def clear_state(chat_id):
    if chat_id in user_state:
        del user_state[chat_id]

# ═══════════════════════════════════════════════════════════════
# KEYBOARD MARKUPS
# ═══════════════════════════════════════════════════════════════

def main_menu_markup():
    mk = InlineKeyboardMarkup()
    mk.row(InlineKeyboardButton("🚀 New Trade", callback_data="menu_trade"))
    mk.row(InlineKeyboardButton("📊 Live Dashboard", callback_data="menu_dashboard"))
    mk.row(InlineKeyboardButton("💀 Panic Close All", callback_data="cmd_closeall"))
    return mk

def symbol_menu_markup():
    mk = InlineKeyboardMarkup()
    row = []
    for sym in TRADING_SYMBOLS:
        row.append(InlineKeyboardButton(sym, callback_data=f"sel_sym_{sym}"))
        if len(row) == 3:
            mk.row(*row)
            row = []
    if row:
        mk.row(*row)
    mk.row(InlineKeyboardButton("🔙 Cancel", callback_data="cancel"))
    return mk

def action_menu_markup(symbol):
    mk = InlineKeyboardMarkup()
    mk.row(InlineKeyboardButton(f"🟢 BUY {symbol}", callback_data="act_buy"),
           InlineKeyboardButton(f"🔴 SELL {symbol}", callback_data="act_sell"))
    mk.row(InlineKeyboardButton("🔙 Back", callback_data="menu_trade"))
    return mk

def risk_menu_markup():
    mk = InlineKeyboardMarkup()
    # Option 1: User gives SL Price -> Bot calcs Lot (Standard)
    mk.row(InlineKeyboardButton("🛡️ Calc Lot (Input SL)", callback_data="mode_calc_lot"))
    # Option 2: User gives Lot Size -> Bot calcs SL Price (New)
    mk.row(InlineKeyboardButton("⚖️ Calc SL (Input Vol)", callback_data="mode_calc_sl"))
    mk.row(InlineKeyboardButton("🔙 Back", callback_data="back_to_action"))
    return mk

def tp_skip_markup():
    mk = InlineKeyboardMarkup()
    mk.row(InlineKeyboardButton("⏭️ Skip TP (Open)", callback_data="skip_tp"))
    return mk

def alert_action_markup(ticket):
    mk = InlineKeyboardMarkup()
    mk.row(InlineKeyboardButton("✅ Close Full", callback_data=f"close_{ticket}"),
           InlineKeyboardButton("✂️ Close 50%", callback_data=f"half_{ticket}"))
    mk.row(InlineKeyboardButton("🛡️ Trail to BE", callback_data=f"be_{ticket}"),
           InlineKeyboardButton("IGNORE", callback_data="ignore_alert"))
    return mk

def edit_trade_markup(ticket):
    mk = InlineKeyboardMarkup()
    mk.row(InlineKeyboardButton(f"✏️ Edit SL", callback_data=f"editsl_{ticket}"),
           InlineKeyboardButton(f"✏️ Edit TP", callback_data=f"edittp_{ticket}"))
    mk.row(InlineKeyboardButton("❌ Close Position", callback_data=f"close_{ticket}"))
    return mk

# ═══════════════════════════════════════════════════════════════
# COMMAND & MESSAGE HANDLERS
# ═══════════════════════════════════════════════════════════════

@bot.message_handler(commands=["start", "help"])
def send_welcome(message):
    if message.from_user.id != ALLOWED_USER_ID: return
    clear_state(message.chat.id)
    msg = (
           "💠 *Noor Trading Terminal v5.1*\n\n"
           "*Commands:*\n"
           "🚀 *New Trade*: Interactive Menu\n"
           "📊 *Dashboard*: Force Live Update\n"
           "💀 *Panic Close*: Close ALL positions\n\n"
           "*Modes:*\n"
           "🛡️ *Calc Lot*: Input SL Price -> Auto Lot\n"
           "⚖️ *Calc SL*: Input Lot Size -> Auto SL\n"
    )
    bot.send_message(message.chat.id, msg, reply_markup=main_menu_markup())

# ... (callbacks) ...



@bot.message_handler(commands=["chart"])
def send_chart(message):
    if message.from_user.id != ALLOWED_USER_ID: return
    
    parts = message.text.split()
    if len(parts) < 2:
        bot.send_message(message.chat.id, "❌ Usage: `/chart [SYMBOL] [TIMEFRAME]`\nExample: `/chart XAUUSD 15`")
        return
        
    symbol = parts[1].upper()
    tf = parts[2] if len(parts) > 2 else "15" # Default 15M
    
    # Send Command to MT5: CHART|SYMBOL|TF|BARS
    # We request 60 bars for a decent chart view
    send_command_to_mt5(f"CHART|{symbol}|{tf}|60")
    bot.send_message(message.chat.id, f"📈 Requesting {symbol} {tf}m chart from MT5...")

@bot.callback_query_handler(func=lambda call: True)
def handle_query(call):
    logger.info(f"Callback: {call.data} | User: {call.from_user.id}")
    if call.from_user.id != ALLOWED_USER_ID: return
    chat_id = call.message.chat.id
    data = call.data

    try:
        # --- MENU NAV ---
        if data == "cancel":
            clear_state(chat_id)
            bot.edit_message_text("🚫 Operation Cancelled.", chat_id, call.message.message_id)
            bot.send_message(chat_id, "Main Menu:", reply_markup=main_menu_markup())

        elif data == "menu_trade":
            bot.edit_message_text("Select Symbol:", chat_id, call.message.message_id, reply_markup=symbol_menu_markup())

        elif data == "menu_dashboard":
             # Force new message by resetting ID
             global dashboard_message_id
             dashboard_message_id = None
             send_command_to_mt5("GET_POSITIONS")
             bot.answer_callback_query(call.id, "Refreshing Dashboard...")

        elif data.startswith("sel_sym_"):
            symbol = data.split("_")[2]
            update_state(chat_id, symbol=symbol, step="SELECT_ACTION")
            bot.edit_message_text(f"Trading *{symbol}*.\nChoose Action:", chat_id, call.message.message_id, reply_markup=action_menu_markup(symbol))

        elif data == "back_to_action":
            st = user_state.get(chat_id, {})
            symbol = st.get('symbol', 'Unknown')
            bot.edit_message_text(f"Trading *{symbol}*.\nChoose Action:", chat_id, call.message.message_id, reply_markup=action_menu_markup(symbol))

        # --- ACTIONS ---
        elif data in ["act_buy", "act_sell"]:
            action = "BUY" if data == "act_buy" else "SELL"
            update_state(chat_id, action=action, step="SELECT_RISK")
            bot.edit_message_text(f"Selected: *{action}*.\nRisk Strategy?", chat_id, call.message.message_id, reply_markup=risk_menu_markup())

        # --- RISK MODES ---
        elif data == "mode_calc_lot":
            update_state(chat_id, mode="CALC_LOT", step="WAITING_SL_PRICE")
            bot.send_message(chat_id, "🛡️ Enter *Stop Loss Price*:")
            bot.answer_callback_query(call.id)
            
        elif data == "mode_calc_sl":
            update_state(chat_id, mode="CALC_SL", step="WAITING_LOT_SIZE")
            bot.send_message(chat_id, "⚖️ Enter *Lot Size* (Volume):")
            bot.answer_callback_query(call.id)

        # --- TP SKIP ---
        elif data == "skip_tp":
            process_tp_value(call.message, 0.0)

        # --- COMMANDS ---
        elif data == "cmd_closeall":
            send_command_to_mt5("CLOSE_ALL")
            bot.answer_callback_query(call.id, "Sending Close All...")
            
        # --- TRADE MANAGEMENT ---
        elif data.startswith("manage_"):
            ticket = data.split("_")[1]
            bot.send_message(chat_id, f"⚙️ Managing Trade #{ticket}", reply_markup=edit_trade_markup(ticket))
            
        elif data.startswith("close_"):
            ticket = data.split("_")[1]
            send_command_to_mt5(f"CLOSE|{ticket}")
            bot.answer_callback_query(call.id, f"Closing #{ticket}...")
            
        elif data.startswith("half_"):
            ticket = data.split("_")[1]
            send_command_to_mt5(f"CLOSE_PARTIAL|{ticket}|0.5")
            bot.answer_callback_query(call.id, f"Closing 50% of #{ticket}...")
            
        elif data.startswith("be_"):
            ticket = data.split("_")[1]
            send_command_to_mt5(f"TRAIL_BE|{ticket}")
            bot.answer_callback_query(call.id, f"Moving #{ticket} SL to BE...")
            
        elif data.startswith("editsl_"):
            ticket = data.split("_")[1]
            update_state(chat_id, step="EDIT_SL", ticket=ticket)
            bot.send_message(chat_id, f"Enter New SL for #{ticket}:")
            
        elif data.startswith("edittp_"):
            ticket = data.split("_")[1]
            update_state(chat_id, step="EDIT_TP", ticket=ticket)
            bot.send_message(chat_id, f"Enter New TP for #{ticket}:")
            
        elif data == "ignore_alert":
            bot.delete_message(chat_id, call.message.message_id)

    except Exception as e:
        logger.error(f"Callback error: {e}")
        bot.send_message(chat_id, "⚠️ Error processing request.")

# --- INPUT HANDLERS ---

@bot.message_handler(func=lambda m: get_state(m.chat.id) == "WAITING_SL_PRICE")
def input_sl_price(message):
    try:
        val = float(message.text.strip())
        update_state(message.chat.id, sl=val, step="WAITING_TP")
        bot.send_message(message.chat.id, "🎯 Enter *Take Profit Price* (or click Skip):", reply_markup=tp_skip_markup())
    except ValueError:
        bot.send_message(message.chat.id, "❌ Invalid price.")

@bot.message_handler(func=lambda m: get_state(m.chat.id) == "WAITING_LOT_SIZE")
def input_lot_size(message):
    try:
        val = float(message.text.strip())
        update_state(message.chat.id, vol=val, step="WAITING_TP")
        bot.send_message(message.chat.id, "🎯 Enter *Take Profit Price* (or click Skip):", reply_markup=tp_skip_markup())
    except ValueError:
        bot.send_message(message.chat.id, "❌ Invalid lot size.")

@bot.message_handler(func=lambda m: get_state(m.chat.id) == "WAITING_TP")
def input_tp_price(message):
    try:
        val = float(message.text.strip())
        process_tp_value(message, val)
    except ValueError:
        bot.send_message(message.chat.id, "❌ Invalid price.")

@bot.message_handler(func=lambda m: get_state(m.chat.id) == "EDIT_SL")
def process_edit_sl(message):
    try:
        val = float(message.text.strip())
        ticket = user_state.get(message.chat.id, {}).get('ticket')
        send_command_to_mt5(f"MODIFY_SL|{ticket}|{val}")
        bot.send_message(message.chat.id, f"✅ SL Update Sent for #{ticket}")
        clear_state(message.chat.id)
    except:
        bot.send_message(message.chat.id, "❌ Invalid Price")

@bot.message_handler(func=lambda m: get_state(m.chat.id) == "EDIT_TP")
def process_edit_tp(message):
    try:
        val = float(message.text.strip())
        ticket = user_state.get(message.chat.id, {}).get('ticket')
        send_command_to_mt5(f"MODIFY_TP|{ticket}|{val}")
        bot.send_message(message.chat.id, f"✅ TP Update Sent for #{ticket}")
        clear_state(message.chat.id)
    except:
        bot.send_message(message.chat.id, "❌ Invalid Price")

def process_tp_value(message, tp_val):
    chat_id = message.chat.id
    st = user_state.get(chat_id, {})
    
    sl_val = st.get('sl', 0.0)
    vol_val = st.get('vol', 0.0)
    mode = st.get('mode', 'CALC_LOT')
    
    cmd = f"TRADE|{st['action']}|{st['symbol']}|{sl_val}|{tp_val}|{vol_val}|{mode}"
    send_command_to_mt5(cmd)
    
    msg = f"✅ *Command Queued:*\n{st['action']} {st['symbol']}\n"
    if mode == "CALC_LOT":
        msg += f"SL: {sl_val} -> Auto Lot (Risk %)\n"
    else:
        msg += f"Lot: {vol_val} -> Auto SL (Risk %)\n"
    msg += f"TP: {tp_val if tp_val > 0 else 'OPEN'}"
    
    bot.send_message(chat_id, msg)
    clear_state(chat_id)
    # Trigger refresh
    time.sleep(1)
    send_command_to_mt5("GET_POSITIONS")


# ═══════════════════════════════════════════════════════════════
# MT5 INTERFACE
# ═══════════════════════════════════════════════════════════════

_cmd_lock = threading.Lock()

def send_command_to_mt5(cmd):
    cmd_file = os.path.join(MT5_FILES_PATH, "command.txt")
    try:
        with _cmd_lock:
            with open(cmd_file, "w") as f:
                f.write(cmd)
        logger.info(f"Command sent: {cmd}")
    except Exception as e:
        logger.error(f"Failed to write command: {e}")

def monitor_mt5():
    response_file = os.path.join(MT5_FILES_PATH, "response.txt")
    logger.info(f"Monitoring: {response_file}")

    while True:
        try:
            if os.path.exists(response_file):
                time.sleep(0.2)
                content = ""
                try:
                    with open(response_file, "r", encoding="utf-8", errors="replace") as f:
                        content = f.read().strip()
                except:
                    time.sleep(1)
                    continue

                if content:
                    try:
                        os.remove(response_file)
                    except:
                        pass
                        
                    # Handle Reponses
                    if content.startswith("active_positions:"):
                        update_dashboard(content)
                    elif content.startswith("ALERT:"):
                        parse_and_send_alert(content)
                    elif content.startswith("RECEIPT|"):
                        parse_and_send_receipt(content)
                    elif content.startswith("CHART_DATA|"):
                        parse_and_send_chart(content)
                    elif content.startswith("❌ CHART_FAIL|"):
                        bot.send_message(ALLOWED_USER_ID, f"❌ Failed to fetch chart data: {content.split('|')[1]}")
                    else:
                        bot.send_message(ALLOWED_USER_ID, f"💠 *MT5:*\n{content}")

            time.sleep(POLL_INTERVAL)
            
        except Exception as e:
            logger.error(f"Monitor error: {e}")
            time.sleep(5)

def update_dashboard(raw_data):
    # active_positions:ticket,sym,type,vol,profit;...
    try:
        data_str = raw_data.split(":", 1)[1]
        
        if data_str == "[]" or not data_str:
            # If we don't have a dashboard message or the last one wasn't empty, send/update it
            # But if we already showed "No active positions", don't spam.
            # We can check this by storing the last state or just updating the existing message silently
            update_dashboard_message("🟢 *Live Dashboard*\n\nNo active positions.")
            return

        positions = data_str.split(";")
        total_pnl = 0.0
        
        msg = "📊 *Live Trading Dashboard*\n\n"
        
        keyboard = InlineKeyboardMarkup()
        
        for pos in positions:
            # TICKET,SYMBOL,DIR,VOL,PROFIT,CURRENT_PRICE
            parts = pos.split(",")
            if len(parts) >= 6:
                ticket = parts[0]
                symbol = parts[1]
                direction = parts[2]
                vol = parts[3]
                profit = float(parts[4])
                current_price = parts[5]
                total_pnl += profit
                
                icon = "🟢" if profit >= 0 else "🔴"
                msg += f"{icon} *{symbol}* {direction} {vol}L | ${profit:.2f} | 💰 {current_price}\n"
                
                # Add Manage Button
                # V5.1 Change: Added direct "Close X" button
                keyboard.row(
                  InlineKeyboardButton(f"⚙️ Manage {symbol}", callback_data=f"manage_{ticket}"),
                  InlineKeyboardButton("❌ Close", callback_data=f"close_{ticket}")
                )

        msg += f"\n💰 *Total PnL: ${total_pnl:.2f}*"
        msg += f"\nLast Upd: {time.strftime('%H:%M:%S')}"
        
        keyboard.add(InlineKeyboardButton("🔄 Refresh", callback_data="menu_dashboard"))
        
        update_dashboard_message(msg, keyboard)
                
    except Exception as e:
        logger.error(f"Error parsing positions: {e}")

def update_dashboard_message(text, reply_markup=None):
    global dashboard_message_id
    try:
        # If we have an existing message ID, try to edit it
        if dashboard_message_id:
            try:
                bot.edit_message_text(text, ALLOWED_USER_ID, dashboard_message_id, reply_markup=reply_markup)
                return
            except Exception as e:
                if "message is not modified" in str(e):
                    return # Content hasn't changed, ignore
                
                # If edit fails (e.g. message deleted), fall through to send new
                logger.warning(f"Edit failed (sending new): {e}")
                dashboard_message_id = None
        
        # Send new message
        sent = bot.send_message(ALLOWED_USER_ID, text, reply_markup=reply_markup)
        dashboard_message_id = sent.message_id
    except Exception as e:
        logger.error(f"Dashboard Send Error: {e}")

def parse_and_send_alert(raw_data):
    try:
        parts = raw_data.split(":")
        ticket = parts[1]
        symbol = parts[2]
        r_mult = float(parts[3])
        
        msg = (f"🚨 *PROFIT ALERT* 🚨\n"
               f"Symbol: {symbol}\n"
               f"Reward:Risk: *1:{r_mult}*\n"
               f"Ticket: #{ticket}\n")
        
        bot.send_message(ALLOWED_USER_ID, msg, reply_markup=alert_action_markup(ticket))
    except Exception as e:
        logger.error(f"Alert Parse Error: {e}")

def parse_and_send_receipt(raw_data):
    try:
        # Format: RECEIPT|SYMBOL|VOL|PROFIT|PRICE
        parts = raw_data.split("|")
        symbol = parts[1]
        vol = float(parts[2])
        profit = float(parts[3])
        price = parts[4]
        
        icon = "🟢" if profit > 0 else "🔴" if profit < 0 else "⚪️"
        result_text = "PROFIT" if profit > 0 else "LOSS" if profit < 0 else "BREAKEVEN"
        
        msg = (f"🧾 *TRADE RECEIPT* {icon}\n\n"
               f"*{symbol}* closed ({vol} Lots)\n"
               f"Price: {price}\n"
               f"Result: {result_text}\n"
               f"PnL: *${profit:.2f}*\n")
               
        bot.send_message(ALLOWED_USER_ID, msg)
    except Exception as e:
        logger.error(f"Receipt Parse Error: {e}")

def parse_and_send_chart(raw_data):
    try:
        # Format: CHART_DATA|SYMBOL|TF|time,o,h,l,c;time,o,h,l,c...
        parts = raw_data.split("|")
        symbol = parts[1]
        tf = parts[2]
        data_str = parts[3]
        
        if not data_str:
            bot.send_message(ALLOWED_USER_ID, "❌ Received empty chart data.")
            return

        candles = data_str.split(";")
        
        # Build list for pandas
        parsed_data = []
        for c in candles:
            c_parts = c.split(",")
            if len(c_parts) == 5:
                dt_str = c_parts[0]
                # Format from MT5: yyyy.mm.dd hh:mi (TIME_DATE|TIME_MINUTES)
                # Ensure we parse it correctly
                dt = datetime.strptime(dt_str, "%Y.%m.%d %H:%M")
                o = float(c_parts[1])
                h = float(c_parts[2])
                l = float(c_parts[3])
                c_close = float(c_parts[4])
                parsed_data.append([dt, o, h, l, c_close])
                
        if not parsed_data:
            return
            
        # Create DataFrame
        df = pd.DataFrame(parsed_data, columns=['Date', 'Open', 'High', 'Low', 'Close'])
        df.set_index('Date', inplace=True)
        
        # Generate Chart using mplfinance
        # We save it to a BytesIO object so we don't need to touch the disk
        buf = BytesIO()
        
        # Style customization for a clean, professional look
        mc = mpf.make_marketcolors(up='g', down='r', edge='inherit', wick='inherit', volume='in')
        s  = mpf.make_mpf_style(marketcolors=mc, gridstyle=':', figcolor='#2B2B2B', facecolor='#1E1E1E', 
                                rc={'text.color': 'white', 'axes.labelcolor': 'white', 
                                    'xtick.color': 'white', 'ytick.color': 'white'})
        
        # Plot and save to buffer
        mpf.plot(df, type='candle', style=s, title=f"{symbol} ({tf}M)",
                 savefig=dict(fname=buf, dpi=120, bbox_inches='tight'),
                 show_nontrading=False)
        
        buf.seek(0)
        
        # Send to telegram
        bot.send_photo(ALLOWED_USER_ID, photo=buf, caption=f"📈 {symbol} {tf}m Chart")
        
    except Exception as e:
        logger.error(f"Chart parse error: {e}")
        bot.send_message(ALLOWED_USER_ID, "❌ Error generating chart image.")


# ═══════════════════════════════════════════════════════════════
# MAIN
# ═══════════════════════════════════════════════════════════════

def graceful_shutdown(signum, frame):
    sys.exit(0)

if __name__ == "__main__":
    signal.signal(signal.SIGINT, graceful_shutdown)
    signal.signal(signal.SIGTERM, graceful_shutdown)

    if not TOKEN:
        logger.error("NOOR_BOT_TOKEN missing.")
        sys.exit(1)

    monitor_thread = threading.Thread(target=monitor_mt5, daemon=True)
    monitor_thread.start()
    
    # Auto-refresh loop
    def auto_refresh():
        logger.info("Dashboard auto-refresh started.")
        while True:
            try:
                time.sleep(10) # Refresh every 10s
                send_command_to_mt5("GET_POSITIONS")
            except Exception as e:
                logger.error(f"Refresh loop error: {e}")
                time.sleep(10)
            
    refresh_thread = threading.Thread(target=auto_refresh, daemon=True)
    refresh_thread.start()

    logger.info(f"🚀 Noor Bridge v5.1 Started!")
    logger.info(f"👤 Allowed User: {ALLOWED_USER_ID}")
    logger.info(f"📂 MT5 Path: {MT5_FILES_PATH}")
    
    bot.infinity_polling(allowed_updates=["message", "callback_query"])
