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
from telebot.types import InlineKeyboardMarkup, InlineKeyboardButton
import os
import sys
import time
import logging
import signal
import threading
from logging.handlers import RotatingFileHandler

# ═══════════════════════════════════════════════════════════════
# CONFIGURATION
# ═══════════════════════════════════════════════════════════════

TOKEN = os.environ.get("BOT_TOKEN", "YOUR_TELEGRAM_BOT_TOKEN")
ALLOWED_USER_ID = int(os.environ.get("NOOR_USER_ID", "0")) # Replace with your Telegram User ID

TRADING_SYMBOLS = ["XAUUSD", "BTCUSD", "ETHUSD", "EURUSD", "GBPUSD", "US30", "NAS100"]

appdata = os.getenv("APPDATA")
if appdata:
    MT5_FILES_PATH = os.path.join(appdata, "MetaQuotes", "Terminal", "Common", "Files")
else:
    MT5_FILES_PATH = os.environ.get(
        "MT5_FILES_PATH",
        r"C:\Users\Administrator\AppData\Roaming\MetaQuotes\Terminal\Common\Files",
    )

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

bot = telebot.TeleBot(TOKEN, parse_mode="Markdown")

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
            # TICKET,SYMBOL,DIR,VOL,PROFIT
            parts = pos.split(",")
            if len(parts) >= 5:
                ticket = parts[0]
                symbol = parts[1]
                direction = parts[2]
                vol = parts[3]
                profit = float(parts[4])
                total_pnl += profit
                
                icon = "🟢" if profit >= 0 else "🔴"
                msg += f"{icon} *{symbol}* {direction} {vol}L | ${profit:.2f}\n"
                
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

    logger.info(f"Noor Bridge v5.0 Started. Allowed User: {ALLOWED_USER_ID}")
    bot.infinity_polling(allowed_updates=["message", "callback_query"])
