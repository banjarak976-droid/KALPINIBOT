# ═══════════════════════════════════════════════════════════════
#  admin.py  —  💎 ADMIN PANEL (Telegram API 9.4 Colored Buttons)
# ═══════════════════════════════════════════════════════════════

import logging
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import ContextTypes
from telegram.error import TelegramError

import config
from database import (
    get_user_count, get_pending_count, get_pending_requests,
    is_auto_accept, toggle_auto_accept,
    remove_pending_request, add_user, get_all_users,
    get_setting, set_setting,
    get_all_buttons, add_button, update_button,
    delete_button, get_button_by_id,
    get_media_buttons, add_media_button,
    delete_media_button, delete_all_media_buttons,
    get_media_button_by_id,
)
from utils import broadcast_message, is_admin

logger = logging.getLogger(__name__)

# ── State Keys ────────────────────────────────────────────────
_BROADCAST  = "waiting_broadcast"
_MEDIA      = "waiting_media"
_CUSTMSG    = "waiting_custmsg"
_BTN_LABEL  = "waiting_btn_label"
_BTN_URL    = "waiting_btn_url"
_BTN_STYLE  = "waiting_btn_style"
_BTN_ROW    = "waiting_btn_row"
_BTN_EDIT   = "editing_btn_id"
_BOT_NAME   = "waiting_bot_name"
_MBTN_LABEL = "waiting_mbtn_label"
_MBTN_URL   = "waiting_mbtn_url"
_MBTN_ROW   = "waiting_mbtn_row"
_MBTN_STYLE = "waiting_mbtn_style"
_MBTN_TYPE  = "current_mbtn_type"

# ── Constants for Telegram API 9.4 Button Styles ─────────────
STYLE_MAP = {
    "primary": "🔵 Blue",
    "success": "🟢 Green",
    "danger":  "🔴 Red",
}
STYLE_EMOJI = {
    "primary": "🔵",
    "success": "🟢",
    "danger":  "🔴",
}
DIV = "┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄"
MEDIA_LABELS = {"video": "🎬 Video", "apk": "📱 APK", "voice": "🎤 Voice"}

# Legacy color to style conversion (for existing DB entries)
LEGACY_TO_STYLE = {
    "blue": "primary", "green": "success", "red": "danger",
    "orange": "primary", "purple": "primary"
}

def _clear_states(context):
    for k in (
        _BROADCAST, _MEDIA, _CUSTMSG,
        _BTN_LABEL, _BTN_URL, _BTN_STYLE, _BTN_ROW, _BTN_EDIT,
        _BOT_NAME,
        _MBTN_LABEL, _MBTN_URL, _MBTN_ROW, _MBTN_STYLE, _MBTN_TYPE,
    ):
        context.user_data.pop(k, None)


# ═══════════════════════════════════════════════════════════════
#  KEYBOARDS
# ═══════════════════════════════════════════════════════════════

def _main_panel_kb():
    aa    = is_auto_accept()
    aalbl = "✅ Auto Accept: ON" if aa else "❌ Auto Accept: OFF"
    return InlineKeyboardMarkup([
        [InlineKeyboardButton("📊 Stats",          callback_data="adm_stats", style="primary"),
         InlineKeyboardButton("👥 Pending",        callback_data="adm_pending", style="primary")],
        [InlineKeyboardButton(aalbl,               callback_data="adm_toggle", style="danger" if not aa else "success")],
        [InlineKeyboardButton("📢 Broadcast",      callback_data="adm_broadcast", style="success")],
        [InlineKeyboardButton("🎉 Welcome Msg Setup", callback_data="adm_welcome_menu", style="primary")],
        [InlineKeyboardButton("🤖 Bot Name",       callback_data="adm_botname", style="primary")],
        [InlineKeyboardButton("❌ Close",          callback_data="adm_close", style="danger")],
    ])

def _back_kb(cb="adm_back"):
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back", callback_data=cb, style="primary")]])

def _back_buttons_kb():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back to Buttons", callback_data="adm_buttons", style="primary")]])

def _back_media_kb():
    return InlineKeyboardMarkup([[InlineKeyboardButton("🔙 Back to Media", callback_data="adm_welcome_menu", style="primary")]])

def _welcome_menu_kb():
    v  = get_setting("video_file_id")  or ""
    a  = get_setting("apk_file_id")    or ""
    vo = get_setting("voice_file_id")  or ""
    cm = get_setting("custom_message") or ""
    return InlineKeyboardMarkup([
        [InlineKeyboardButton(
            f"💬 Text Msg {'✅' if cm else '❌'}",
            callback_data="adm_media_custmsg", style="primary"
        )],
        [InlineKeyboardButton(
            f"🎬 Video {'✅' if v else '❌'}",
            callback_data="adm_media_video", style="primary"
        ),
         InlineKeyboardButton(
            "📎 Video Buttons",
            callback_data="adm_mbtn_video", style="primary"
        )],
        [InlineKeyboardButton(
            f"📱 APK {'✅' if a else '❌'}",
            callback_data="adm_media_apk", style="primary"
        ),
         InlineKeyboardButton(
            "📎 APK Buttons",
            callback_data="adm_mbtn_apk", style="primary"
        )],
        [InlineKeyboardButton(
            f"🎤 Voice {'✅' if vo else '❌'}",
            callback_data="adm_media_voice", style="primary"
        )],
        [InlineKeyboardButton("🔘 Global Buttons", callback_data="adm_buttons", style="primary")],
        [InlineKeyboardButton("🔙 Back",           callback_data="adm_back", style="danger")],
    ])


# ═══════════════════════════════════════════════════════════════
#  GLOBAL BUTTONS PANEL
# ═══════════════════════════════════════════════════════════════

