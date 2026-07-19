#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import logging
import sqlite3
import random
import string
from datetime import datetime, timedelta
from telegram import (
    Update, InlineKeyboardButton, InlineKeyboardMarkup,
    ReplyKeyboardMarkup, KeyboardButton
)
from telegram.ext import (
    Application, CommandHandler, MessageHandler, CallbackQueryHandler,
    filters, ContextTypes
)

# ==================== إعدادات البوت ====================
TOKEN = "8988233140:AAFjnHhnYOtxTuOr51YF9lRydyO2FYP31AQ"
ADMIN_ID = 7603590609
DB_FILE = "bot_database.db"

logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
    handlers=[
        logging.FileHandler("bot.log"),
        logging.StreamHandler()
    ]
)
logger = logging.getLogger(__name__)

# ==================== قاعدة البيانات ====================
def init_db():
    conn = sqlite3.connect(DB_FILE)
    c = conn.cursor()
    c.execute("""
        CREATE TABLE IF NOT EXISTS users (
            user_id INTEGER PRIMARY KEY,
            username TEXT,
            full_name TEXT,
            points INTEGER DEFAULT 0,
            referral_code TEXT UNIQUE,
            referred_by INTEGER,
            join_date TEXT,
            is_banned INTEGER DEFAULT 0
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS files (
            file_id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER,
            file_name TEXT,
            file_type TEXT,
            file_size INTEGER,
            telegram_file_id TEXT,
            upload_date TEXT,
            points_used INTEGER DEFAULT 0
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS settings (
            key TEXT PRIMARY KEY,
            value TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS codes (
            code TEXT PRIMARY KEY,
            points INTEGER,
            max_uses INTEGER,
            used_count INTEGER DEFAULT 0,
            expiry_date TEXT,
            created_by INTEGER,
            created_date TEXT
        )
    """)
    c.execute("""
        CREATE TABLE IF NOT EXISTS code_uses (
            code TEXT,
            user_id INTEGER,
            use_date TEXT,
            PRIMARY KEY (code, user_id)
        )
    """)
    defaults = {
        "upload_points_cost": "10",
        "referral_bonus": "50",
        "welcome_points": "20"
    }
    for k, v in defaults.items():
        c.execute("INSERT OR IGNORE INTO settings VALUES (?,?)", (k, v))
    conn.commit()
    conn.close()

def get_db():
    return sqlite3.connect(DB_FILE)

def get_setting(key):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT value FROM settings WHERE key=?", (key,))
    row = c.fetchone()
    conn.close()
    return row[0] if row else None

def set_setting(key, value):
    conn = get_db()
    c = conn.cursor()
    c.execute("INSERT OR REPLACE INTO settings VALUES (?,?)", (key, str(value)))
    conn.commit()
    conn.close()

def get_user(user_id):
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM users WHERE user_id=?", (user_id,))
    row = c.fetchone()
    conn.close()
    return row

def register_user(user_id, username, full_name, referred_by=None):
    conn = get_db()
    c = conn.cursor()
    ref_code = ''.join(random.choices(string.ascii_uppercase + string.digits, k=8))
    welcome_pts = int(get_setting("welcome_points") or 20)
    now = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    c.execute("""
        INSERT OR IGNORE INTO users
        (user_id, username, full_name, points, referral_code, referred_by, join_date)
        VALUES (?,?,?,?,?,?,?)
    """, (user_id, username, full_name, welcome_pts, ref_code, referred_by, now))
    conn.commit()
    conn.close()
    return ref_code

def add_points(user_id, pts):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE users SET points = points + ? WHERE user_id=?", (pts, user_id))
    conn.commit()
    conn.close()

def deduct_points(user_id, pts):
    conn = get_db()
    c = conn.cursor()
    c.execute("UPDATE users SET points = points - ? WHERE user_id=?", (pts, user_id))
    conn.commit()
    conn.close()

def get_user_files(user_id):
    # إرجاع: file_id, user_id, file_name, file_type, file_size, telegram_file_id, upload_date, points_used
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM files WHERE user_id=? ORDER BY upload_date DESC", (user_id,))
    rows = c.fetchall()
    conn.close()
    return rows

def get_all_users():
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT user_id, username, full_name, points, join_date FROM users WHERE is_banned=0")
    rows = c.fetchall()
    conn.close()
    return rows

