# ═══════════════════════════════════════════════════════════════
#  utils.py  —  Utility Functions
# ═══════════════════════════════════════════════════════════════

import logging
from telegram import Bot, Message
from telegram.error import TelegramError
import config

logger = logging.getLogger(__name__)


def is_admin(user_id: int) -> bool:
    return user_id in config.ADMIN_IDS


async def broadcast_message(bot: Bot, msg: Message, user_ids: list) -> tuple:
    success = 0
    fail    = 0
    for uid in user_ids:
        try:
            if msg.text:
                await bot.send_message(chat_id=uid, text=msg.text, parse_mode="Markdown")
            elif msg.photo:
                await bot.send_photo(chat_id=uid, photo=msg.photo[-1].file_id, caption=msg.caption or "")
            elif msg.video:
                await bot.send_video(chat_id=uid, video=msg.video.file_id, caption=msg.caption or "")
            elif msg.document:
                await bot.send_document(chat_id=uid, document=msg.document.file_id, caption=msg.caption or "")
            elif msg.voice:
                await bot.send_voice(chat_id=uid, voice=msg.voice.file_id, caption=msg.caption or "")
            elif msg.audio:
                await bot.send_audio(chat_id=uid, audio=msg.audio.file_id, caption=msg.caption or "")
            elif msg.sticker:
                await bot.send_sticker(chat_id=uid, sticker=msg.sticker.file_id)
            elif msg.animation:
                await bot.send_animation(chat_id=uid, animation=msg.animation.file_id, caption=msg.caption or "")
            else:
                await msg.forward(chat_id=uid)
            success += 1
        except TelegramError as e:
            logger.warning(f"[BROADCAST] ❌ {uid}: {e}")
            fail += 1

    logger.info(f"[BROADCAST] ✅ {success} | ❌ {fail}")
    return success, fail