def _buttons_panel_text_and_kb():
    buttons = get_all_buttons()
    count   = len(buttons)
    if not count:
        text = (
            f"🔘 *Global Buttons*\n{DIV}\n"
            "Abhi koi button nahi hai.\n"
            "_Ye buttons sab welcome messages ke saath aate hain jab media-specific buttons na hon._\n\n"
            "➕ Add karo!"
        )
    else:
        text = f"🔘 *Global Buttons* `[{count}]`\n{DIV}\n"
        rows_map = {}
        for btn_id, label, url, style, pos, row_num in buttons:
            # Convert legacy color to style if needed
            style = LEGACY_TO_STYLE.get(style, style) if style in LEGACY_TO_STYLE else style
            rows_map.setdefault(row_num, []).append((btn_id, label, url, style))
        for rn in sorted(rows_map):
            text += f"*Row {rn+1}:*\n"
            for btn_id, label, url, style in rows_map[rn]:
                e = STYLE_EMOJI.get(style, "🔵")
                text += f"  {e} `[{btn_id}]` *{label}*\n     `{url[:40]}`\n"
            text += "\n"

    rows_kb = []
    for btn_id, label, url, style, pos, row_num in buttons:
        rows_kb.append([
            InlineKeyboardButton(f"✏️ {label[:18]}", callback_data=f"adm_btn_edit_{btn_id}", style="primary"),
            InlineKeyboardButton("🗑️ Del",           callback_data=f"adm_btn_del_{btn_id}", style="danger"),
        ])
    rows_kb.append([InlineKeyboardButton("➕ Add New Button",    callback_data="adm_btn_add", style="success")])
    rows_kb.append([InlineKeyboardButton("🔙 Back to Welcome",   callback_data="adm_welcome_menu", style="primary")])
    return text, InlineKeyboardMarkup(rows_kb)


# ═══════════════════════════════════════════════════════════════
#  MEDIA BUTTONS PANEL
# ═══════════════════════════════════════════════════════════════

def _media_buttons_panel(media_type: str):
    buttons = get_media_buttons(media_type)
    mlabel  = MEDIA_LABELS.get(media_type, media_type.title())
    count   = len(buttons)

    if not count:
        text = (
            f"📎 *{mlabel} — Buttons*\n{DIV}\n"
            "Is media ke liye koi button nahi.\n"
            "_Agar koi button nahi hoga toh global buttons use honge._\n\n"
            "➕ Add karo!"
        )
    else:
        text = f"📎 *{mlabel} — Buttons* `[{count}]`\n{DIV}\n"
        rows_map = {}
        for btn_id, label, url, style, row_num in buttons:
            style = LEGACY_TO_STYLE.get(style, style) if style in LEGACY_TO_STYLE else style
            rows_map.setdefault(row_num, []).append((btn_id, label, url, style))
        for rn in sorted(rows_map):
            text += f"*Row {rn+1}:*\n"
            for btn_id, label, url, style in rows_map[rn]:
                e = STYLE_EMOJI.get(style, "🔵")
                text += f"  {e} `[{btn_id}]` *{label}*\n     `{url[:40]}`\n"
            text += "\n"

    rows_kb = []
    for btn_id, label, url, style, row_num in buttons:
        rows_kb.append([
            InlineKeyboardButton(f"🗑️ Del: {label[:22]}", callback_data=f"adm_mbtn_del_{btn_id}", style="danger"),
        ])
    rows_kb.append([
        InlineKeyboardButton(f"➕ Add Button", callback_data=f"adm_mbtn_add_{media_type}", style="success")
    ])
    if count:
        rows_kb.append([
            InlineKeyboardButton(f"🗑️ Delete ALL", callback_data=f"adm_mbtn_clearall_{media_type}", style="danger")
        ])
    rows_kb.append([InlineKeyboardButton("🔙 Back to Welcome", callback_data="adm_welcome_menu", style="primary")])
    return text, InlineKeyboardMarkup(rows_kb)


# ═══════════════════════════════════════════════════════════════
#  /admin COMMAND
# ═══════════════════════════════════════════════════════════════