# ==================== لوحة المفاتيح ====================
def main_keyboard(user_id):
    kb = [
        [KeyboardButton("📤 رفع ملف"), KeyboardButton("📁 ملفاتي")],
        [KeyboardButton("💰 رصيدي"), KeyboardButton("🔗 رابط الإحالة")],
        [KeyboardButton("🎟️ استخدام كود"), KeyboardButton("📊 إحصائياتي")],
    ]
    if user_id == ADMIN_ID:
        kb.append([KeyboardButton("⚙️ لوحة الإدارة")])
    return ReplyKeyboardMarkup(kb, resize_keyboard=True)

def admin_keyboard():
    kb = [
        [InlineKeyboardButton("👥 إحصائيات المستخدمين", callback_data="admin_users")],
        [InlineKeyboardButton("📁 إحصائيات الملفات",   callback_data="admin_files")],
        [InlineKeyboardButton("🎟️ إنشاء كود",          callback_data="admin_create_code")],
        [InlineKeyboardButton("📋 عرض الأكواد",        callback_data="admin_list_codes")],
        [InlineKeyboardButton("⚙️ تكلفة الرفع",        callback_data="admin_set_upload_points")],
        [InlineKeyboardButton("🎁 نقاط الإحالة",       callback_data="admin_set_referral")],
        [InlineKeyboardButton("📢 رسالة جماعية",       callback_data="admin_broadcast")],
        [InlineKeyboardButton("🔝 أكثر المستخدمين نشاطاً", callback_data="admin_top_users")],
    ]
    return InlineKeyboardMarkup(kb)

def safe(text):
    """تنظيف النص من رموز Markdown لتفادي أخطاء التنسيق"""
    if not text:
        return "بدون"
    return str(text).replace("*","").replace("_","").replace("`","").replace("[","").replace("]","")

# ==================== /start ====================
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    args = context.args
    referred_by = None

    existing = get_user(user.id)
    if not existing:
        if args:
            conn = get_db()
            c = conn.cursor()
            c.execute("SELECT user_id FROM users WHERE referral_code=?", (args[0],))
            ref_row = c.fetchone()
            conn.close()
            if ref_row and ref_row[0] != user.id:
                referred_by = ref_row[0]

        ref_code = register_user(user.id, user.username, user.full_name, referred_by)

        if referred_by:
            bonus = int(get_setting("referral_bonus") or 50)
            add_points(referred_by, bonus)
            try:
                await context.bot.send_message(
                    referred_by,
                    f"🎉 انضم مستخدم جديد عبر رابطك!\n💰 حصلت على {bonus} نقطة كمكافأة إحالة!"
                )
            except Exception:
                pass

        welcome_pts = int(get_setting("welcome_points") or 20)
        msg = (
            f"🎉 أهلاً وسهلاً {user.full_name}!\n\n"
            f"✅ تم تسجيلك بنجاح!\n"
            f"💰 حصلت على {welcome_pts} نقطة ترحيبية!\n"
            f"🔑 كودك: {ref_code}\n\n"
            f"📌 يمكنك رفع الملفات وكسب النقاط وإحالة أصدقائك!"
        )
    else:
        msg = f"👋 مرحباً مجدداً {user.full_name}!"

    await update.message.reply_text(msg, reply_markup=main_keyboard(user.id))

