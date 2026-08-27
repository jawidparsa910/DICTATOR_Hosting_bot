import telebot
from telebot import types
import os
import subprocess
import time
import threading
import sqlite3
import logging
import traceback
from datetime import datetime, timedelta

logging.basicConfig(level=logging.INFO, format='%(asctime)s - %(name)s - %(levelname)s - %(message)s')
logger = logging.getLogger(__name__)

TOKEN = os.getenv("BOT_TOKEN")
if not TOKEN:
    raise RuntimeError("متغیر محیطی BOT_TOKEN تنظیم نشده است.")
bot = telebot.TeleBot(TOKEN, parse_mode="HTML")

UPLOAD_FOLDER = "uploaded_files"
DB_FILE = "bot_data.db"
os.makedirs(UPLOAD_FOLDER, exist_ok=True)

def update_db_structure():
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    
    try:
        cursor.execute('''CREATE TABLE IF NOT EXISTS files_new
                        (id INTEGER PRIMARY KEY, filename TEXT, user_id INTEGER, upload_time TIMESTAMP)''')
        
        cursor.execute('''INSERT OR IGNORE INTO files_new (id, filename, user_id, upload_time)
                         SELECT id, filename, user_id, upload_time FROM files''')
        
        cursor.execute('DROP TABLE IF EXISTS files')
        cursor.execute('ALTER TABLE files_new RENAME TO files')
        
        conn.commit()
        logger.info("انجام شد به‌روزرسانی ساختار جدول فایل‌ها با موفقیت")
    except Exception as e:
        logger.error(f"خطا در به‌روزرسانی ساختار پایگاه داده: {e}")
        conn.rollback()
    finally:
        conn.close()

def init_db():
    # ایجاد اتصال جدید بپایگاه داده
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()

    try:
        # ایجاد جدول‌ها دوباره
        cursor.execute('''CREATE TABLE IF NOT EXISTS files
                         (id INTEGER PRIMARY KEY, 
                         filename TEXT, 
                         user_id INTEGER, 
                         upload_time TIMESTAMP)''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS admins
                         (id INTEGER PRIMARY KEY, 
                         user_id INTEGER UNIQUE, 
                         added_by INTEGER, 
                         added_time TIMESTAMP)''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS banned_users
                         (id INTEGER PRIMARY KEY, 
                         user_id INTEGER UNIQUE, 
                         banned_by INTEGER, 
                         ban_time TIMESTAMP, 
                         reason TEXT)''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS force_subscribe
                         (id INTEGER PRIMARY KEY, 
                         channel_id TEXT UNIQUE, 
                         channel_username TEXT, 
                         added_by INTEGER, 
                         added_time TIMESTAMP)''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS bot_settings
                         (id INTEGER PRIMARY KEY, 
                         setting_key TEXT UNIQUE, 
                         setting_value TEXT)''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS paid_users
                         (id INTEGER PRIMARY KEY, 
                         user_id INTEGER UNIQUE, 
                         expiry_time TIMESTAMP, 
                         added_by INTEGER, 
                         added_time TIMESTAMP)''')
        
        cursor.execute('''CREATE TABLE IF NOT EXISTS users
                         (user_id INTEGER PRIMARY KEY,
                          username TEXT,
                          first_name TEXT,
                          started_at TIMESTAMP,
                          last_seen TIMESTAMP)''')

        # کانال‌های پیش‌فرض عضویت اجباری
        required_channels = [
            ('@freenetking001', '@freenetking001'),
            ('@AFG_Hacking_1387', '@AFG_Hacking_1387'),
            ('@Dectator_Bug', '@Dectator_Bug'),
            ('@Afganistan_Clan', '@Afganistan_Clan'),
        ]
        cursor.executemany(
            "INSERT OR IGNORE INTO force_subscribe (channel_id, channel_username, added_by, added_time) VALUES (?, ?, ?, ?)",
            [(channel_id, username, DEVELOPER_ID if 'DEVELOPER_ID' in globals() else 0,
              datetime.now().strftime("%Y-%m-%d %H:%M:%S"))
             for channel_id, username in required_channels]
        )
        
        # افزودن تنظیمات پیش‌فرض
        default_settings = [
            ('free_mode', 'enabled'),
            ('paid_mode', 'disabled'),
            ('bot_status', 'enabled')
        ]
        
        cursor.executemany("INSERT OR IGNORE INTO bot_settings (setting_key, setting_value) VALUES (?, ?)", default_settings)
        
        conn.commit()
        logger.info("انجام شد ایجاد پایگاه داده جدید با موفقیت")
        
    except Exception as e:
        logger.error(f"خطا در ایجاد پایگاه داده: {e}")
        conn.rollback()
    finally:
        conn.close()

init_db()

running_processes = {}
developer = "@PV_Parwani_4k"
DEVELOPER_ID = 8204959327 

def db_execute(query, params=()):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(query, params)
    conn.commit()
    conn.close()

def db_fetchone(query, params=()):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(query, params)
    result = cursor.fetchone()
    conn.close()
    return result

def db_fetchall(query, params=()):
    conn = sqlite3.connect(DB_FILE)
    cursor = conn.cursor()
    cursor.execute(query, params)
    result = cursor.fetchall()
    conn.close()
    return result

def is_admin(user_id):
    result = db_fetchone("SELECT user_id FROM admins WHERE user_id = ?", (user_id,))
    return result is not None or user_id == DEVELOPER_ID

def bot_enabled():
    result = db_fetchone("SELECT setting_value FROM bot_settings WHERE setting_key = 'bot_status'")
    return result and result[0] == 'enabled'

def is_paid_mode():
    result = db_fetchone("SELECT setting_value FROM bot_settings WHERE setting_key = 'paid_mode'")
    return result and result[0] == 'enabled'

def is_user_paid(user_id):
    if user_id == DEVELOPER_ID:
        return True
    result = db_fetchone("SELECT expiry_time FROM paid_users WHERE user_id = ?", (user_id,))
    if result:
        expiry_time = datetime.strptime(result[0], '%Y-%m-%d %H:%M:%S')
        if datetime.now() < expiry_time:
            return True
        else:
            db_execute("DELETE FROM paid_users WHERE user_id = ?", (user_id,))
    return False