async def admin_command(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_admin(user.id):
        await update.message.reply_text("❌ Access Denied.")
        return
    _clear_states(context)
    bot_name = get_setting("bot_name") or "🔥 VIP Panel Bot"
    await update.message.reply_text(
        f"💎 *ADMIN PANEL*\n{DIV}\n"
        f"🤖 Bot: *{bot_name}*\n"
        f"👤 Admin: *{user.first_name}*\n"
        f"{DIV}\n"
        "Koi option choose karo:",
        parse_mode="Markdown",
        reply_markup=_main_panel_kb()
    )


# ═══════════════════════════════════════════════════════════════
#  CALLBACK HANDLER
# ═══════════════════════════════════════════════════════════════

async def admin_callback(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    user  = query.from_user
    if not is_admin(user.id):
        await query.answer("❌ Access Denied!", show_alert=True)
        return
    await query.answer()
    data = query.data

    # ── Stats ──────────────────────────────────────────────
    if data == "adm_stats":
        u    = get_user_count()
        p    = get_pending_count()
        aa   = is_auto_accept()
        bc   = len(get_all_buttons())
        v    = get_setting("video_file_id")  or ""
        a    = get_setting("apk_file_id")    or ""
        vo   = get_setting("voice_file_id")  or ""
        cm   = get_setting("custom_message") or ""
        bn   = get_setting("bot_name")       or "—"
        vbc  = len(get_media_buttons("video"))
        abc_ = len(get_media_buttons("apk"))
        vobc = len(get_media_buttons("voice"))
        text = (
            f"📊 *BOT STATISTICS*\n{DIV}\n"
            f"👥 Total Users   ➜  *{u}*\n"
            f"⏳ Pending       ➜  *{p}*\n"
            f"🤖 Auto Accept  ➜  *{'ON ✅' if aa else 'OFF ❌'}*\n"
            f"🔘 Global Btns  ➜  *{bc}*\n"
            f"{DIV}\n"
            f"🤖 Bot Name: *{bn}*\n"
            f"{DIV}\n"
            f"📁 *Welcome Content*\n"
            f"💬 Text Msg  ➜  `{'SET ✅' if cm else '❌ Not set'}`\n"
            f"🎬 Video     ➜  `{'SET ✅' if v else '❌ Not set'}`  [{vbc} btns]\n"
            f"📱 APK       ➜  `{'SET ✅' if a else '❌ Not set'}`  [{abc_} btns]\n"
            f"🎤 Voice     ➜  `{'SET ✅' if vo else '❌ Not set'}`\n"
            f"{DIV}\n"
            f"_Admins: {len(config.ADMIN_IDS)} configured_"
        )
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=_back_kb())

    # ── Toggle Auto Accept ─────────────────────────────────
    elif data == "adm_toggle":
        new   = toggle_auto_accept()
        label = "ON ✅" if new else "OFF ❌"
        await query.answer(f"Auto Accept → {label}", show_alert=True)
        bot_name = get_setting("bot_name") or "🔥 VIP Panel Bot"
        await query.edit_message_text(
            f"💎 *ADMIN PANEL*\n{DIV}\n"
            f"🤖 Bot: *{bot_name}*\n"
            f"🔄 Auto Accept ab *{label}* hai\n{DIV}\n"
            "Koi option choose karo:",
            parse_mode="Markdown",
            reply_markup=_main_panel_kb()
        )

    # ── Pending Requests ───────────────────────────────────
    elif data == "adm_pending":
        pending = get_pending_requests()
        count   = len(pending)
        if count == 0:
            text = f"👥 *Pending Requests*\n{DIV}\n✅ Koi pending request nahi hai!"
        else:
            text = f"👥 *Pending Requests* `[{count}]`\n{DIV}\n"
            for uid, uname, fname, req_at in pending[:20]:
                uname_str = f"@{uname}" if uname else "—"
                text += f"• *{fname}* ({uname_str})\n  `{uid}`\n"
            if count > 20:
                text += f"\n_...aur {count-20} aur pending_"
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Accept All", callback_data="adm_accept_all", style="success"),
             InlineKeyboardButton("❌ Reject All", callback_data="adm_reject_all", style="danger")],
            [InlineKeyboardButton("🔙 Back",       callback_data="adm_back", style="primary")],
        ])
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=kb)

    # ── Accept All ─────────────────────────────────────────
    elif data == "adm_accept_all":
        pending = get_pending_requests()
        if not pending:
            await query.answer("Koi pending nahi!", show_alert=True)
            return
        ok = 0
        for uid, uname, fname, _ in pending:
            try:
                await context.bot.approve_chat_join_request(
                    chat_id=config.CHANNEL_ID, user_id=uid
                )
                remove_pending_request(uid)
                add_user(uid, uname, fname)
                ok += 1
            except TelegramError as e:
                logger.error(f"[ACCEPT_ALL] {uid}: {e}")
        await query.answer(f"✅ {ok} accept ho gayi!", show_alert=True)
        bot_name = get_setting("bot_name") or "🔥 VIP Panel Bot"
        await query.edit_message_text(
            f"💎 *ADMIN PANEL*\n{DIV}\n🤖 Bot: *{bot_name}*\n{DIV}\nKoi option choose karo:",
            parse_mode="Markdown",
            reply_markup=_main_panel_kb()
        )

    # ── Reject All ─────────────────────────────────────────
    elif data == "adm_reject_all":
        pending = get_pending_requests()
        if not pending:
            await query.answer("Koi pending nahi!", show_alert=True)
            return
        ok = 0
        for uid, _, _, _ in pending:
            try:
                await context.bot.decline_chat_join_request(
                    chat_id=config.CHANNEL_ID, user_id=uid
                )
                remove_pending_request(uid)
                ok += 1
            except TelegramError as e:
                logger.error(f"[REJECT_ALL] {uid}: {e}")
        await query.answer(f"❌ {ok} reject ho gayi!", show_alert=True)
        bot_name = get_setting("bot_name") or "🔥 VIP Panel Bot"
        await query.edit_message_text(
            f"💎 *ADMIN PANEL*\n{DIV}\n🤖 Bot: *{bot_name}*\n{DIV}\nKoi option choose karo:",
            parse_mode="Markdown",
            reply_markup=_main_panel_kb()
        )

    # ── Broadcast ──────────────────────────────────────────
    elif data == "adm_broadcast":
        _clear_states(context)
        context.user_data[_BROADCAST] = True
        await query.edit_message_text(
            f"📢 *Broadcast Mode*\n{DIV}\n"
            "Koi bhi message bhejo:\n"
            "• Text ✍️  • Photo 🖼️  • Video 🎬\n"
            "• Document 📄  • Voice 🎤  • GIF 🎞️\n\n"
            "_Sab registered users ko jayega_\n\n"
            "❌ Cancel: /admin",
            parse_mode="Markdown",
            reply_markup=_back_kb()
        )

    # ── Welcome Menu ───────────────────────────────────────
    elif data == "adm_welcome_menu":
        _clear_states(context)
        v  = get_setting("video_file_id")  or ""
        a  = get_setting("apk_file_id")    or ""
        vo = get_setting("voice_file_id")  or ""
        cm = get_setting("custom_message") or ""
        text = (
            f"🎉 *Welcome Message Setup*\n{DIV}\n"
            "Jab koi channel join kare, ye sab content bheja jayega:\n\n"
            f"1️⃣ 💬 Text Message   — `{'SET ✅' if cm else '❌ Not set'}`\n"
            f"2️⃣ 🎬 Video          — `{'SET ✅' if v else '❌ Not set'}`\n"
            f"3️⃣ 📱 APK            — `{'SET ✅' if a else '❌ Not set'}`\n"
            f"4️⃣ 🎤 Voice          — `{'SET ✅' if vo else '❌ Not set'}`\n\n"
            "_Har media ke saath apne buttons set kar sakte ho._\n"
            "_Agar media-specific buttons nahi hain toh Global Buttons use honge._"
        )
        await query.edit_message_text(
            text,
            parse_mode="Markdown",
            reply_markup=_welcome_menu_kb()
        )

    # ── Custom Message ─────────────────────────────────────
    elif data == "adm_media_custmsg":
        _clear_states(context)
        context.user_data[_CUSTMSG] = True
        cm = get_setting("custom_message") or "Not set"
        await query.edit_message_text(
            f"💬 *Custom Text Message*\n{DIV}\n"
            f"Current:\n_{cm[:150]}_\n\n"
            "*Tips:*\n"
            "• `{{name}}` → User ka naam\n"
            "• `{{bot}}` → Bot ka naam\n"
            "• `*bold*` → Bold text\n"
            "• `_italic_` → Italic\n\n"
            "Naya message type karo:\n\n"
            "❌ Cancel: /admin",
            parse_mode="Markdown",
            reply_markup=_back_kb("adm_welcome_menu")
        )

    # ── Bot Name ───────────────────────────────────────────
    elif data == "adm_botname":
        _clear_states(context)
        context.user_data[_BOT_NAME] = True
        bn = get_setting("bot_name") or "—"
        await query.edit_message_text(
            f"🤖 *Bot Name Update*\n{DIV}\n"
            f"Current: *{bn}*\n\nNaya naam type karo:\n"
            "_Emojis bhi use kar sakte ho!_\n\n"
            "❌ Cancel: /admin",
            parse_mode="Markdown",
            reply_markup=_back_kb()
        )

    # ── Individual Media Upload ────────────────────────────
    elif data in ("adm_media_video", "adm_media_apk", "adm_media_voice"):
        mtype = data.split("_")[-1]
        _clear_states(context)
        context.user_data[_MEDIA] = mtype
        hints = {
            "video": "🎬 video file bhejo",
            "apk":   "📱 APK/document bhejo",
            "voice": "🎤 voice message bhejo"
        }
        cur_id = get_setting(f"{mtype}_file_id") or ""
        await query.edit_message_text(
            f"📤 *{MEDIA_LABELS[mtype]} Update*\n{DIV}\n"
            f"Status: `{'SET ✅' if cur_id else '❌ Not set'}`\n\n"
            f"*Step 1:* {hints[mtype]}\n\n"
            "_File receive hone ke baad automatically save ho jayega_\n\n"
            "❌ Cancel: /admin",
            parse_mode="Markdown",
            reply_markup=_back_media_kb()
        )

    # ══════════════════════════════════════════════════════════
    #  MEDIA BUTTONS MANAGEMENT
    # ══════════════════════════════════════════════════════════

    elif data in ("adm_mbtn_video", "adm_mbtn_apk", "adm_mbtn_voice"):
        media_type = data.replace("adm_mbtn_", "")
        _clear_states(context)
        text, kb = _media_buttons_panel(media_type)
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=kb)

    elif data.startswith("adm_mbtn_add_"):
        media_type = data.replace("adm_mbtn_add_", "")
        _clear_states(context)
        context.user_data[_MBTN_TYPE]  = media_type
        context.user_data[_MBTN_LABEL] = "__new__"
        mlabel = MEDIA_LABELS.get(media_type, media_type)
        await query.edit_message_text(
            f"➕ *Add Button for {mlabel}*\n{DIV}\n"
            "*Step 1 / 4:* Button ka naam type karo\n\n"
            "Examples:\n`📢 JOIN CHANNEL`\n`💎 VIP GROUP`\n`🎁 FREE GIFT`\n\n"
            "❌ Cancel: /admin",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Back", callback_data=f"adm_mbtn_{media_type}", style="primary")
            ]])
        )

    elif data.startswith("adm_mbtn_del_"):
        btn_id = int(data.replace("adm_mbtn_del_", ""))
        btn    = get_media_button_by_id(btn_id)
        if not btn:
            await query.answer("Button nahi mila!", show_alert=True)
            return
        _, media_type, label, url, style, _ = btn
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Haan Delete Karo", callback_data=f"adm_mbtn_delconfirm_{btn_id}", style="danger")],
            [InlineKeyboardButton("❌ Cancel",           callback_data=f"adm_mbtn_{media_type}", style="primary")],
        ])
        await query.edit_message_text(
            f"🗑️ *Delete Confirm?*\n{DIV}\n"
            f"*{label}* ko delete karna chahte ho?\n\n"
            "⚠️ Ye action undo nahi hoga!",
            parse_mode="Markdown",
            reply_markup=kb
        )

    elif data.startswith("adm_mbtn_delconfirm_"):
        btn_id     = int(data.replace("adm_mbtn_delconfirm_", ""))
        btn        = get_media_button_by_id(btn_id)
        media_type = btn[1] if btn else "video"
        delete_media_button(btn_id)
        await query.answer("🗑️ Button delete ho gaya!", show_alert=True)
        text, kb = _media_buttons_panel(media_type)
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=kb)

    elif data.startswith("adm_mbtn_clearall_"):
        media_type = data.replace("adm_mbtn_clearall_", "")
        mlabel     = MEDIA_LABELS.get(media_type, media_type)
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Haan, Sab Delete Karo", callback_data=f"adm_mbtn_clearconfirm_{media_type}", style="danger")],
            [InlineKeyboardButton("❌ Cancel",                callback_data=f"adm_mbtn_{media_type}", style="primary")],
        ])
        await query.edit_message_text(
            f"🗑️ *Delete ALL {mlabel} Buttons?*\n{DIV}\n"
            "Saare buttons delete ho jayenge.\n⚠️ Undo nahi hoga!",
            parse_mode="Markdown",
            reply_markup=kb
        )

    elif data.startswith("adm_mbtn_clearconfirm_"):
        media_type = data.replace("adm_mbtn_clearconfirm_", "")
        delete_all_media_buttons(media_type)
        await query.answer("🗑️ Saare buttons delete ho gaye!", show_alert=True)
        text, kb = _media_buttons_panel(media_type)
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=kb)

    elif data.startswith("adm_mbtn_newstyle_"):
        style      = data.replace("adm_mbtn_newstyle_", "")
        state      = context.user_data.get(_MBTN_STYLE, "")
        media_type = context.user_data.get(_MBTN_TYPE, "video")
        if "||" not in state:
            await query.edit_message_text("❌ State lost. /admin se dobara try karo.")
            return
        label_url, row_str = state.rsplit("||ROW||", 1) if "||ROW||" in state else (state, "0")
        label, url = label_url.split("||", 1)
        row_num    = int(row_str) - 1
        add_media_button(media_type, label, url, style, row_num)
        context.user_data.pop(_MBTN_STYLE, None)
        context.user_data.pop(_MBTN_TYPE,  None)
        e      = STYLE_EMOJI.get(style, "🔵")
        mlabel = MEDIA_LABELS.get(media_type, media_type)
        await query.edit_message_text(
            f"✅ *Button Add Ho Gaya!*\n{DIV}\n"
            f"🏷️ Label : *{label}*\n"
            f"🔗 URL   : `{url}`\n"
            f"🎨 Style : {e} {STYLE_MAP[style]}\n"
            f"📐 Row   : *{row_num+1}*\n"
            f"📎 For   : *{mlabel}*",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton(f"🔙 {mlabel} Buttons", callback_data=f"adm_mbtn_{media_type}", style="primary")
            ]])
        )

    # ══════════════════════════════════════════════════════════
    #  GLOBAL BUTTONS MANAGEMENT
    # ══════════════════════════════════════════════════════════

    elif data == "adm_buttons":
        _clear_states(context)
        text, kb = _buttons_panel_text_and_kb()
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=kb)

    elif data == "adm_btn_add":
        _clear_states(context)
        context.user_data[_BTN_LABEL] = "__new__"
        await query.edit_message_text(
            f"➕ *Add Global Button*\n{DIV}\n"
            "*Step 1 / 4:* Button ka naam type karo\n\n"
            "Examples:\n`📢 MAIN CHANNEL`\n`💎 VIP GROUP`\n`🎁 FREE GIFT`\n\n"
            "❌ Cancel: /admin",
            parse_mode="Markdown",
            reply_markup=_back_buttons_kb()
        )

    elif data.startswith("adm_btn_edit_"):
        btn_id = int(data.replace("adm_btn_edit_", ""))
        btn    = get_button_by_id(btn_id)
        if not btn:
            await query.answer("Button nahi mila!", show_alert=True)
            return
        _, label, url, style, pos, row_num = btn
        style = LEGACY_TO_STYLE.get(style, style) if style in LEGACY_TO_STYLE else style
        e  = STYLE_EMOJI.get(style, "🔵")
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✏️ Label",  callback_data=f"adm_btn_editlabel_{btn_id}", style="primary"),
             InlineKeyboardButton("🔗 URL",    callback_data=f"adm_btn_editurl_{btn_id}", style="primary")],
            [InlineKeyboardButton("🎨 Color",  callback_data=f"adm_btn_editstyle_{btn_id}", style="primary"),
             InlineKeyboardButton("📐 Row",    callback_data=f"adm_btn_editrow_{btn_id}", style="primary")],
            [InlineKeyboardButton("🗑️ Delete", callback_data=f"adm_btn_del_{btn_id}", style="danger")],
            [InlineKeyboardButton("🔙 Back",   callback_data="adm_buttons", style="primary")],
        ])
        await query.edit_message_text(
            f"✏️ *Edit Button*\n{DIV}\n"
            f"🏷️ Label : *{label}*\n🔗 URL   : `{url}`\n"
            f"🎨 Style : {e} {STYLE_MAP[style]}\n📐 Row   : *{row_num+1}*\n\n"
            "Kya change karna hai?",
            parse_mode="Markdown",
            reply_markup=kb
        )

    elif data.startswith("adm_btn_editlabel_"):
        btn_id = int(data.replace("adm_btn_editlabel_", ""))
        _clear_states(context)
        context.user_data[_BTN_LABEL] = f"edit_{btn_id}"
        await query.edit_message_text(
            f"✏️ *Edit Label*\n{DIV}\nNaya label type karo:\n\n_Cancel: /admin_",
            parse_mode="Markdown",
            reply_markup=_back_buttons_kb()
        )

    elif data.startswith("adm_btn_editurl_"):
        btn_id = int(data.replace("adm_btn_editurl_", ""))
        _clear_states(context)
        context.user_data[_BTN_URL] = f"editonly_{btn_id}"
        await query.edit_message_text(
            f"🔗 *Edit URL*\n{DIV}\nNaya URL type karo:\n\nExample: `https://t.me/channel`\n\n_Cancel: /admin_",
            parse_mode="Markdown",
            reply_markup=_back_buttons_kb()
        )

    elif data.startswith("adm_btn_editrow_"):
        btn_id = int(data.replace("adm_btn_editrow_", ""))
        _clear_states(context)
        context.user_data[_BTN_ROW] = f"editonly_{btn_id}"
        await query.edit_message_text(
            f"📐 *Edit Row Number*\n{DIV}\n"
            "Row number type karo (1, 2, 3...)\n\n"
            "_Same row number ke buttons ek saath dikhte hain_\n\n_Cancel: /admin_",
            parse_mode="Markdown",
            reply_markup=_back_buttons_kb()
        )

    elif data.startswith("adm_btn_editstyle_"):
        btn_id = int(data.replace("adm_btn_editstyle_", ""))
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔵 Blue",   callback_data=f"adm_btn_setstyle_{btn_id}_primary", style="primary"),
             InlineKeyboardButton("🟢 Green",  callback_data=f"adm_btn_setstyle_{btn_id}_success", style="success")],
            [InlineKeyboardButton("🔴 Red",    callback_data=f"adm_btn_setstyle_{btn_id}_danger", style="danger")],
            [InlineKeyboardButton("🔙 Back",   callback_data=f"adm_btn_edit_{btn_id}", style="primary")],
        ])
        await query.edit_message_text(
            f"🎨 *Choose Button Style*\n{DIV}\nKaunsa style chahiye?",
            parse_mode="Markdown",
            reply_markup=kb
        )

    elif data.startswith("adm_btn_setstyle_"):
        parts  = data.replace("adm_btn_setstyle_", "").rsplit("_", 1)
        btn_id = int(parts[0])
        style  = parts[1]
        btn    = get_button_by_id(btn_id)
        if not btn:
            await query.answer("Button nahi mila!", show_alert=True)
            return
        update_button(btn_id, btn[1], btn[2], style, btn[5])
        await query.answer(f"🎨 Style → {STYLE_MAP[style]}", show_alert=True)
        text, kb = _buttons_panel_text_and_kb()
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=kb)

    elif data.startswith("adm_btn_del_"):
        btn_id = int(data.replace("adm_btn_del_", ""))
        btn    = get_button_by_id(btn_id)
        if not btn:
            await query.answer("Button nahi mila!", show_alert=True)
            return
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("✅ Haan Delete Karo", callback_data=f"adm_btn_delconfirm_{btn_id}", style="danger")],
            [InlineKeyboardButton("❌ Cancel",           callback_data="adm_buttons", style="primary")],
        ])
        await query.edit_message_text(
            f"🗑️ *Delete Confirm?*\n{DIV}\n*{btn[1]}* ko delete karna chahte ho?\n\n⚠️ Ye action undo nahi hoga!",
            parse_mode="Markdown",
            reply_markup=kb
        )

    elif data.startswith("adm_btn_delconfirm_"):
        btn_id = int(data.replace("adm_btn_delconfirm_", ""))
        delete_button(btn_id)
        await query.answer("🗑️ Button delete ho gaya!", show_alert=True)
        text, kb = _buttons_panel_text_and_kb()
        await query.edit_message_text(text, parse_mode="Markdown", reply_markup=kb)

    elif data.startswith("adm_btn_newstyle_"):
        style = data.replace("adm_btn_newstyle_", "")
        state = context.user_data.get(_BTN_STYLE, "")
        if "||" not in state:
            await query.edit_message_text("❌ State lost. /admin se dobara try karo.")
            return
        label_url, row_str = state.rsplit("||ROW||", 1) if "||ROW||" in state else (state, "0")
        label, url = label_url.split("||", 1)
        row_num    = int(row_str) - 1
        add_button(label, url, style, row_num)
        context.user_data.pop(_BTN_STYLE, None)
        e = STYLE_EMOJI.get(style, "🔵")
        await query.edit_message_text(
            f"✅ *Button Add Ho Gaya!*\n{DIV}\n"
            f"🏷️ Label : *{label}*\n🔗 URL   : `{url}`\n"
            f"🎨 Style : {e} {STYLE_MAP[style]}\n📐 Row   : *{row_num+1}*",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Buttons Panel", callback_data="adm_buttons", style="primary")
            ]])
        )

    # ── Back ───────────────────────────────────────────────
    elif data == "adm_back":
        _clear_states(context)
        bot_name = get_setting("bot_name") or "🔥 VIP Panel Bot"
        await query.edit_message_text(
            f"💎 *ADMIN PANEL*\n{DIV}\n"
            f"🤖 Bot: *{bot_name}*\n{DIV}\nKoi option choose karo:",
            parse_mode="Markdown",
            reply_markup=_main_panel_kb()
        )

    elif data == "adm_close":
        _clear_states(context)
        await query.edit_message_text("✅ *Admin Panel Closed* 👋", parse_mode="Markdown")


