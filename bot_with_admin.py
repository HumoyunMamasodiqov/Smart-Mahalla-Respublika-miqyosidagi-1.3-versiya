# bot_with_admin.py
import logging
import json
import os
import asyncio
import threading
import secrets
from datetime import datetime, timedelta
from telegram import InlineKeyboardButton, InlineKeyboardMarkup, Update
from telegram.ext import ApplicationBuilder, CommandHandler, CallbackQueryHandler, ContextTypes
from flask import Flask, render_template, request, jsonify, session, redirect, url_for, send_file
from functools import wraps
from werkzeug.security import generate_password_hash, check_password_hash
import csv
import io

# Logger sozlamalari
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s", 
    level=logging.INFO
)
logger = logging.getLogger(__name__)

# Ma'lumotlar bazasi fayllari
DATA_FILE = "data.json"
ADMINS_FILE = "admins.json"
SETTINGS_FILE = "settings.json"
ACTIVITY_FILE = "activity.json"

# Thread safety uchun lock
import threading
file_lock = threading.Lock()

# Ma'lumotlarni yuklash funksiyalari (thread-safe)
def load_data():
    with file_lock:
        try:
            if os.path.exists(DATA_FILE):
                with open(DATA_FILE, 'r', encoding='utf-8') as f:
                    data = json.load(f)
                    print(f"📊 Ma'lumotlar yuklandi: {len(data)} ta viloyat")
                    return data
            else:
                print("🆕 Yangi ma'lumotlar bazasi yaratildi")
                initial_data = {}
                save_data(initial_data)
                return initial_data
        except Exception as e:
            print(f"❌ Ma'lumotlarni yuklashda xato: {e}")
            return {}

def save_data(data):
    with file_lock:
        try:
            with open(DATA_FILE, 'w', encoding='utf-8') as f:
                json.dump(data, f, ensure_ascii=False, indent=2)
            print(f"💾 Ma'lumotlar saqlandi: {len(data)} ta viloyat")
            return True
        except Exception as e:
            print(f"❌ Ma'lumotlarni saqlashda xato: {e}")
            return False

def load_admins():
    with file_lock:
        try:
            if os.path.exists(ADMINS_FILE):
                with open(ADMINS_FILE, 'r', encoding='utf-8') as f:
                    return json.load(f)
            else:
                default_admins = {
                    "smartmahalla": {
                        "password": generate_password_hash("SmartMahalla1.0v"),
                        "role": "super_admin",
                        "email": "admin@mahallah.uz",
                        "phone": "+998933320335",
                        "created_at": datetime.now().isoformat(),
                        "last_login": None,
                        "is_active": True
                    }
                }
                save_admins(default_admins)
                return default_admins
        except Exception as e:
            print(f"❌ Adminlarni yuklashda xato: {e}")
            return {}

def save_admins(admins):
    with file_lock:
        try:
            with open(ADMINS_FILE, 'w', encoding='utf-8') as f:
                json.dump(admins, f, ensure_ascii=False, indent=2)
            return True
        except Exception as e:
            print(f"❌ Adminlarni saqlashda xato: {e}")
            return False

# ... (qolgan load/save funksiyalari ham shu tartibda file_lock qo'shing)

# Flask admin panel
app = Flask(__name__)
app.secret_key = os.environ.get('SECRET_KEY', 'smart-mahallah-secret-key-2024')
app.config['SESSION_TYPE'] = 'filesystem'

# ... (qolgan Flask code o'zgarmaydi)

# Telegram bot qismi - alohida funksiya
def get_viloyatlar():
    DATA = load_data()
    return list(DATA.keys())

async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    text = f"👋 Assalomu alaykum, {user.first_name}!\n\n🏛️ *Smart Mahalla* botiga xush kelibsiz!\n\nViloyatingizni tanlang:"
    keyboard = []
    for v in get_viloyatlar():
        keyboard.append([InlineKeyboardButton(f"🏛️ {v}", callback_data=f"VIL|{v}")])
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text(text, reply_markup=reply_markup, parse_mode="Markdown")