def register_user(user):
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    db_execute("""INSERT INTO users (user_id, username, first_name, started_at, last_seen)
                  VALUES (?, ?, ?, ?, ?)
                  ON CONFLICT(user_id) DO UPDATE SET
                    username=excluded.username,
                    first_name=excluded.first_name,
                    last_seen=excluded.last_seen""",
              (user.id, user.username or "", user.first_name or "", now, now))


def is_banned(user_id):
    return db_fetchone("SELECT 1 FROM banned_users WHERE user_id = ?", (user_id,)) is not None


def subscription_markup():
    channels = db_fetchall("SELECT channel_id, channel_username FROM force_subscribe")
    markup = types.InlineKeyboardMarkup()
    for _, channel_username in channels:
        username = channel_username.lstrip("@")
        markup.add(types.InlineKeyboardButton(f"عضویت در {channel_username}", url=f"https://t.me/{username}"))
    markup.add(types.InlineKeyboardButton("✅ بررسی عضویت", callback_data="check_subscription"))
    return markup


def check_subscription(user_id):
    channels = db_fetchall("SELECT channel_id FROM force_subscribe")
    if not channels:
        return True
    
    for channel in channels:
        try:
            member = bot.get_chat_member(channel[0], user_id)
            if member.status not in ['member', 'administrator', 'creator', 'owner']:
                return False
        except Exception as e:
            logger.error(f"Error checking subscription: {e}")
            return False
    
    return True

def main_menu():
    markup = types.InlineKeyboardMarkup(row_width=2)

    btn_upload = types.InlineKeyboardButton("❀ بارگذاری فایل ❀", callback_data="upload", style="success")
    btn_delete = types.InlineKeyboardButton("❀ حذف فایل ❀", callback_data="delete_file", style="success")
    btn_install = types.InlineKeyboardButton("❀ دانلود کتابخانه ❀", callback_data="install_lib", style="success")
    btn_create = types.InlineKeyboardButton("❀ ایجاد بوت ❀", callback_data="make_bot", style="primary")
    btn_stop = types.InlineKeyboardButton("❀ توقف بوت ❀", callback_data="stop_one", style="success")
    btn_start = types.InlineKeyboardButton("❀ راه‌اندازی بوت ❀", callback_data="start_one", style="success")
    btn_myfiles = types.InlineKeyboardButton("❀ فایل‌های از ❀", callback_data="list_files", style="danger")
    btn_admin = types.InlineKeyboardButton("♛ پنل مدیریت ♛", callback_data="admin_panel", style="danger")
    btn_dev = types.InlineKeyboardButton("« توسعه‌دهنده » ", url=f"https://t.me/VZZDZ", style="danger")
    
    markup.add(btn_upload, btn_delete)
    markup.add(btn_install, btn_create)
    markup.add(btn_stop, btn_start)
    markup.add(btn_myfiles, btn_admin)
    markup.add(btn_dev)
    
    return markup

def admin_panel(user_id_for_panel=None):
    markup = types.InlineKeyboardMarkup(row_width=2)
    
    btn_add_admin = types.InlineKeyboardButton("➕ افزودن مدیر", callback_data="add_admin")
    btn_remove_admin = types.InlineKeyboardButton("➖ حذف مدیر", callback_data="remove_admin")
    btn_get_files = types.InlineKeyboardButton("📁 دریافت فایل‌ها", callback_data="get_files")
    btn_ban_user = types.InlineKeyboardButton("⛔ مسدودکردن کاربر", callback_data="ban_user")
    btn_unban_user = types.InlineKeyboardButton("✅ بارگذاری مسدودی کاربر", callback_data="unban_user")
    btn_stats = types.InlineKeyboardButton("📊 آمار", callback_data="stats")
    btn_add_channel = types.InlineKeyboardButton("➕ افزودن کانال", callback_data="add_channel")
    btn_remove_channel = types.InlineKeyboardButton("➖ حذف کانال", callback_data="remove_channel")
    btn_list_channels = types.InlineKeyboardButton("📋 کانال‌های عضویت", callback_data="list_channels")
    btn_stop_bot = types.InlineKeyboardButton("⛔ توقف ربات", callback_data="stop_bot")
    btn_start_bot = types.InlineKeyboardButton("🟢 راه‌اندازی ربات", callback_data="start_bot")
    btn_free_mode = types.InlineKeyboardButton("🆓 حالت رایگان", callback_data="free_mode")
    btn_paid_mode = types.InlineKeyboardButton("💳 حالت پولی", callback_data="paid_mode")
    btn_add_paid = types.InlineKeyboardButton("➕ فعال‌سازی اشتراک", callback_data="add_paid_user")
    btn_broadcast = types.InlineKeyboardButton("📣 پیام همگانی مالک", callback_data="broadcast")
    btn_back = types.InlineKeyboardButton("🔙 بازگشت", callback_data="back_main")
    
    markup.add(btn_add_admin, btn_remove_admin)
    markup.add(btn_get_files, btn_ban_user)
    markup.add(btn_unban_user, btn_stats)
    markup.add(btn_add_channel, btn_remove_channel)
    markup.add(btn_list_channels, btn_stop_bot)
    markup.add(btn_start_bot, btn_free_mode)
    markup.add(btn_paid_mode, btn_add_paid)
    if user_id_for_panel == DEVELOPER_ID:
        markup.add(btn_broadcast)
    markup.add(btn_back)
    
    return markup

def file_control_panel(filename):
    markup = types.InlineKeyboardMarkup(row_width=2)
    
    btn_edit = types.InlineKeyboardButton("🗞 ویرایش •", callback_data=f"edit_{filename}", style="danger")
    btn_toggle = types.InlineKeyboardButton("⚙️ راه‌اندازی/توقف •", callback_data=f"toggle_{filename}", style="danger")
    btn_delete = types.InlineKeyboardButton("🗑 حذف •", callback_data=f"delete_{filename}", style="danger")
    btn_download = types.InlineKeyboardButton("📥 دانلود •", callback_data=f"download_{filename}", style="success")
    btn_token = types.InlineKeyboardButton("🔑 اطنهعات التوكن •", callback_data=f"token_{filename}", style="success")
    btn_back = types.InlineKeyboardButton("🔙 بازگشت •", callback_data="back_files", style="success")
    
    markup.add(btn_edit, btn_toggle, btn_delete, btn_download, btn_token, btn_back)
    
    return markup