# ═══════════════════════════════════════════════════════════════
#  MESSAGE ROUTER
# ═══════════════════════════════════════════════════════════════

async def handle_admin_message(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user = update.effective_user
    if not is_admin(user.id):
        return

    if   _CUSTMSG    in context.user_data: await _process_custmsg(update, context)
    elif _BOT_NAME   in context.user_data: await _process_botname(update, context)
    elif _MEDIA      in context.user_data: await _process_media_upload(update, context)
    elif _BROADCAST  in context.user_data: await _process_broadcast(update, context)
    elif _BTN_ROW    in context.user_data: await _process_btn_row(update, context)
    elif _BTN_URL    in context.user_data: await _process_btn_url(update, context)
    elif _BTN_LABEL  in context.user_data: await _process_btn_label(update, context)
    elif _MBTN_ROW   in context.user_data: await _process_mbtn_row(update, context)
    elif _MBTN_URL   in context.user_data: await _process_mbtn_url(update, context)
    elif _MBTN_LABEL in context.user_data: await _process_mbtn_label(update, context)


# ═══════════════════════════════════════════════════════════════
#  GLOBAL BUTTON PROCESSORS
# ═══════════════════════════════════════════════════════════════

async def _process_botname(update, context):
    msg = update.message
    if not msg or not msg.text:
        await msg.reply_text("❌ Sirf text bhejo.")
        return
    name = msg.text.strip()
    set_setting("bot_name", name)
    context.user_data.pop(_BOT_NAME)
    await msg.reply_text(
        f"✅ *Bot name update ho gaya!*\nNaya naam: *{name}*",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Admin Panel", callback_data="adm_back", style="primary")
        ]])
    )