async def button_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    DATA = load_data()
    query = update.callback_query
    await query.answer()
    data = query.data
    parts = data.split("|")

    if parts[0] == "VIL":
        viloyat = parts[1]
        tumans = list(DATA.get(viloyat, {}).get('tumanlar', {}).keys())
        if not tumans:
            keyboard = [[InlineKeyboardButton("🔙 Bosh sahifa", callback_data="BACK|HOME")]]
            await query.edit_message_text(
                f"❌ *{viloyat}* uchun hozircha tumanlar mavjud emas.",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
            return
        
        keyboard = []
        for t in tumans:
            mahalla_count = len(DATA[viloyat]['tumanlar'][t]['mfylar'])
            button_text = f"📍 {t} ({mahalla_count})"
            keyboard.append([InlineKeyboardButton(button_text, callback_data=f"TUM|{viloyat}|{t}")])
        
        keyboard.append([InlineKeyboardButton("🔙 Bosh sahifa", callback_data="BACK|HOME")])
        
        await query.edit_message_text(
            text=f"🏛️ *{viloyat}*\n\n📍 Tumanlardan birini tanlang:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif parts[0] == "TUM":
        if len(parts) < 3:
            await query.edit_message_text("❌ Nimadir xato bo'ldi.")
            return
        viloyat, tuman = parts[1], parts[2]
        mahallalar = list(DATA.get(viloyat, {}).get('tumanlar', {}).get(tuman, {}).get('mfylar', {}).keys())
        
        if not mahallalar:
            keyboard = [
                [InlineKeyboardButton("🔙 Tumanlar", callback_data=f"VIL|{viloyat}")],
                [InlineKeyboardButton("🏠 Bosh sahifa", callback_data="BACK|HOME")]
            ]
            await query.edit_message_text(
                f"❌ *{tuman}* uchun hozircha mahallalar mavjud emas.",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )
            return

        keyboard = []
        for m in mahallalar:
            user_count = DATA[viloyat]['tumanlar'][tuman]['mfylar'][m].get('foydalanuvchilar_soni', '0')
            button_text = f"🏘️ {m} ({user_count})"
            keyboard.append([InlineKeyboardButton(button_text, callback_data=f"MAH|{viloyat}|{tuman}|{m}")])
        
        keyboard.append([InlineKeyboardButton("🔙 Viloyatlar", callback_data=f"VIL|{viloyat}")])
        keyboard.append([InlineKeyboardButton("🏠 Bosh sahifa", callback_data="BACK|HOME")])
        
        await query.edit_message_text(
            text=f"📍 *{viloyat} - {tuman}*\n\n🏘️ Mahallalardan birini tanlang:",
            reply_markup=InlineKeyboardMarkup(keyboard),
            parse_mode="Markdown"
        )

    elif parts[0] == "MAH":
        if len(parts) < 4:
            await query.edit_message_text("❌ Nimadir xato bo'ldi.")
            return
        viloyat, tuman, mahalla = parts[1], parts[2], parts[3]
        info = DATA.get(viloyat, {}).get('tumanlar', {}).get(tuman, {}).get('mfylar', {}).get(mahalla)
        
        if not info:
            await query.edit_message_text(f"❌ {mahalla} uchun ma'lumot topilmadi.")
            return

        out = f"📍 *{viloyat} - {tuman}*\n"
        out += f"🏘️ *{mahalla}*\n\n"
        
        xodimlar = info.get('xodimlar', {})
        for lavozim, malumot in xodimlar.items():
            if malumot.get('ism'):
                lavozim_nomi = lavozim.replace('_', ' ').title()
                out += f"*{lavozim_nomi}:*\n"
                out += f"👤 {malumot['ism']}\n"
                if malumot.get('telefon'):
                    out += f"📞 {malumot['telefon']}\n"
                if malumot.get('email'):
                    out += f"📧 {malumot['email']}\n"
                out += "\n"

        out += f"\n🕐 {datetime.now().strftime('%H:%M')}"

        keyboard = [
            [InlineKeyboardButton("🔙 Mahallalar", callback_data=f"TUM|{viloyat}|{tuman}")],
            [InlineKeyboardButton("🔙 Tumanlar", callback_data=f"VIL|{viloyat}")],
            [InlineKeyboardButton("🏠 Bosh sahifa", callback_data="BACK|HOME")]
        ]
        await query.edit_message_text(out, parse_mode="Markdown", reply_markup=InlineKeyboardMarkup(keyboard))

    elif parts[0] == "BACK":
        if parts[1] == "HOME":
            keyboard = []
            for v in get_viloyatlar():
                keyboard.append([InlineKeyboardButton(f"🏛️ {v}", callback_data=f"VIL|{v}")])
            await query.edit_message_text(
                "👋 *Smart Mahalla* botiga xush kelibsiz!\n\n🏛️ Viloyatingizni tanlang:",
                reply_markup=InlineKeyboardMarkup(keyboard),
                parse_mode="Markdown"
            )

async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    help_text = """
🤖 *Smart Mahalla Bot*

*Buyruqlar:*
/start - Botni ishga tushirish
/help - Yordam
/stats - Statistika

*Maʼlumotlar:*
• Viloyat -> Tuman -> Mahalla
• MFY xodimlari va telefon raqamlari
• Foydalanuvchilar soni

📍 *Ishlatish:* Viloyat -> Tuman -> Mahalla tanlang
    """
    await update.message.reply_text(help_text, parse_mode="Markdown")

async def stats_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    DATA = load_data()
    stats = calculate_stats(DATA)
    
    stats_text = f"""
📊 *Smart Mahallah Statistika*

🏛️ *Viloyatlar/Shaharlar:* {stats['total_regions']} ta
📍 *Tumanlar:* {stats['total_districts']} ta
🏘️ *Mahallalar:* {stats['total_neighborhoods']} ta
👨‍💼 *Xodimlar:* {stats['total_staff']} ta

🔄 *Soʻngi yangilanish:* {datetime.now().strftime("%d.%m.%Y %H:%M")}
    """
    await update.message.reply_text(stats_text, parse_mode="Markdown")

# Botni ishga tushirish - YANGI USUL
def run_bot():
    BOT_TOKEN = os.environ.get('BOT_TOKEN', "7953323094:AAE81rkkc8oAb5tp8W2dTCLJy55NRxlm_rs")
    
    try:
        # Yangi event loop yaratish
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        
        app_bot = ApplicationBuilder().token(BOT_TOKEN).build()
        app_bot.add_handler(CommandHandler("start", start))
        app_bot.add_handler(CommandHandler("help", help_command))
        app_bot.add_handler(CommandHandler("stats", stats_command))
        app_bot.add_handler(CallbackQueryHandler(button_handler))

        print("🤖 Smart Mahallah Bot ishga tushdi...")
        
        # Botni ishga tushirish
        app_bot.run_polling()
    except Exception as e:
        print(f"❌ Bot xatosi: {e}")

# Asosiy funksiya - YANGI VERSIYA
def main():
    # Kerakli papkalarni yaratish
    for folder in ['templates', 'backups', 'exports']:
        if not os.path.exists(folder):
            os.makedirs(folder)
    
    print("🚀 Dasturni ishga tushiramiz...")
    
    # Botni alohida PROCESSda ishga tushirish (thread emas)
    import multiprocessing
    
    def start_bot():
        run_bot()
    
    # Botni alohida processda ishga tushirish
    bot_process = multiprocessing.Process(target=start_bot)
    bot_process.daemon = True
    bot_process.start()
    
    print("🌐 Admin panel http://localhost:5000/admin da ishga tushdi")
    print("🔐 Login: smartmahalla, Parol: SmartMahalla1.0v")
    print("🤖 Bot ishga tushirildi")
    print("📊 Ma'lumotlar bazasi yuklandi")
    
    # Flask serverni ishga tushirish
    port = int(os.environ.get('PORT', 5000))
    app.run(host='0.0.0.0', port=port, debug=False, use_reloader=False)

if __name__ == "__main__":
    main()