@bot.message_handler(commands=["start"])
def start(message):
    user_id = message.from_user.id
    register_user(message.from_user)

    if is_banned(user_id):
        bot.send_message(message.chat.id, "⛔ دسترسی شما به ربات مسدود شده است.")
        return
    
    if not bot_enabled():
        bot.send_message(message.chat.id, "⛔ ربات در حال حاضر غیبارگذاریال است. لطفاً بعداًاً دوباره تنهش کنید.")
        return
    
    if is_paid_mode() and not is_user_paid(user_id) and not is_admin(user_id):
        paid_msg = (
            "💳 شما اجازه استفاده از این بخش را ندارید.\n\n"
            "🏴‍☠ لطفاً برای خرید با توسعه‌دهنده تماس بگیرید: @VZZDZ\n\n"
            "💰 قیمت\n"
            "🏴‍☠ اشتراک روزانه: 250ریال یاز\n"
            "🏴‍☠ اشتراک هفتگی: 500ریال یاز1$دنهر\n"
            "🏴‍☠ اشتراک ماهانه: 1500ریال یاز3$دنهر\n"
            "🏴‍☠ اشتراک اسکریپت بدون رمزنگاری 100%: 2500ریال یاز5$"
        )
        markup = types.InlineKeyboardMarkup()
        btn_dev = types.InlineKeyboardButton("• توسعه‌دهنده •", url="https://t.me/VZZDZ")
        btn_channel = types.InlineKeyboardButton("• کانال توسعه‌دهنده •", url="https://t.me/teenn15")
        markup.add(btn_dev, btn_channel)
        bot.send_message(message.chat.id, paid_msg, reply_markup=markup)
        return
    
    if not check_subscription(user_id):
        channels = db_fetchall("SELECT channel_id, channel_username FROM force_subscribe")
        if channels:
            bot.send_message(message.chat.id,
                            "📢 برای استفاده از ربات، ابتدا در کانال‌های زیر عضو شوید:",
                            reply_markup=subscription_markup())
            return
    
    welcome_msg = (
        "🧸خوش آمدید در ربات میزبانی『Python Host』\n"
        "╔═══════════════════▢\n\n"
        "║ مالک 『 @PV_Parwani_4k 』🗞\n"
        "║ کانال مالک 『 @AFG_Hacking_1387 』🛒\n"
        "║ ربات PHP 『 @Dictator_Hosting_bot 』🛒\n"
        "║\n"
        "╚═══════════════════▢\n"
        "📨▢════[برای کنترل از دکمه‌ها استفاده کنید]════▢📨"
    )
    bot.send_message(
        message.chat.id,
        welcome_msg,
        reply_markup=main_menu(),
    )