# ==================== معالج النصوص ====================
async def handle_text(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text = update.message.text.strip()
    user = update.effective_user

    waiting = context.user_data.get("waiting_for")

    # --- أولاً: معالجة الحالات المنتظرة ---
    if waiting == "code":
        context.user_data.pop("waiting_for", None)
        await process_code(update, context, text)
        return

    if waiting == "broadcast" and user.id == ADMIN_ID:
        context.user_data.pop("waiting_for", None)
        await do_broadcast(update, context, text)
        return

    if waiting == "upload_points" and user.id == ADMIN_ID:
        try:
            pts = int(text)
            if pts < 0:
                raise ValueError
            set_setting("upload_points_cost", pts)
            context.user_data.pop("waiting_for", None)
            await update.message.reply_text(
                f"✅ تم تحديث تكلفة الرفع إلى {pts} نقطة",
                reply_markup=main_keyboard(user.id)
            )
        except Exception:
            await update.message.reply_text("❌ أدخل رقماً صحيحاً أكبر من أو يساوي صفر")
        return

    if waiting == "referral_bonus" and user.id == ADMIN_ID:
        try:
            pts = int(text)
            if pts < 0:
                raise ValueError
            set_setting("referral_bonus", pts)
            context.user_data.pop("waiting_for", None)
            await update.message.reply_text(
                f"✅ تم تحديث نقاط الإحالة إلى {pts} نقطة",
                reply_markup=main_keyboard(user.id)
            )
        except Exception:
            await update.message.reply_text("❌ أدخل رقماً صحيحاً أكبر من أو يساوي صفر")
        return

    if waiting == "create_code" and user.id == ADMIN_ID:
        await parse_code_creation(update, context, text)
        return

    # --- ثانياً: أزرار القائمة الرئيسية ---
    if text == "📤 رفع ملف":
        pts_cost = int(get_setting("upload_points_cost") or 10)
        await update.message.reply_text(
            f"📤 أرسل الملف الذي تريد رفعه.\n"
            f"💡 تكلفة الرفع: {pts_cost} نقطة لكل ملف"
        )

    elif text == "📁 ملفاتي":
        await show_my_files(update, context)

    elif text == "💰 رصيدي":
        await show_balance(update, context)

    elif text == "🔗 رابط الإحالة":
        await show_referral(update, context)

    elif text == "📊 إحصائياتي":
        await show_stats(update, context)

    elif text == "🎟️ استخدام كود":
        context.user_data["waiting_for"] = "code"
        await update.message.reply_text("🎟️ أدخل الكود الذي تريد استخدامه:")

    elif text == "⚙️ لوحة الإدارة" and user.id == ADMIN_ID:
        await update.message.reply_text("⚙️ لوحة الإدارة:", reply_markup=admin_keyboard())

# ==================== وظائف المستخدم ====================
async def show_balance(update, context):
    user = update.effective_user
    row = get_user(user.id)
    if not row:
        await update.message.reply_text("❌ استخدم /start أولاً")
        return
    pts = row[3]
    upload_cost = int(get_setting("upload_points_cost") or 10)
    can_upload = pts // upload_cost if upload_cost > 0 else "∞"
    await update.message.reply_text(
        f"💰 رصيدك الحالي\n\n"
        f"⭐ النقاط: {pts}\n"
        f"📤 يمكنك رفع: {can_upload} ملف"
    )

async def show_my_files(update, context):
    user = update.effective_user
    row = get_user(user.id)
    if not row:
        await update.message.reply_text("❌ استخدم /start أولاً")
        return

    files_list = get_user_files(user.id)

    if not files_list:
        await update.message.reply_text(
            "📭 لم ترفع أي ملفات بعد.\n\n"
            "📤 اضغط زر رفع ملف وأرسل ملفك!"
        )
        return

    total = len(files_list)
    type_emoji = {"document": "📄", "photo": "🖼️", "video": "🎬", "audio": "🎵", "voice": "🎤"}

    # عرض الملفات على دفعات لتفادي تجاوز حد تيليغرام (4096 حرف)
    lines = [f"📁 ملفاتك المرفوعة - الإجمالي: {total} ملف", ""]

    for i, f in enumerate(files_list[:15], 1):
        # f: (file_id, user_id, file_name, file_type, file_size, telegram_file_id, upload_date, points_used)
        fname = f[2] or "بدون اسم"
        ftype = f[3] or "unknown"
        fsize = f[4] or 0
        fdate = f[6] or ""

        if fsize >= 1024 * 1024:
            size_str = f"{round(fsize / (1024*1024), 1)} MB"
        elif fsize >= 1024:
            size_str = f"{fsize // 1024} KB"
        else:
            size_str = f"{fsize} B"

        date_str = fdate[:10] if len(fdate) >= 10 else fdate
        em = type_emoji.get(ftype, "📎")

        lines.append(f"{i}. {em} {fname}")
        lines.append(f"   📅 {date_str}  |  📦 {size_str}")
        lines.append("")

    if total > 15:
        lines.append(f"... و {total - 15} ملف آخر")

    msg = "\n".join(lines)

    # تيليغرام يرفض الرسائل فوق 4096 حرف
    if len(msg) > 4000:
        msg = msg[:3990] + "\n..."

    await update.message.reply_text(msg)

async def show_referral(update, context):
    user = update.effective_user
    row = get_user(user.id)
    if not row:
        await update.message.reply_text("❌ استخدم /start أولاً")
        return

    ref_code = row[4]
    bot_info = await context.bot.get_me()
    ref_link = f"https://t.me/{bot_info.username}?start={ref_code}"
    bonus = int(get_setting("referral_bonus") or 50)

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users WHERE referred_by=?", (user.id,))
    ref_count = c.fetchone()[0]
    conn.close()

    await update.message.reply_text(
        f"🔗 رابط الإحالة الخاص بك\n\n"
        f"📎 {ref_link}\n\n"
        f"👥 عدد من أحلتهم: {ref_count}\n"
        f"🎁 مكافأة كل إحالة: {bonus} نقطة"
    )

async def show_stats(update, context):
    user = update.effective_user
    row = get_user(user.id)
    if not row:
        await update.message.reply_text("❌ استخدم /start أولاً")
        return

    files_list = get_user_files(user.id)

    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users WHERE referred_by=?", (user.id,))
    ref_count = c.fetchone()[0]
    conn.close()

    join_date = row[6][:10] if row[6] and len(row[6]) >= 10 else "غير معروف"

    await update.message.reply_text(
        f"📊 إحصائياتك\n\n"
        f"👤 الاسم: {row[2]}\n"
        f"🆔 المعرف: {user.id}\n"
        f"💰 النقاط: {row[3]}\n"
        f"📁 الملفات المرفوعة: {len(files_list)}\n"
        f"👥 الإحالات: {ref_count}\n"
        f"📅 تاريخ الانضمام: {join_date}"
    )

# ==================== رفع الملفات ====================
async def handle_file(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    row = get_user(user.id)

    if not row:
        await update.message.reply_text("❌ يجب تسجيل حسابك أولاً، استخدم /start")
        return
    if row[7]:  # is_banned
        await update.message.reply_text("🚫 حسابك محظور، تواصل مع الإدارة.")
        return

    upload_cost = int(get_setting("upload_points_cost") or 10)
    user_points = row[3]

    if user.id != ADMIN_ID and user_points < upload_cost:
        await update.message.reply_text(
            f"❌ نقاطك غير كافية!\n"
            f"💰 رصيدك: {user_points} نقطة\n"
            f"📤 تكلفة الرفع: {upload_cost} نقطة\n\n"
            f"💡 احصل على نقاط عبر الإحالة أو أكواد المكافآت!"
        )
        return

    msg = update.message
    file_obj = None
    file_name = "unknown"
    file_type = "unknown"

    if msg.document:
        file_obj  = msg.document
        file_name = file_obj.file_name or "document"
        file_type = "document"
    elif msg.photo:
        file_obj  = msg.photo[-1]
        file_name = f"photo_{datetime.now().strftime('%Y%m%d_%H%M%S')}.jpg"
        file_type = "photo"
    elif msg.video:
        file_obj  = msg.video
        file_name = getattr(file_obj, 'file_name', None) or f"video_{datetime.now().strftime('%Y%m%d_%H%M%S')}.mp4"
        file_type = "video"
    elif msg.audio:
        file_obj  = msg.audio
        file_name = getattr(file_obj, 'file_name', None) or "audio.mp3"
        file_type = "audio"
    elif msg.voice:
        file_obj  = msg.voice
        file_name = f"voice_{datetime.now().strftime('%Y%m%d_%H%M%S')}.ogg"
        file_type = "voice"

    if not file_obj:
        return

    file_size  = getattr(file_obj, 'file_size', 0) or 0
    tg_file_id = file_obj.file_id
    now        = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    cost       = upload_cost if user.id != ADMIN_ID else 0

    conn = get_db()
    c = conn.cursor()
    c.execute(
        "INSERT INTO files (user_id, file_name, file_type, file_size, telegram_file_id, upload_date, points_used) VALUES (?,?,?,?,?,?,?)",
        (user.id, file_name, file_type, file_size, tg_file_id, now, cost)
    )
    conn.commit()
    conn.close()

    if user.id != ADMIN_ID:
        deduct_points(user.id, upload_cost)
        new_pts = user_points - upload_cost
        await update.message.reply_text(
            f"✅ تم رفع الملف بنجاح!\n"
            f"📄 {file_name}\n"
            f"💰 نقاط مُستخدمة: {upload_cost}\n"
            f"⭐ رصيدك المتبقي: {new_pts} نقطة"
        )
    else:
        await update.message.reply_text(f"✅ تم رفع الملف بنجاح (إدارة)!\n📄 {file_name}")

# ==================== نظام الأكواد ====================
async def process_code(update, context, code):
    user = update.effective_user
    conn = get_db()
    c = conn.cursor()
    c.execute("SELECT * FROM codes WHERE code=?", (code,))
    row = c.fetchone()

    if not row:
        conn.close()
        await update.message.reply_text("❌ الكود غير صحيح! تحقق من الكود وأعد المحاولة.")
        return

    # التحقق من انتهاء الصلاحية
    if row[4]:
        try:
            expiry = datetime.strptime(row[4], "%Y-%m-%d %H:%M:%S")
            if datetime.now() > expiry:
                conn.close()
                await update.message.reply_text("❌ هذا الكود منتهي الصلاحية!")
                return
        except Exception:
            pass

    # التحقق من الحد الأقصى للاستخدام
    if row[2] != -1 and row[3] >= row[2]:
        conn.close()
        await update.message.reply_text("❌ تم استنفاد هذا الكود بالكامل!")
        return

    # التحقق من الاستخدام المسبق
    c.execute("SELECT 1 FROM code_uses WHERE code=? AND user_id=?", (code, user.id))
    if c.fetchone():
        conn.close()
        await update.message.reply_text("❌ لقد استخدمت هذا الكود مسبقاً!")
        return

    pts = row[1]
    c.execute("UPDATE codes SET used_count = used_count + 1 WHERE code=?", (code,))
    c.execute("INSERT INTO code_uses VALUES (?,?,?)",
              (code, user.id, datetime.now().strftime("%Y-%m-%d %H:%M:%S")))
    conn.commit()
    conn.close()

    add_points(user.id, pts)
    new_row = get_user(user.id)
    new_pts  = new_row[3] if new_row else pts
    await update.message.reply_text(
        f"🎉 تم استخدام الكود بنجاح!\n"
        f"💰 حصلت على {pts} نقطة!\n"
        f"⭐ رصيدك الآن: {new_pts} نقطة"
    )

# ==================== لوحة الإدارة ====================
async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user  = update.effective_user

    if user.id != ADMIN_ID:
        await query.answer("❌ غير مصرح لك!", show_alert=True)
        return

    await query.answer()
    data = query.data

    # -------- إحصائيات المستخدمين --------
    if data == "admin_users":
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM users")
        users_count = c.fetchone()[0] or 0
        c.execute("SELECT COUNT(*) FROM users WHERE is_banned=1")
        banned_count = c.fetchone()[0] or 0
        c.execute("SELECT SUM(points) FROM users")
        total_pts = c.fetchone()[0] or 0
        c.execute("SELECT COUNT(*) FROM users WHERE referred_by IS NOT NULL")
        referred_count = c.fetchone()[0] or 0
        c.execute("""
            SELECT user_id, username, full_name, points, join_date
            FROM users ORDER BY join_date DESC LIMIT 5
        """)
        last_users = c.fetchall()
        conn.close()

        lines = [
            "👥 احصائيات المستخدمين",
            "",
            f"📊 الاجمالي: {users_count}",
            f"✅ النشطون: {users_count - banned_count}",
            f"🚫 المحظورون: {banned_count}",
            f"🔗 عبر الاحالة: {referred_count}",
            f"⭐ اجمالي النقاط: {total_pts}",
            "",
            "اخر 5 مستخدمين انضموا:",
        ]
        for u in last_users:
            name  = safe(u[2])
            uname = safe(u[1]) if u[1] else "بدون يوزر"
            pts_u = u[3] or 0
            date  = u[4][:10] if u[4] and len(u[4]) >= 10 else "؟"
            lines.append(f"  - {name} (@{uname})")
            lines.append(f"    نقاط: {pts_u}  |  تاريخ: {date}")

        msg = "\n".join(lines)
        back_btn = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 رجوع", callback_data="admin_back")]])
        try:
            await query.edit_message_text(msg, reply_markup=back_btn)
        except Exception as e:
            logger.error(f"admin_users error: {e}")
            await context.bot.send_message(query.message.chat_id, msg, reply_markup=back_btn)

    # -------- إحصائيات الملفات --------
    elif data == "admin_files":
        conn = get_db()
        c = conn.cursor()
        c.execute("SELECT COUNT(*) FROM files")
        total_files = c.fetchone()[0] or 0
        c.execute("SELECT SUM(file_size) FROM files")
        total_size = c.fetchone()[0] or 0
        c.execute("SELECT file_type, COUNT(*) FROM files GROUP BY file_type ORDER BY COUNT(*) DESC")
        type_stats = c.fetchall()
        c.execute("""
            SELECT u.full_name, u.username, COUNT(f.file_id) as cnt
            FROM files f
            JOIN users u ON f.user_id = u.user_id
            GROUP BY f.user_id
            ORDER BY cnt DESC
            LIMIT 5
        """)
        top_uploaders = c.fetchall()
        conn.close()

        type_emoji = {"document": "📄", "photo": "🖼️", "video": "🎬", "audio": "🎵", "voice": "🎤"}

        if total_size >= 1024 * 1024:
            size_str = f"{round(total_size / (1024*1024), 2)} MB"
        else:
            size_str = f"{total_size // 1024} KB"

        lines = [
            "📁 احصائيات الملفات",
            "",
            f"📊 اجمالي الملفات: {total_files}",
            f"💾 الحجم الكلي: {size_str}",
            "",
        ]
        if type_stats:
            lines.append("حسب النوع:")
            for t in type_stats:
                em = type_emoji.get(t[0], "📎")
                lines.append(f"  {em} {t[0]}: {t[1]} ملف")
        if top_uploaders:
            lines.append("")
            lines.append("اكثر المستخدمين رفعاً:")
            for i, r in enumerate(top_uploaders, 1):
                name  = safe(r[0])
                uname = safe(r[1]) if r[1] else "بدون يوزر"
                lines.append(f"  {i}. {name} (@{uname}): {r[2]} ملف")

        msg = "\n".join(lines)
        back_btn = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 رجوع", callback_data="admin_back")]])
        try:
            await query.edit_message_text(msg, reply_markup=back_btn)
        except Exception as e:
            logger.error(f"admin_files error: {e}")
            await context.bot.send_message(query.message.chat_id, msg, reply_markup=back_btn)

    # -------- إنشاء كود --------
    elif data == "admin_create_code":
        context.user_data["waiting_for"] = "create_code"
        current_cost = get_setting("upload_points_cost") or "10"
        try:
            await query.edit_message_text(
                "🎟️ انشاء كود جديد\n\n"
                "ارسل المعلومات بالتنسيق:\n"
                "نقاط|عدد_الاستخدامات|ايام_الصلاحية\n\n"
                "مثال: 100|50|30\n"
                "  النقاط: 100\n"
                "  اقصى استخدامات: 50  (او -1 بلا حد)\n"
                "  الصلاحية: 30 يوم\n\n"
                f"تكلفة رفع ملف حالياً: {current_cost} نقطة"
            )
        except Exception as e:
            logger.error(f"admin_create_code error: {e}")

    # -------- عرض الأكواد --------
    elif data == "admin_list_codes":
        conn = get_db()
        c = conn.cursor()
        c.execute("""
            SELECT code, points, max_uses, used_count, expiry_date
            FROM codes ORDER BY created_date DESC LIMIT 10
        """)
        codes = c.fetchall()
        conn.close()

        back_btn = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 رجوع", callback_data="admin_back")]])
        if not codes:
            msg = "📋 لا توجد اكواد بعد.\n\nاضغط انشاء كود من لوحة الادارة."
        else:
            lines = ["📋 قائمة الاكواد (اخر 10)", ""]
            for co in codes:
                try:
                    is_valid = (co[4] is None or
                                datetime.strptime(co[4], "%Y-%m-%d %H:%M:%S") > datetime.now())
                except Exception:
                    is_valid = True
                status = "✅" if is_valid else "❌ منتهي"
                max_u  = "بلا حد" if co[2] == -1 else str(co[2])
                expiry = co[4][:10] if co[4] else "بلا حد"
                lines.append(f"{status}  {co[0]}")
                lines.append(f"   نقاط: {co[1]}  |  {co[3]}/{max_u}  |  {expiry}")
                lines.append("")
            msg = "\n".join(lines)

        try:
            await query.edit_message_text(msg, reply_markup=back_btn)
        except Exception as e:
            logger.error(f"admin_list_codes error: {e}")
            await context.bot.send_message(query.message.chat_id, msg, reply_markup=back_btn)

    # -------- تعديل تكلفة الرفع --------
    elif data == "admin_set_upload_points":
        context.user_data["waiting_for"] = "upload_points"
        current = get_setting("upload_points_cost")
        try:
            await query.edit_message_text(
                f"⚙️ تعديل تكلفة الرفع\n\n"
                f"القيمة الحالية: {current} نقطة\n\n"
                f"ارسل القيمة الجديدة (رقم):"
            )
        except Exception as e:
            logger.error(f"set_upload_points error: {e}")

    # -------- تعديل نقاط الإحالة --------
    elif data == "admin_set_referral":
        context.user_data["waiting_for"] = "referral_bonus"
        current = get_setting("referral_bonus")
        try:
            await query.edit_message_text(
                f"🎁 تعديل نقاط الاحالة\n\n"
                f"القيمة الحالية: {current} نقطة\n\n"
                f"ارسل القيمة الجديدة (رقم):"
            )
        except Exception as e:
            logger.error(f"set_referral error: {e}")

    # -------- رسالة جماعية --------
    elif data == "admin_broadcast":
        context.user_data["waiting_for"] = "broadcast"
        try:
            await query.edit_message_text(
                "📢 ارسل الرسالة التي تريد ارسالها لجميع المستخدمين:\n\n"
                "(يمكنك ارسال نص عادي)"
            )
        except Exception as e:
            logger.error(f"broadcast error: {e}")

    # -------- أكثر المستخدمين نشاطاً --------
    elif data == "admin_top_users":
        conn = get_db()
        c = conn.cursor()
        c.execute("""
            SELECT u.user_id, u.full_name, u.username, u.points,
                   COUNT(f.file_id) as file_count
            FROM users u
            LEFT JOIN files f ON u.user_id = f.user_id
            GROUP BY u.user_id
            ORDER BY file_count DESC, u.points DESC
            LIMIT 10
        """)
        tops = c.fetchall()
        conn.close()

        medals = ["🥇", "🥈", "🥉"]
        lines = ["🔝 اكثر المستخدمين نشاطاً", "(مرتبون حسب عدد الملفات)", ""]

        if not tops:
            lines.append("لا يوجد مستخدمون بعد.")
        else:
            for i, t in enumerate(tops, 1):
                medal = medals[i-1] if i <= 3 else f"{i}."
                name   = safe(t[1])
                uname  = safe(t[2]) if t[2] else "بدون يوزر"
                pts_t  = t[3] or 0
                files_t = t[4] or 0
                lines.append(f"{medal} {name} (@{uname})")
                lines.append(f"    ملفات: {files_t}  |  نقاط: {pts_t}")
                lines.append("")

        msg = "\n".join(lines)
        back_btn = InlineKeyboardMarkup([[InlineKeyboardButton("🔙 رجوع", callback_data="admin_back")]])
        try:
            await query.edit_message_text(msg, reply_markup=back_btn)
        except Exception as e:
            logger.error(f"admin_top_users error: {e}")
            await context.bot.send_message(query.message.chat_id, msg, reply_markup=back_btn)

    # -------- رجوع --------
    elif data == "admin_back":
        try:
            await query.edit_message_text("⚙️ لوحة الادارة:", reply_markup=admin_keyboard())
        except Exception as e:
            logger.error(f"admin_back error: {e}")
            await context.bot.send_message(query.message.chat_id, "⚙️ لوحة الادارة:", reply_markup=admin_keyboard())

# ==================== إنشاء كود ====================
async def parse_code_creation(update, context, text):
    try:
        parts = [p.strip() for p in text.split("|")]
        if len(parts) != 3:
            raise ValueError("يجب 3 قيم")
        pts      = int(parts[0])
        max_uses = int(parts[1])
        days     = int(parts[2])

        if pts <= 0:
            raise ValueError("النقاط يجب أن تكون أكبر من صفر")

        code   = ''.join(random.choices(string.ascii_uppercase + string.digits, k=10))
        expiry = (datetime.now() + timedelta(days=days)).strftime("%Y-%m-%d %H:%M:%S")
        now    = datetime.now().strftime("%Y-%m-%d %H:%M:%S")

        conn = get_db()
        c = conn.cursor()
        c.execute("""
            INSERT INTO codes (code, points, max_uses, used_count, expiry_date, created_by, created_date)
            VALUES (?,?,?,0,?,?,?)
        """, (code, pts, max_uses, expiry, update.effective_user.id, now))
        conn.commit()
        conn.close()

        context.user_data.pop("waiting_for", None)
        max_str = "بلا حد" if max_uses == -1 else str(max_uses)
        await update.message.reply_text(
            f"✅ تم انشاء الكود بنجاح!\n\n"
            f"🎟️ الكود: {code}\n"
            f"💰 النقاط: {pts}\n"
            f"👥 اقصى استخدامات: {max_str}\n"
            f"⏰ ينتهي في: {expiry[:10]}",
            reply_markup=main_keyboard(update.effective_user.id)
        )
    except Exception as e:
        logger.error(f"parse_code_creation error: {e}")
        await update.message.reply_text(
            f"❌ خطأ في التنسيق!\n\n"
            f"استخدم: نقاط|عدد_استخدامات|ايام\n"
            f"مثال: 100|50|30\n"
            f"(او -1 لعدد غير محدود)"
        )

# ==================== رسالة جماعية ====================
async def do_broadcast(update, context, text):
    all_users = get_all_users()
    sent = 0
    failed = 0
    await update.message.reply_text(f"📢 جاري الارسال الى {len(all_users)} مستخدم...")
    for u in all_users:
        try:
            await context.bot.send_message(u[0], f"📢 رسالة من الادارة:\n\n{text}")
            sent += 1
        except Exception:
            failed += 1
    await update.message.reply_text(
        f"✅ تم الارسال!\n✔️ نجح: {sent}\n❌ فشل: {failed}",
        reply_markup=main_keyboard(ADMIN_ID)
    )

# ==================== أوامر الإدارة ====================
async def add_points_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        target_id = int(context.args[0])
        pts = int(context.args[1])
        add_points(target_id, pts)
        await update.message.reply_text(f"✅ تم اضافة {pts} نقطة للمستخدم {target_id}")
        try:
            await context.bot.send_message(target_id, f"🎁 اضافت الادارة {pts} نقطة لحسابك!")
        except Exception:
            pass
    except Exception:
        await update.message.reply_text("الاستخدام: /addpoints [user_id] [points]")

async def ban_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        target_id = int(context.args[0])
        conn = get_db()
        c = conn.cursor()
        c.execute("UPDATE users SET is_banned=1 WHERE user_id=?", (target_id,))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"✅ تم حظر المستخدم {target_id}")
    except Exception:
        await update.message.reply_text("الاستخدام: /ban [user_id]")

async def unban_user_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.effective_user.id != ADMIN_ID:
        return
    try:
        target_id = int(context.args[0])
        conn = get_db()
        c = conn.cursor()
        c.execute("UPDATE users SET is_banned=0 WHERE user_id=?", (target_id,))
        conn.commit()
        conn.close()
        await update.message.reply_text(f"✅ تم رفع الحظر عن المستخدم {target_id}")
    except Exception:
        await update.message.reply_text("الاستخدام: /unban [user_id]")

async def myid_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(f"🆔 معرفك: {update.effective_user.id}")

# ==================== تشغيل البوت ====================
def main():
    init_db()
    app = Application.builder().token(TOKEN).build()

    app.add_handler(CommandHandler("start",     start))
    app.add_handler(CommandHandler("addpoints", add_points_cmd))
    app.add_handler(CommandHandler("ban",       ban_user_cmd))
    app.add_handler(CommandHandler("unban",     unban_user_cmd))
    app.add_handler(CommandHandler("myid",      myid_cmd))

    app.add_handler(CallbackQueryHandler(admin_callback))

    app.add_handler(MessageHandler(
        filters.Document.ALL | filters.PHOTO | filters.VIDEO |
        filters.AUDIO | filters.VOICE,
        handle_file
    ))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, handle_text))

    logger.info("🤖 البوت يعمل الآن...")
    app.run_polling(allowed_updates=Update.ALL_TYPES)

if __name__ == "__main__":
    main()