async def _process_btn_label(update, context):
    msg   = update.message
    if not msg or not msg.text:
        await msg.reply_text("❌ Sirf text bhejo.")
        return
    label = msg.text.strip()
    state = context.user_data[_BTN_LABEL]
    if state.startswith("edit_"):
        btn_id = int(state.replace("edit_", ""))
        btn    = get_button_by_id(btn_id)
        if not btn:
            await msg.reply_text("❌ Button nahi mila!")
            return
        update_button(btn_id, label, btn[2], btn[3], btn[5])
        context.user_data.pop(_BTN_LABEL)
        await msg.reply_text(
            f"✅ *Label updated!*\nNaya: *{label}*",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Buttons Panel", callback_data="adm_buttons", style="primary")
            ]])
        )
    else:
        context.user_data.pop(_BTN_LABEL)
        context.user_data[_BTN_URL] = f"new__{label}"
        await msg.reply_text(
            f"✅ Label: *{label}*\n\n*Step 2 / 4:* URL type karo\n\nExample: `https://t.me/channel`\n\n❌ Cancel: /admin",
            parse_mode="Markdown"
        )


async def _process_btn_url(update, context):
    msg   = update.message
    if not msg or not msg.text:
        await msg.reply_text("❌ Sirf text bhejo.")
        return
    url   = msg.text.strip()
    state = context.user_data[_BTN_URL]
    if state.startswith("editonly_"):
        btn_id = int(state.replace("editonly_", ""))
        btn    = get_button_by_id(btn_id)
        if not btn:
            await msg.reply_text("❌ Button nahi mila!")
            return
        update_button(btn_id, btn[1], url, btn[3], btn[5])
        context.user_data.pop(_BTN_URL)
        await msg.reply_text(
            f"✅ *URL updated!*\nNaya: `{url}`",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Buttons Panel", callback_data="adm_buttons", style="primary")
            ]])
        )
    else:
        label = state.replace("new__", "", 1)
        context.user_data.pop(_BTN_URL)
        context.user_data[_BTN_ROW] = f"new__{label}||{url}"
        await msg.reply_text(
            f"✅ URL saved!\n\n*Step 3 / 4:* Row number type karo\n\n"
            "_Same row number = ek line mein side-by-side_\nExample: `1` ya `2`\n\n❌ Cancel: /admin",
            parse_mode="Markdown"
        )


