# ═══════════════════════════════════════════════════════════════
#  main.py  —  🚀 Bot Entry Point
# ═══════════════════════════════════════════════════════════════

import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    ApplicationBuilder, CommandHandler, CallbackQueryHandler,
    MessageHandler, ChatJoinRequestHandler,
    ChatMemberHandler, filters, ContextTypes,
)
from telegram.error import TelegramError

import config
from database import (
    init_db, add_user, user_exists,
    add_pending_request, remove_pending_request,
    is_auto_accept, get_setting, get_all_buttons,
    get_media_buttons,
)
from admin import admin_command, admin_callback, handle_admin_message

logging.basicConfig(
    format="%(asctime)s | %(levelname)s | %(name)s | %(message)s",
    level=logging.INFO,
)
logger = logging.getLogger(__name__)

DIV = "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"

COLOR_EMOJI = {
    "blue":   "🔵",
    "red":    "🔴",
    "green":  "🟢",
    "orange": "🟠",
    "purple": "🟣",
}


# ═══════════════════════════════════════════════════════════════
#  KEYBOARD BUILDERS
# ═══════════════════════════════════════════════════════════════

def _rows_to_markup(buttons_list):
    """(label, url, color, row_num) list se InlineKeyboardMarkup banao."""
    if not buttons_list:
        return None
    rows_map = {}
    for label, url, color, row_num in buttons_list:
        rows_map.setdefault(row_num, []).append((label, url, color))
    kb_rows = []
    for rn in sorted(rows_map.keys()):
        row = []
        for label, url, color in rows_map[rn]:
            prefix = COLOR_EMOJI.get(color, "")
            full   = f"{prefix} {label}" if prefix and not label.startswith(prefix) else label
            row.append(InlineKeyboardButton(full, url=url))
        kb_rows.append(row)
    return InlineKeyboardMarkup(kb_rows) if kb_rows else None


def _build_welcome_keyboard():
    """Global welcome keyboard."""
    buttons = get_all_buttons()
    if not buttons:
        return None
    flat = [(label, url, color, row_num) for _, label, url, color, _, row_num in buttons]
    return _rows_to_markup(flat)


def _build_media_keyboard(media_type: str):
    """
    Media-specific keyboard.
    Agar media-specific buttons nahi hain toh global buttons fallback hoga.
    """
    buttons = get_media_buttons(media_type)
    if buttons:
        flat = [(label, url, color, row_num) for _, label, url, color, row_num in buttons]
        return _rows_to_markup(flat)
    return _build_welcome_keyboard()


# ═══════════════════════════════════════════════════════════════
#  SEND WELCOME CONTENT
# ═══════════════════════════════════════════════════════════════

async def _send_welcome_content(bot, user_id: int, first_name: str):
    """
    Naye member ko welcome content bhejo.
    Order: 1. Custom text msg  2. Video  3. APK  4. Voice
    Har media apni specific keyboard ke saath aata hai.
    """
    custom_msg = get_setting("custom_message") or ""
    video_id   = get_setting("video_file_id")  or ""
    apk_id     = get_setting("apk_file_id")    or ""
    voice_id   = get_setting("voice_file_id")  or ""
    video_cap  = get_setting("video_caption")  or ""
    apk_cap    = get_setting("apk_caption")    or ""
    voice_cap  = get_setting("voice_caption")  or ""
    bot_name   = get_setting("bot_name")       or "🔥 VIP Panel Bot"

    global_kb = _build_welcome_keyboard()

    def _fmt(text):
        return (text
                .replace("{name}", first_name)
                .replace("{bot}",  bot_name))

    try:
        any_sent = False

        # 1. Custom text message
        if custom_msg:
            await bot.send_message(
                chat_id      = user_id,
                text         = _fmt(custom_msg),
                parse_mode   = "Markdown",
                reply_markup = global_kb,
            )
            any_sent = True

        # 2. Video
        if video_id:
            video_kb = _build_media_keyboard("video")
            await bot.send_video(
                chat_id      = user_id,
                video        = video_id,
                caption      = _fmt(video_cap) if video_cap else None,
                parse_mode   = "Markdown",
                reply_markup = video_kb,
            )
            any_sent = True

        # 3. APK
        if apk_id:
            apk_kb = _build_media_keyboard("apk")
            await bot.send_document(
                chat_id      = user_id,
                document     = apk_id,
                caption      = _fmt(apk_cap) if apk_cap else None,
                parse_mode   = "Markdown",
                reply_markup = apk_kb,
            )
            any_sent = True

        # 4. Voice
        if voice_id:
            voice_kb = _build_media_keyboard("voice")
            await bot.send_voice(
                chat_id      = user_id,
                voice        = voice_id,
                caption      = _fmt(voice_cap) if voice_cap else None,
                parse_mode   = "Markdown",
                reply_markup = voice_kb,
            )
            any_sent = True

        # Fallback: kuch set nahi toh basic welcome
        if not any_sent:
            await bot.send_message(
                chat_id      = user_id,
                text         = (
                    f"🎉 *Welcome {first_name}!*\n"
                    f"{DIV}\n"
                    f"Channel mein aapka swagat hai! 🔥\n"
                    f"_{bot_name}_"
                ),
                parse_mode   = "Markdown",
                reply_markup = global_kb,
            )

    except TelegramError as e:
        logger.warning(f"[WELCOME] Could not send to {user_id}: {e}")