@bot.callback_query_handler(func=lambda call: True)
def callback_query(call):
    data = call.data
    chat_id = call.message.chat.id
    user_id = call.from_user.id
    
    if not bot_enabled() and not data.startswith("start_bot"):
        bot.answer_callback_query(call.id, "⛔ ربات غیبارگذاریال اکنون.")
        return
    
    if not check_subscription(user_id) and not data == "check_subscription" and not is_admin(user_id):
        bot.answer_callback_query(call.id, "📢 لطفاً عضویت در کانال‌ها موردنیاز ابتدا.")
        return
    
    elif data == "broadcast":
        if user_id != DEVELOPER_ID:
            bot.answer_callback_query(call.id, "⛔ فقط مالک ربات اجازه انجام این کار را دارد.")
            return
        msg = bot.edit_message_text("📣 متن پیام همگانی را ارسال کنید:", chat_id, call.message.id)
        bot.register_next_step_handler(msg, broadcast_step)

    elif data == "add_paid_user":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        msg = bot.edit_message_text("👤 ارسال کنید شناسه کاربر لجعل حسابه مدفوع:", chat_id, call.message.id)
        bot.register_next_step_handler(msg, add_paid_user_id_step)

    elif data == "upload":
        if is_paid_mode() and not is_user_paid(user_id) and not is_admin(user_id):
            bot.answer_callback_query(call.id, "💳 این ربات فعال است بحالت پولی. لطفاً التواصل مع توسعه‌دهنده.")
            return           
        bot.edit_message_text("🗒 ارسال کنید فایل Python (.py) و آن را بارگذاری و آماده اجرا می‌کنم✅:", chat_id, call.message.id)

    elif data == "delete_file":
        msg = bot.edit_message_text("🗑 ارسال کنید نام فایل که می‌خواهید حذفه:", chat_id, call.message.id)
        bot.register_next_step_handler(msg, delete_file_step)

    elif data == "install_lib":
        msg = bot.edit_message_text("📦 ارسال کنید نام کتابخانه که می‌خواهید بارگذاریها (نمونه: requests):", chat_id, call.message.id)
        bot.register_next_step_handler(msg, install_lib_step)

    elif data == "make_bot":
        msg = bot.edit_message_text("✏️ ارسال کنید کد ربات با قالب <code>.py</code>:", chat_id, call.message.id)
        bot.register_next_step_handler(msg, make_bot_step)

    elif data == "stop_one":
        msg = bot.edit_message_text("⛔ ارسال کنید نام رباتی که می‌خواهید متوقف کنید:", chat_id, call.message.id)
        bot.register_next_step_handler(msg, stop_one_step)

    elif data == "start_one":
        msg = bot.edit_message_text("🟢 ارسال کنید نام رباتی که می‌خواهید راه‌اندازی کنید:", chat_id, call.message.id)
        bot.register_next_step_handler(msg, start_one_step)

    elif data == "list_files":
        files = [f for f in os.listdir(UPLOAD_FOLDER) if f.endswith(".py") and (is_admin(user_id) or db_fetchone("SELECT filename FROM files WHERE filename = ? AND user_id = ?", (f, user_id)))]
        if not files:
            bot.edit_message_text("📂 اکنون هیچ فایل بارگذاری‌شده‌ای وجود ندارد.", chat_id, call.message.id, reply_markup=main_menu())
            return
        
        msg = "📋 فایل‌های شما:\n\n"
        for f in files:
            status = "🟢 در حال اجرا" if f in running_processes else "🔴 متوقف"
            size = os.path.getsize(os.path.join(UPLOAD_FOLDER, f)) // 1024
            msg += f"• {f} ({size} KB) — {status}\n"
        
        markup = types.InlineKeyboardMarkup()
        for f in files:
            btn = types.InlineKeyboardButton(f"📁 {f}", callback_data=f"control_{f}")
            markup.add(btn)
        btn_back = types.InlineKeyboardButton("🔙 بازگشت", callback_data="back_main")
        markup.add(btn_back)
        
        bot.edit_message_text(msg, chat_id, call.message.id, reply_markup=markup)

    elif data == "admin_panel":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه دسترسی به پنل مدیریت.")
            return
        
        admin_msg = (
            "🧸خوش آمدید در پنل مدیریت『𝗕𝐘』\n"
            "╔═══════════════════▢\n\n"
            "║ مالک.     『 @PV_Parwani_4k 』🗞\n"
            "║ کانال مالک 『 @AFG_Hacking_1387 』🛒\n"
            "║ کانال مالک 『 @AFG_Hacking_1387 』🛒\n"
            "║\n"
            "╚═══════════════════▢\n"
            "🗞••▢══[برای کنترل از پنل مدیریت زیر استفاده کنید]══▢••🗞"
        )
        bot.edit_message_text(admin_msg, chat_id, call.message.id, reply_markup=admin_panel(user_id))

    elif data.startswith("control_"):
        filename = data.replace("control_", "")
        bot.edit_message_text(f"⚙️ تحكم در فایل: {filename}", chat_id, call.message.id, reply_markup=file_control_panel(filename))

    elif data.startswith("edit_"):
        filename = data.replace("edit_", "")
        msg = bot.edit_message_text(f"📝 ارسال کنید کد جدید فایل: {filename}", chat_id, call.message.id)
        bot.register_next_step_handler(msg, edit_file_step, filename)

    elif data.startswith("toggle_"):
        filename = data.replace("toggle_", "")
        if filename in running_processes:
            running_processes[filename].terminate()
            del running_processes[filename]
            bot.answer_callback_query(call.id, f"⛔ انجام شد توقف ربات: {filename}")
        else:
            path = os.path.join(UPLOAD_FOLDER, filename)
            if os.path.exists(path):
                p = subprocess.Popen(["python3", path])
                running_processes[filename] = p
                bot.answer_callback_query(call.id, f"🟢 انجام شد راه‌اندازی ربات: {filename}")
            else:
                bot.answer_callback_query(call.id, f"❌ فایل وجود ندارد: {filename}")
        
        bot.edit_message_reply_markup(chat_id, call.message.id, reply_markup=file_control_panel(filename))

    elif data.startswith("delete_"):
        filename = data.replace("delete_", "")
        path = os.path.join(UPLOAD_FOLDER, filename)
        if os.path.exists(path):
            if filename in running_processes:
                running_processes[filename].terminate()
                del running_processes[filename]
            os.remove(path)
            db_execute("DELETE FROM files WHERE filename = ?", (filename,))
            bot.answer_callback_query(call.id, f"🗑 انجام شد حذف فایل: {filename}")
            bot.edit_message_text(f"🗑 انجام شد حذف فایل: {filename}", chat_id, call.message.id, reply_markup=main_menu())
        else:
            bot.answer_callback_query(call.id, f"❌ فایل وجود ندارد: {filename}")

    elif data.startswith("download_"):
        filename = data.replace("download_", "")
        path = os.path.join(UPLOAD_FOLDER, filename)
        if os.path.exists(path):
            with open(path, 'rb') as f:
                bot.send_document(chat_id, f, caption=f"📥 فایل: {filename}")
            bot.answer_callback_query(call.id, f"📥 انجام شد ارسال فایل: {filename}")
        else:
            bot.answer_callback_query(call.id, f"❌ فایل وجود ندارد: {filename}")

    elif data.startswith("token_"):
        filename = data.replace("token_", "")
        bot.answer_callback_query(call.id, f"🔑 توكن ربات: {TOKEN}")

    elif data == "back_main":
        bot.edit_message_text("👋 خوش آمدید در <b>مدیر پیشرفته ربات‌ها</b>!\n\n🔽 برای کنترل از دکمه‌ها استفاده کنید:", chat_id, call.message.id, reply_markup=main_menu())

    elif data == "back_files":
        files = [f for f in os.listdir(UPLOAD_FOLDER) if f.endswith(".py") and (is_admin(user_id) or db_fetchone("SELECT filename FROM files WHERE filename = ? AND user_id = ?", (f, user_id)))]
        if not files:
            bot.edit_message_text("📂 اکنون هیچ فایل بارگذاری‌شده‌ای وجود ندارد.", chat_id, call.message.id, reply_markup=main_menu())
            return
        
        msg = "📋 فایل‌های شما:\n\n"
        for f in files:
            status = "🟢 در حال اجرا" if f in running_processes else "🔴 متوقف"
            size = os.path.getsize(os.path.join(UPLOAD_FOLDER, f)) // 1024
            msg += f"• {f} ({size} KB) — {status}\n"
        
        markup = types.InlineKeyboardMarkup()
        for f in files:
            btn = types.InlineKeyboardButton(f"📁 {f}", callback_data=f"control_{f}")
            markup.add(btn)
        btn_back = types.InlineKeyboardButton("🔙 بازگشت", callback_data="back_main")
        markup.add(btn_back)
        
        bot.edit_message_text(msg, chat_id, call.message.id, reply_markup=markup)

    elif data == "check_subscription":
        if check_subscription(user_id):
            bot.edit_message_text("✅ انجام شد عضویت در همه کانال‌ها با موفقیت!\n\nخوش آمدید در ربات:", chat_id, call.message.id, reply_markup=main_menu())
        else:
            bot.answer_callback_query(call.id, "❌ عضویت هنوز انجام نشده است عضویت در همه کانال‌ها بعداً.")

    elif data == "add_admin":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        msg = bot.edit_message_text("👨‍💻 ارسال کنید شناسه کاربر تا به‌عنوان مدیر اضافه شود:", chat_id, call.message.id)
        bot.register_next_step_handler(msg, add_admin_step)

    elif data == "remove_admin":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        admins = db_fetchall("SELECT user_id FROM admins")
        if not admins:
            bot.edit_message_text("❌ اکنون هیچ مدیری وجود ندارد.", chat_id, call.message.id, reply_markup=admin_panel(user_id))
            return
        
        markup = types.InlineKeyboardMarkup()
        for admin in admins:
            admin_id = admin[0]
            btn = types.InlineKeyboardButton(f"👨‍💻 {admin_id}", callback_data=f"remove_admin_{admin_id}")
            markup.add(btn)
        btn_back = types.InlineKeyboardButton("🔙 بازگشت", callback_data="admin_panel")
        markup.add(btn_back)
        
        bot.edit_message_text("👨‍💻 مدیری را که می‌خواهید حذف کنید انتخاب کنید:", chat_id, call.message.id, reply_markup=markup)

    elif data.startswith("remove_admin_"):
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        admin_id = int(data.replace("remove_admin_", ""))
        db_execute("DELETE FROM admins WHERE user_id = ?", (admin_id,))
        bot.answer_callback_query(call.id, f"✅ مدیر حذف شد: {admin_id}")
        bot.edit_message_text("✅ مدیر حذف شد با موفقیت", chat_id, call.message.id, reply_markup=admin_panel(user_id))

    elif data == "get_files":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        files = os.listdir(UPLOAD_FOLDER)
        if not files:
            bot.edit_message_text("❌ اکنون هیچ فایل بارگذاری‌شده‌ای وجود ندارد.", chat_id, call.message.id, reply_markup=admin_panel(user_id))
            return
        
        msg = "📁 همه فایل‌های بارگذاری‌شده:\n\n"
        for f in files:
            file_info = db_fetchone("SELECT user_id, upload_time FROM files WHERE filename = ?", (f,))
            user_info = f"کاربر: {file_info[0]}" if file_info else "کاربر ناشناس"
            upload_time = file_info[1] if file_info else "زمان نامشخص"
            size = os.path.getsize(os.path.join(UPLOAD_FOLDER, f)) // 1024
            status = "🟢 در حال اجرا" if f in running_processes else "🔴 متوقف"
            msg += f"• {f} ({size} KB) — {status} — {user_info} — {upload_time}\n"
        
        bot.edit_message_text(msg, chat_id, call.message.id, reply_markup=admin_panel(user_id))

    elif data == "ban_user":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        msg = bot.edit_message_text("⛔ ارسال کنید شناسه کاربر برای مسدودکردن:", chat_id, call.message.id)
        bot.register_next_step_handler(msg, ban_user_step)

    elif data == "unban_user":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        banned_users = db_fetchall("SELECT user_id FROM banned_users")
        if not banned_users:
            bot.edit_message_text("✅ اکنون هیچ کاربر مسدودی وجود ندارد.", chat_id, call.message.id, reply_markup=admin_panel(user_id))
            return
        
        markup = types.InlineKeyboardMarkup()
        for user in banned_users:
            user_id = user[0]
            btn = types.InlineKeyboardButton(f"👤 {user_id}", callback_data=f"unban_user_{user_id}")
            markup.add(btn)
        btn_back = types.InlineKeyboardButton("🔙 بازگشت", callback_data="admin_panel")
        markup.add(btn_back)
        
        bot.edit_message_text("👤 اختر کاربر که می‌خواهید بارگذاری مسدودیه:", chat_id, call.message.id, reply_markup=markup)

    elif data.startswith("unban_user_"):
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        user_id_unban = int(data.replace("unban_user_", ""))
        db_execute("DELETE FROM banned_users WHERE user_id = ?", (user_id_unban,))
        bot.answer_callback_query(call.id, f"✅ انجام شد بارگذاری مسدودی کاربر: {user_id_unban}")
        bot.edit_message_text("✅ انجام شد بارگذاری مسدودی با موفقیت", chat_id, call.message.id, reply_markup=admin_panel(user_id))

    elif data == "stats":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        total_files = len([f for f in os.listdir(UPLOAD_FOLDER) if f.endswith('.py')])
        total_admins = len(db_fetchall("SELECT user_id FROM admins"))
        total_banned = len(db_fetchall("SELECT user_id FROM banned_users"))
        total_channels = len(db_fetchall("SELECT channel_id FROM force_subscribe"))
        running_bots = len(running_processes)
        
        stats_msg = (
            f"📊 آمار ربات:\n\n"
            f"• 📁 فایل‌ها: {total_files}\n"
            f"• 👨‍💻 مدیران: {total_admins}\n"
            f"• ⛔ مسدودها: {total_banned}\n"
            f"• 📢 کانال‌های عضویت: {total_channels}\n"
            f"• 🤖 ربات‌های فعال: {running_bots}\n"
            f"• 💳 حالت پرداخت: {'فعال' if is_paid_mode() else 'غیبارگذاریال'}\n"
            f"• 🆓 حالت رایگان: {'فعال' if not is_paid_mode() else 'غیبارگذاریال'}\n"
            f"• 🔧 وضعیت ربات: {'فعال' if bot_enabled() else 'غیبارگذاریال'}\n"
        )
        
        bot.edit_message_text(stats_msg, chat_id, call.message.id, reply_markup=admin_panel(user_id))

    elif data == "add_channel":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        msg = bot.edit_message_text("📢 ارسال کنید شناسه کانال برای افزودن به عضویت اجباری (باید شروع شود بـ @):", chat_id, call.message.id)
        bot.register_next_step_handler(msg, add_channel_step)

    elif data == "remove_channel":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        channels = db_fetchall("SELECT channel_id, channel_username FROM force_subscribe")
        if not channels:
            bot.edit_message_text("❌ وجود ندارد کانال‌های عضویت اجباری.", chat_id, call.message.id, reply_markup=admin_panel(user_id))
            return
        
        markup = types.InlineKeyboardMarkup()
        for channel in channels:
            channel_id, channel_username = channel
            btn = types.InlineKeyboardButton(f"{channel_username}", callback_data=f"remove_channel_{channel_id}")
            markup.add(btn)
        btn_back = types.InlineKeyboardButton("🔙 بازگشت", callback_data="admin_panel")
        markup.add(btn_back)
        
        bot.edit_message_text("📢 کانالی را که می‌خواهید حذف کنید انتخاب کنید:", chat_id, call.message.id, reply_markup=markup)

    elif data.startswith("remove_channel_"):
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        channel_id = data.replace("remove_channel_", "")
        db_execute("DELETE FROM force_subscribe WHERE channel_id = ?", (channel_id,))
        bot.answer_callback_query(call.id, "✅ انجام شد حذف کانال با موفقیت")
        bot.edit_message_text("✅ انجام شد حذف کانال با موفقیت", chat_id, call.message.id, reply_markup=admin_panel(user_id))

    elif data == "list_channels":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        channels = db_fetchall("SELECT channel_id, channel_username, added_by FROM force_subscribe")
        if not channels:
            bot.edit_message_text("❌ وجود ندارد کانال‌های عضویت اجباری.", chat_id, call.message.id, reply_markup=admin_panel(user_id))
            return
        
        msg = "📢 کانال‌های عضویت انهجباری:\n\n"
        for channel in channels:
            channel_id, channel_username, added_by = channel
            msg += f"• {channel_username} (افزوده‌شده توسط: {added_by})\n"
        
        bot.edit_message_text(msg, chat_id, call.message.id, reply_markup=admin_panel(user_id))

    elif data == "stop_bot":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        db_execute("UPDATE bot_settings SET setting_value = 'disabled' WHERE setting_key = 'bot_status'")
        bot.answer_callback_query(call.id, "⛔ انجام شد توقف ربات با موفقیت")
        bot.edit_message_text("⛔ انجام شد توقف ربات با موفقیت", chat_id, call.message.id, reply_markup=admin_panel(user_id))

    elif data == "start_bot":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        db_execute("UPDATE bot_settings SET setting_value = 'enabled' WHERE setting_key = 'bot_status'")
        bot.answer_callback_query(call.id, "🟢 انجام شد راه‌اندازی ربات با موفقیت")
        bot.edit_message_text("🟢 انجام شد راه‌اندازی ربات با موفقیت", chat_id, call.message.id, reply_markup=admin_panel(user_id))

    elif data == "free_mode":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        db_execute("UPDATE bot_settings SET setting_value = 'enabled' WHERE setting_key = 'free_mode'")
        db_execute("UPDATE bot_settings SET setting_value = 'disabled' WHERE setting_key = 'paid_mode'")
        bot.answer_callback_query(call.id, "🆓 انجام شد فعال‌سازی حالت رایگان")
        bot.edit_message_text("🆓 انجام شد فعال‌سازی حالت رایگان با موفقیت", chat_id, call.message.id, reply_markup=admin_panel(user_id))

    elif data == "paid_mode":
        if not is_admin(user_id):
            bot.answer_callback_query(call.id, "⛔ شما اجازه انجام این کار را ندارید.")
            return
        
        db_execute("UPDATE bot_settings SET setting_value = 'enabled' WHERE setting_key = 'paid_mode'")
        db_execute("UPDATE bot_settings SET setting_value = 'disabled' WHERE setting_key = 'free_mode'")
        bot.answer_callback_query(call.id, "💳 انجام شد فعال‌سازی حالت پولی")
        bot.edit_message_text("💳 انجام شد فعال‌سازی حالت پولی با موفقیت", chat_id, call.message.id, reply_markup=admin_panel(user_id))