async def _process_btn_row(update, context):
    msg   = update.message
    if not msg or not msg.text:
        await msg.reply_text("❌ Sirf number bhejo.")
        return
    state = context.user_data[_BTN_ROW]
    try:
        row_num = int(msg.text.strip())
        if row_num < 1:
            raise ValueError
    except ValueError:
        await msg.reply_text("❌ Valid number bhejo jaise `1`, `2`, `3`", parse_mode="Markdown")
        return

    if state.startswith("editonly_"):
        btn_id = int(state.replace("editonly_", ""))
        btn    = get_button_by_id(btn_id)
        if not btn:
            await msg.reply_text("❌ Button nahi mila!")
            return
        update_button(btn_id, btn[1], btn[2], btn[3], row_num - 1)
        context.user_data.pop(_BTN_ROW)
        await msg.reply_text(
            f"✅ *Row updated!*\nNaya row: *{row_num}*",
            parse_mode="Markdown",
            reply_markup=InlineKeyboardMarkup([[
                InlineKeyboardButton("🔙 Buttons Panel", callback_data="adm_buttons", style="primary")
            ]])
        )
    else:
        label_url = state.replace("new__", "", 1)
        context.user_data.pop(_BTN_ROW)
        context.user_data[_BTN_STYLE] = f"{label_url}||ROW||{row_num}"
        kb = InlineKeyboardMarkup([
            [InlineKeyboardButton("🔵 Blue",   callback_data="adm_btn_newstyle_primary", style="primary"),
             InlineKeyboardButton("🟢 Green",  callback_data="adm_btn_newstyle_success", style="success")],
            [InlineKeyboardButton("🔴 Red",    callback_data="adm_btn_newstyle_danger", style="danger")],
        ])
        await msg.reply_text(
            f"✅ Row: *{row_num}*\n\n*Step 4 / 4:* Style choose karo 🎨",
            parse_mode="Markdown",
            reply_markup=kb
        )