# ═══════════════════════════════════════════════════════════════
#  HANDLERS
# ═══════════════════════════════════════════════════════════════

async def start_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user     = update.effective_user
    bot_name = get_setting("bot_name") or "🔥 VIP Panel Bot"
    kb       = _build_welcome_keyboard()
    await update.message.reply_text(
        f"🚀 *{bot_name}*\n"
        f"{DIV}\n"
        f"👋 Namaste *{user.first_name}*!\n\n"
        "📢 Channel join karne ke liye request karo.\n"
        "✅ Approve hone ke baad content mil jayega! 🎁",
        parse_mode   = "Markdown",
        reply_markup = kb,
    )


async def help_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        f"ℹ️ *Help Menu*\n{DIV}\n"
        "/start — Bot start karo\n"
        "/help  — Yeh menu\n"
        "/admin — 💎 Admin Panel\n\n"
        "Channel pe join request bhejo!\n"
        "Admin approve karega aur welcome content milega. 🎯",
        parse_mode="Markdown",
    )


async def join_request_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Jab koi channel join request bheje.
    Request aate hi welcome content bhejo — approve hone ka wait nahi.
    Auto accept ON hai toh approve bhi karo.
    """
    req        = update.chat_join_request
    user       = req.from_user
    user_id    = user.id
    username   = user.username   or ""
    first_name = user.first_name or "User"

    logger.info(f"[JOIN REQUEST] {first_name} ({user_id})")

    # Welcome content TURANT bhejo — approve hone ka wait nahi
    add_user(user_id, username, first_name)
    remove_pending_request(user_id)
    await _send_welcome_content(context.bot, user_id, first_name)
    logger.info(f"[WELCOME SENT] ✅ {first_name} ({user_id})")

    # Auto accept ON hai toh approve bhi kar do
    if is_auto_accept():
        try:
            await context.bot.approve_chat_join_request(
                chat_id=config.CHANNEL_ID, user_id=user_id
            )
            logger.info(f"[AUTO ACCEPT] ✅ {first_name} ({user_id})")
        except TelegramError as e:
            logger.error(f"[AUTO ACCEPT ERROR] {user_id}: {e}")
    else:
        add_pending_request(user_id, username, first_name)
        logger.info(f"[PENDING] ⏳ {first_name} ({user_id})")


async def chat_member_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """
    Manual admin approval ke baad welcome content bhejo.
    DUPLICATE FIX: agar user pehle se DB mein hai toh dobara welcome mat bhejo.
    """
    member = update.chat_member
    if not member:
        return

    new_status = member.new_chat_member.status
    old_status = member.old_chat_member.status
    user       = member.new_chat_member.user

    if new_status == "member" and old_status in ("restricted", "left", "kicked"):
        logger.info(f"[MEMBER JOIN] {user.first_name} ({user.id})")

        already_known = user_exists(user.id)

        add_user(user.id, user.username or "", user.first_name or "User")
        remove_pending_request(user.id)

        if not already_known:
            logger.info(f"[WELCOME → MANUAL] {user.first_name} ({user.id})")
            await _send_welcome_content(context.bot, user.id, user.first_name or "User")
        else:
            logger.info(f"[SKIP WELCOME] Already welcomed: {user.first_name} ({user.id})")


async def message_router(update: Update, context: ContextTypes.DEFAULT_TYPE):
    """Admin state machine router."""
    if update.effective_user and update.effective_user.id in config.ADMIN_IDS:
        await handle_admin_message(update, context)


# ═══════════════════════════════════════════════════════════════
#  MAIN
# ═══════════════════════════════════════════════════════════════

def main():
    init_db()
    logger.info("✅ Database ready")

    app = ApplicationBuilder().token(config.BOT_TOKEN).build()

    app.add_handler(CommandHandler("start", start_command))
    app.add_handler(CommandHandler("help",  help_command))
    app.add_handler(CommandHandler("admin", admin_command))
    app.add_handler(CallbackQueryHandler(admin_callback, pattern="^adm_"))
    app.add_handler(ChatJoinRequestHandler(join_request_handler))
    app.add_handler(ChatMemberHandler(chat_member_handler, ChatMemberHandler.CHAT_MEMBER))
    app.add_handler(MessageHandler(filters.ALL & ~filters.COMMAND, message_router))

    logger.info("🚀 Bot polling shuru!")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