def broadcast_step(message):
    if message.from_user.id != DEVELOPER_ID:
        bot.reply_to(message, "⛔ فقط مالک ربات اجازه انجام این کار را دارد.")
        return
    if not message.text:
        bot.reply_to(message, "❌ لطفاً متن پیام را ارسال کنید.")
        return

    users = db_fetchall("SELECT user_id FROM users")
    sent = failed = 0
    for (target_id,) in users:
        try:
            bot.send_message(target_id, message.text)
            sent += 1
            time.sleep(0.04)
        except Exception as exc:
            failed += 1
            logger.warning("ارسال پیام همگانی به %s ناموفق بود: %s", target_id, exc)
    bot.reply_to(message, f"✅ پیام همگانی ارسال شد. موفق: {sent} | ناموفق: {failed}", reply_markup=admin_panel(user_id))


def add_admin_step(message):
    try:
        new_admin_id = int(message.text)
        db_execute("INSERT OR IGNORE INTO admins (user_id, added_by, added_time) VALUES (?, ?, ?)", 
                  (new_admin_id, message.from_user.id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        bot.send_message(message.chat.id, f"✅ مشرف جدید اضافه شد: {new_admin_id}", reply_markup=admin_panel())
    except ValueError:
        bot.send_message(message.chat.id, "❌ لطفاً یک شناسه معتبر، فقط شامل عدد، وارد کنید.", reply_markup=admin_panel(user_id))

def ban_user_step(message):
    try:
        user_id_ban = int(message.text)
        db_execute("INSERT OR IGNORE INTO banned_users (user_id, banned_by, ban_time, reason) VALUES (?, ?, ?, ?)", 
                  (user_id_ban, message.from_user.id, datetime.now().strftime("%Y-%m-%d %H:%M:%S"), "انجام شد توسط مدیر مسدود شد"))
        bot.send_message(message.chat.id, f"⛔ کاربر مسدود شد: {user_id_ban}", reply_markup=admin_panel())
    except ValueError:
        bot.send_message(message.chat.id, "❌ لطفاً یک شناسه معتبر، فقط شامل عدد، وارد کنید.", reply_markup=admin_panel(user_id))

def add_channel_step(message):
    channel_username = message.text.strip()
    if not channel_username.startswith('@'):
        bot.send_message(message.chat.id, "❌ شناسه کانال باید با @ شروع شود.", reply_markup=admin_panel(user_id))
        return
    
    try:
        chat = bot.get_chat(channel_username)
        db_execute("INSERT OR IGNORE INTO force_subscribe (channel_id, channel_username, added_by, added_time) VALUES (?, ?, ?, ?)", 
                  (chat.id, channel_username, message.from_user.id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
        bot.send_message(message.chat.id, f"✅ کانال اضافه شد: {channel_username}", reply_markup=admin_panel())
    except Exception as e:
        bot.send_message(message.chat.id, f"❌ خطا در افزودن کانال: {e}", reply_markup=admin_panel())

def edit_file_step(message, filename):
    new_code = message.text
    path = os.path.join(UPLOAD_FOLDER, filename)
    
    if os.path.exists(path):
        if filename in running_processes:
            running_processes[filename].terminate()
            del running_processes[filename]
        
        with open(path, "w", encoding="utf-8") as f:
            f.write(new_code)
        
        p = subprocess.Popen(["python3", path])
        running_processes[filename] = p
        
        bot.send_message(message.chat.id, f"✅ انجام شد به‌روزرسانی وراه‌اندازی فایل: {filename}", reply_markup=file_control_panel(filename))
    else:
        bot.send_message(message.chat.id, f"❌ فایل وجود ندارد: {filename}")

def delete_file_step(message):
    filename = message.text.strip()
    path = os.path.join(UPLOAD_FOLDER, filename)
    if not os.path.exists(path):
        bot.reply_to(message, "❌ فایل وجود ندارد.")
        return
    
    file_owner = db_fetchone("SELECT user_id FROM files WHERE filename = ?", (filename,))
    if not is_admin(message.from_user.id) and (not file_owner or file_owner[0] != message.from_user.id):
        bot.reply_to(message, "❌ شما اجازه حذف این فایل را ندارید.")
        return
    
    size = os.path.getsize(path) // 1024
    status = "🟢 در حال اجرا" if filename in running_processes else "🔴 متوقف"
    
    confirm = types.InlineKeyboardMarkup()
    confirm.add(types.InlineKeyboardButton("✅ تأیید حذف", callback_data=f"confirm_delete_{filename}"))
    confirm.add(types.InlineKeyboardButton("❌ لغو", callback_data="back_main"))
    
    bot.reply_to(message, f"📂 <b>{filename}</b>\nحجم: {size} KB\nوضعیت: {status}\n\nآیا می‌خواهید حذف کنید؟", reply_markup=confirm)

def install_lib_step(message):
    lib_name = message.text.strip()
    try:
        subprocess.check_call(["pip", "install", lib_name])
        bot.reply_to(message, f"📦 دانلود شد کتابخانه: {lib_name}")
    except Exception as e:
        bot.reply_to(message, f"⚠️ بارگذاری ناموفق بود کتابخانه:\n{e}")

def make_bot_step(message):
    code = message.text
    filename = f"userbot_{message.from_user.id}_{int(time.time())}.py"
    path = os.path.join(UPLOAD_FOLDER, filename)
    
    with open(path, "w", encoding="utf-8") as f:
        f.write(code)
    
    db_execute("INSERT INTO files (filename, user_id, upload_time) VALUES (?, ?, ?)",
              (filename, message.from_user.id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    
    msg = bot.reply_to(message, "⏳ در حال راه‌اندازی ربات...")
    for i in range(1, 6):
        try:
            bot.edit_message_text(f"⏳ در حال الراه‌اندازی {i*20}%", message.chat.id, msg.id)
        except:
            pass
        time.sleep(0.5)
    
    p = subprocess.Popen(["python3", path])
    running_processes[filename] = p
    
    bot.edit_message_text(f"✅ انجام شد ایجاد وراه‌اندازی ربات: {filename}", message.chat.id, msg.id, reply_markup=main_menu())

def stop_one_step(message):
    filename = message.text.strip()
    if filename in running_processes:
        running_processes[filename].terminate()
        del running_processes[filename]
        bot.reply_to(message, f"⛔ انجام شد توقف ربات: {filename}")
    else:
        bot.reply_to(message, "❌ ربات اجرا نشده یا وجود ندارد.")

def start_one_step(message):
    filename = message.text.strip()
    path = os.path.join(UPLOAD_FOLDER, filename)
    if not os.path.exists(path):
        bot.reply_to(message, "❌ فایل وجود ندارد.")
        return
    
    file_owner = db_fetchone("SELECT user_id FROM files WHERE filename = ?", (filename,))
    if not is_admin(message.from_user.id) and (not file_owner or file_owner[0] != message.from_user.id):
        bot.reply_to(message, "❌ شما اجازه راه‌اندازی این فایل را ندارید.")
        return
    
    if filename in running_processes:
        bot.reply_to(message, "⚠️ ربات در حال اجرا بالفعل.")
        return
    
    p = subprocess.Popen(["python3", path])
    running_processes[filename] = p
    bot.reply_to(message, f"🟢 انجام شد راه‌اندازی ربات: {filename}")

def add_paid_user_id_step(message):
    try:
        target_user_id = int(message.text.strip())
        msg = bot.reply_to(message, "⏳ ارسال کنید عدد ساعت‌های اشتراک (نمونه: 24):")
        bot.register_next_step_handler(msg, add_paid_user_duration_step, target_user_id)
    except ValueError:
        bot.reply_to(message, "❌ لطفاً ارسال شناسه صحيح (فقط عدد).")

def add_paid_user_duration_step(message, target_user_id):
    try:
        hours = int(message.text.strip())
        expiry_time = datetime.now() + timedelta(hours=hours)
        expiry_str = expiry_time.strftime('%Y-%m-%d %H:%M:%S')
        
        db_execute("INSERT OR REPLACE INTO paid_users (user_id, expiry_time, added_by, added_time) VALUES (?, ?, ?, ?)",
                   (target_user_id, expiry_str, message.from_user.id, datetime.now().strftime('%Y-%m-%d %H:%M:%S')))
        
        price = "نامشخص"
        if hours == 24: price = "250ریال یاز اشتراک روزانه"
        elif hours == 168: price = "500ریال یاز1$دنهر اشتراک هفتگی "
        elif hours == 720: price = "1500ریال یاز3$دنهر اشتراک ماهانه "
        elif hours > 8760: price = "2500ریال یاز5$دنهر اشتراک مادام‌العمر "
        
        bot.reply_to(message, f"✅ انجام شد فعال‌سازی عضویت برای کاربر {target_user_id} لمدت {hours} ساعت.\nپایان می‌یابد در: {expiry_str}")
        
        user_msg = (
            "✅انجام شد اشتراک حساب شما پرداخت شد با موفقیت\n"
            f"⏱مدت انهشتراک: {hours} ساعت\n"
            f"🏴‍☠قیمت: {price}"
        )
        try:
            bot.send_message(target_user_id, user_msg)
        except:
            bot.reply_to(message, "⚠️ انجام شد فعال‌سازی عضویت ولكن تعذر ارسال پیام برای کاربر (ربما قام بمسدودکردن ربات).")
            
    except ValueError:
        bot.reply_to(message, "❌ لطفاً ارسال تعداد ساعت معتبر (فقط عدد).")

@bot.message_handler(content_types=['document', 'text'])
def handle_document(message):
    try:
        logger.info(f"انجام شد دریافت پیام جدید از {message.from_user.id}")
        
        if not hasattr(message, 'document') or not message.document:
            logger.warning("پیام دریافت‌شده فایل ندارد")
            return
            
        user_id = message.from_user.id
        logger.info(f"پردازش فایل کاربر {user_id}")
        
        if not bot_enabled():
            logger.warning("انجام شد درخواست رد شد زیرا ربات غیبارگذاریال")
            bot.send_message(message.chat.id, "⛔ ربات غیبارگذاریال اکنون.")
            return
        
        if is_paid_mode() and not is_user_paid(user_id) and not is_admin(user_id):
            logger.warning(f"انجام شد درخواست رد شد زیرا ربات در حالت پولی برای کاربر {user_id}")
            paid_msg = (
                "💳 شما اجازه استفاده از این بخش را ندارید.\n\n"
                "🏴‍☠ لطفاً برای خرید با توسعه‌دهنده تماس بگیرید: @VZZDZ\n\n"
                "💰 قیمت\n"
                "🏴‍☠ روزانه: 250ریال یاز\n"
                "🏴‍☠ هفتگی: 500ریال یاز1$دنهر\n"
                "🏴‍☠ ماهانه: 1500ریال یاز3$دنهر\n"
                "🏴‍☠ سكربت بدون تشدرر 100%: 2500ریال یاز5$"
            )
            markup = types.InlineKeyboardMarkup()
            btn_dev = types.InlineKeyboardButton("• توسعه‌دهنده •", url="https://t.me/VZZDZ")
            btn_channel = types.InlineKeyboardButton("• کانال توسعه‌دهنده •", url="https://t.me/w_2_2_8")
            markup.add(btn_dev, btn_channel)
            bot.send_message(message.chat.id, paid_msg, reply_markup=markup)
            return
        
        if not check_subscription(user_id):
            logger.warning(f"کاربر {user_id} عضو نیست در کانال‌ها موردنیاز")
            channels = db_fetchall("SELECT channel_id, channel_username FROM force_subscribe")
            if channels:
                bot.send_message(message.chat.id,
                              "📢 برای استفاده از ربات، ابتدا در کانال‌های زیر عضو شوید:",
                              reply_markup=subscription_markup())
            return
        
        document = message.document
        logger.info(f"در حال پردازش فایل: {document.file_name}")
        
        if not document.file_name.endswith('.py'):
            logger.warning(f"انجام شد رفض فایل با پسوند پشتیبانی‌نشده: {document.file_name}")
            bot.reply_to(message, "❌ لطفاً فقط فایل پایتون را بارگذاری کنید (امتداد .py)")
            return
        
        try:
            file_info = bot.get_file(document.file_id)
            logger.info(f"انجام شد دریافت اطنهعات فایل: {file_info.file_path}")
            
            file_path = os.path.join(UPLOAD_FOLDER, document.file_name)
            counter = 1
            original_name = document.file_name
            
            while os.path.exists(file_path):
                name, ext = os.path.splitext(original_name)
                document.file_name = f"{name}_{counter}{ext}"
                file_path = os.path.join(UPLOAD_FOLDER, document.file_name)
                counter += 1
            
            logger.info(f"در حال بارگذاری فایل در: {file_path}")
            downloaded = bot.download_file(file_info.file_path)
            
            with open(file_path, "wb") as f:
                f.write(downloaded)
            
            logger.info("انجام شد ذخیره فایل با موفقیت")
            
            db_execute("INSERT INTO files (filename, user_id, upload_time) VALUES (?, ?, ?)",
                     (document.file_name, user_id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
            
            bot.reply_to(message, f"📁 انجام شد بارگذاری فایل: {document.file_name}")
            
            if document.file_name.endswith(".py"):
                if document.file_name in running_processes:
                    logger.info(f"توقف فرآیند قبلی فایل: {document.file_name}")
                    running_processes[document.file_name].terminate()
                    del running_processes[document.file_name]
                
                logger.info(f"راه‌اندازی فایل: {file_path}")
                p = subprocess.Popen(["python", file_path], 
                                  stdout=subprocess.PIPE, 
                                  stderr=subprocess.PIPE)
                running_processes[document.file_name] = p
                logger.info(f"فرآیند شروع شد با موفقیت (PID: {p.pid})")
                
                bot.reply_to(message, f"✅ انجام شد راه‌اندازی ربات: {document.file_name}", 
                           reply_markup=file_control_panel(document.file_name))
            
            if user_id != DEVELOPER_ID:
                buttons = types.InlineKeyboardMarkup()
                buttons.add(
                    types.InlineKeyboardButton("🗑 حذف فایل", callback_data=f"dev_delete_{document.file_name}_{user_id}"),
                    types.InlineKeyboardButton("⛔ مسدودکردن کاربر", callback_data=f"dev_ban_{user_id}"),
                    types.InlineKeyboardButton("⛔ توقف ربات", callback_data=f"dev_stop_{document.file_name}")
                )
                
                file_size = os.path.getsize(file_path) // 1024
                status = "🟢 در حال اجرا" if document.file_name in running_processes else "🔴 متوقف"
                user_info = f"@{message.from_user.username}" if message.from_user.username else f"{message.from_user.first_name} ({user_id})"
                
                bot.send_message(
                    DEVELOPER_ID,
                    f"📤 انجام شد بارگذاری فایل جدید!\n\n"
                    f"• نام فایل: {document.file_name}\n"
                    f"• حجم: {file_size} KB\n"
                    f"• وضعیت: {status}\n"
                    f"• از: {user_info}",
                    reply_markup=buttons
                )
                logger.info("انجام شد ارسال اعنهن برای توسعه‌دهنده")
                
        except Exception as e:
            logger.error(f"خطایی رخ داد هنگام پردازش فایل: {str(e)}", exc_info=True)
            bot.reply_to(message, f"❌ خطایی رخ داد هنگام پردازش فایل: {str(e)}")
            
    except Exception as e:
        logger.critical(f"خطا غیرازتظره: {str(e)}", exc_info=True)
        bot.reply_to(message, "❌ خطایی رخ داد غیرازتظره. لطفاً بعداًاً دوباره تنهش کنید.")
        
        if 'DEVELOPER_ID' in globals():
            bot.send_message(DEVELOPER_ID, f"⚠️ خطا در پردازش فایل:\n{str(e)}\n\n{str(traceback.format_exc())}")

if __name__ == "__main__":
    logger.info("🚀 ربات اکنون فعال است...")
    bot.infinity_polling(timeout=10, long_polling_timeout=5)