# ═══════════════════════════════════════════════════════════════
#  MEDIA-SPECIFIC BUTTON PROCESSORS
# ═══════════════════════════════════════════════════════════════

async def _process_mbtn_label(update, context):
    msg        = update.message
    if not msg or not msg.text:
        await msg.reply_text("❌ Sirf text bhejo.")
        return
    label      = msg.text.strip()
    media_type = context.user_data.get(_MBTN_TYPE, "video")
    context.user_data.pop(_MBTN_LABEL)
    context.user_data[_MBTN_URL] = f"new__{label}"
    mlabel     = MEDIA_LABELS.get(media_type, media_type)
    await msg.reply_text(
        f"✅ Label: *{label}*\n\n"
        f"*Step 2 / 4:* URL type karo\n\nExample: `https://t.me/channel`\n\n"
        f"_(Ye button {mlabel} ke saath dikhega)_\n\n❌ Cancel: /admin",
        parse_mode="Markdown"
    )


async def _process_mbtn_url(update, context):
    msg        = update.message
    if not msg or not msg.text:
        await msg.reply_text("❌ Sirf text bhejo.")
        return
    url        = msg.text.strip()
    state      = context.user_data[_MBTN_URL]
    label      = state.replace("new__", "", 1)
    context.user_data.pop(_MBTN_URL)
    context.user_data[_MBTN_ROW] = f"new__{label}||{url}"
    await msg.reply_text(
        f"✅ URL saved!\n\n*Step 3 / 4:* Row number type karo\n\n"
        "_Example: `1` ya `2` (same row = side-by-side)_\n\n❌ Cancel: /admin",
        parse_mode="Markdown"
    )


async def _process_mbtn_row(update, context):
    msg = update.message
    if not msg or not msg.text:
        await msg.reply_text("❌ Sirf number bhejo.")
        return
    state = context.user_data[_MBTN_ROW]
    try:
        row_num = int(msg.text.strip())
        if row_num < 1:
            raise ValueError
    except ValueError:
        await msg.reply_text("❌ Valid number bhejo jaise `1`, `2`, `3`", parse_mode="Markdown")
        return

    label_url = state.replace("new__", "", 1)
    context.user_data.pop(_MBTN_ROW)
    context.user_data[_MBTN_STYLE] = f"{label_url}||ROW||{row_num}"
    kb = InlineKeyboardMarkup([
        [InlineKeyboardButton("🔵 Blue",   callback_data="adm_mbtn_newstyle_primary", style="primary"),
         InlineKeyboardButton("🟢 Green",  callback_data="adm_mbtn_newstyle_success", style="success")],
        [InlineKeyboardButton("🔴 Red",    callback_data="adm_mbtn_newstyle_danger", style="danger")],
    ])
    await msg.reply_text(
        f"✅ Row: *{row_num}*\n\n*Step 4 / 4:* Style choose karo 🎨",
        parse_mode="Markdown",
        reply_markup=kb
    )


# ═══════════════════════════════════════════════════════════════
#  MEDIA UPLOAD & CAPTION PROCESSORS
# ═══════════════════════════════════════════════════════════════

async def _process_media_upload(update, context):
    msg        = update.message
    media_type = context.user_data[_MEDIA]
    file_id    = None

    if   media_type == "video" and msg.video:    file_id = msg.video.file_id
    elif media_type == "apk"   and msg.document: file_id = msg.document.file_id
    elif media_type == "voice" and msg.voice:    file_id = msg.voice.file_id

    if not file_id:
        hints = {
            "video": "🎬 video file",
            "apk":   "📱 APK/document",
            "voice": "🎤 voice message"
        }
        await msg.reply_text(
            f"❌ Wrong type! *{hints[media_type]}* bhejo.",
            parse_mode="Markdown"
        )
        return

    set_setting(f"{media_type}_file_id", file_id)
    context.user_data.pop(_MEDIA)

    labels = {"video": "🎬 Video", "apk": "📱 APK", "voice": "🎤 Voice"}
    mlabel = labels.get(media_type, media_type)
    mbc    = len(get_media_buttons(media_type))

    await msg.reply_text(
        f"✅ *{mlabel} saved!*\n\n"
        f"📎 Is {mlabel} ke saath *{mbc}* button(s) hain.\n"
        "Ab is media ke liye *buttons add/manage* kar sakte ho!\n"
        "_(Ye buttons sirf is media ke saath aayenge)_",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([
            [InlineKeyboardButton(f"📎 {mlabel} Buttons Manage", callback_data=f"adm_mbtn_{media_type}", style="primary")],
            [InlineKeyboardButton("🔙 Admin Panel",              callback_data="adm_back", style="primary")],
        ])
    )


async def _process_custmsg(update, context):
    msg = update.message
    if not msg or not msg.text:
        await msg.reply_text("❌ Sirf text bhejo.")
        return
    custom_msg = msg.text.strip()
    set_setting("custom_message", custom_msg)
    context.user_data.pop(_CUSTMSG)
    await msg.reply_text(
        f"✅ *Custom message saved!*\n\n_Preview:_\n_{custom_msg}_",
        parse_mode="Markdown",
        reply_markup=InlineKeyboardMarkup([[
            InlineKeyboardButton("🔙 Welcome Menu", callback_data="adm_welcome_menu", style="primary")
        ]])
    )


async def _process_broadcast(update, context):
    msg      = update.message
    user_ids = get_all_users()
    if not user_ids:
        await msg.reply_text("❌ Koi user nahi database mein!")
        return
    context.user_data.pop(_BROADCAST)
    status = await msg.reply_text(
        f"📢 Broadcasting to *{len(user_ids)}* users...",
        parse_mode="Markdown"
    )
    success, fail = await broadcast_message(context.bot, msg, user_ids)
    await status.edit_text(
        f"✅ *Broadcast Complete!*\n"
        f"┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄┄\n"
        f"✅ Success : *{success}*\n"
        f"❌ Failed  : *{fail}*\n"
        f"📊 Total   : *{len(user_ids)}*",
        parse_mode="Markdown"
    )