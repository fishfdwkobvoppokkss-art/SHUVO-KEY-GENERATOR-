"""
SHUVO Key Generator Bot — Railway deployment (standalone, no extra files needed)
All key operations go through the Render API via HTTP.

Set these environment variables on Railway:
  API_BASE_URL   → your Render API URL  e.g. https://shuvo-api.onrender.com
  API_MASTER_KEY → master key           e.g. SHUVO_MASTER_KEY

Run: python bot_railway.py
"""

import asyncio
import datetime
import os
import re
import sys
import time

import requests as http_requests
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    ConversationHandler,
    MessageHandler,
    filters,
)

# ── Config ─────────────────────────────────────────────────────────────────────

BOT_TOKEN    = "8426512063:AAG9qyfDJtfJqi1e2LIdM_wkn_zdQNFuzD0"
BOT_PASSWORD = "shuvo123"

# Set these on Railway's environment variables panel
API_BASE_URL   = os.environ.get("API_BASE_URL", "https://link-bypass-api-kl1p.onrender.com").rstrip("/")
API_MASTER_KEY = os.environ.get("API_MASTER_KEY", "SHUVO_MASTER_KEY")

PASSWORD, ENTER_EXPIRE = range(2)


# ── API helpers ────────────────────────────────────────────────────────────────

def _headers() -> dict:
    return {"X-API-Key": API_MASTER_KEY, "Content-Type": "application/json"}


def api_add_key(label: str, expires_seconds: int | None) -> dict:
    r = http_requests.post(
        f"{API_BASE_URL}/api/keys/add",
        json={"label": label, "prefix": "SHUVO", "expires_seconds": expires_seconds},
        headers=_headers(),
        timeout=15,
    )
    return r.json()


def api_list_keys() -> list:
    r = http_requests.get(
        f"{API_BASE_URL}/api/keys/list",
        headers=_headers(),
        timeout=15,
    )
    data = r.json()
    return data.get("user_keys", [])


def api_delete_key(key: str) -> bool:
    r = http_requests.post(
        f"{API_BASE_URL}/api/keys/delete",
        json={"key": key},
        headers=_headers(),
        timeout=15,
    )
    return r.json().get("success", False)


def api_toggle_key(key: str, active: bool) -> bool:
    r = http_requests.post(
        f"{API_BASE_URL}/api/keys/toggle",
        json={"key": key, "active": active},
        headers=_headers(),
        timeout=15,
    )
    return r.json().get("success", False)


# ── Duration parser ────────────────────────────────────────────────────────────

_PATTERNS = [
    (r"^(\d+)\s*y(?:ear)?s?$",        365 * 86400),
    (r"^(\d+)\s*mo(?:nth)?s?$",       30  * 86400),
    (r"^(\d+)\s*w(?:eek)?s?$",        7   * 86400),
    (r"^(\d+)\s*d(?:ay)?s?$",         86400),
    (r"^(\d+)\s*h(?:our)?s?$",        3600),
    (r"^(\d+)\s*m(?:in(?:ute)?s?)?$", 60),
    (r"^(\d+)\s*s(?:ec(?:ond)?s?)?$", 1),
]
_FOREVER_KW = {"0", "forever", "lifetime", "all", "alltime", "all time", "unlimited", "never"}


def parse_duration(text: str):
    t = text.strip().lower()
    if t in _FOREVER_KW:
        return None, "♾ Lifetime (no expiry)"
    for pattern, multiplier in _PATTERNS:
        m = re.match(pattern, t)
        if m:
            val  = int(m.group(1))
            secs = val * multiplier
            if multiplier == 365 * 86400:   label = f"{val} year{'s' if val!=1 else ''}"
            elif multiplier == 30 * 86400:  label = f"{val} month{'s' if val!=1 else ''}"
            elif multiplier == 7  * 86400:  label = f"{val} week{'s' if val!=1 else ''}"
            elif multiplier == 86400:       label = f"{val} day{'s' if val!=1 else ''}"
            elif multiplier == 3600:        label = f"{val} hour{'s' if val!=1 else ''}"
            elif multiplier == 60:          label = f"{val} minute{'s' if val!=1 else ''}"
            else:                           label = f"{val} second{'s' if val!=1 else ''}"
            return secs, label
    return None   # invalid


# ── Keyboards ──────────────────────────────────────────────────────────────────

def _main_menu_kb():
    return InlineKeyboardMarkup([[
        InlineKeyboardButton("🔑 Generate New Key", callback_data="gen_key")
    ]])


# ── /start ────────────────────────────────────────────────────────────────────

async def cmd_start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    context.user_data.clear()
    await update.message.reply_text(
        "🔐 *SHUVO API Bot*\n\nPlease enter the password to continue:",
        parse_mode="Markdown",
    )
    return PASSWORD


async def got_password(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.message.text.strip() != BOT_PASSWORD:
        await update.message.reply_text(
            "❌ *Wrong password!*\n\nSend /start to try again.",
            parse_mode="Markdown",
        )
        return ConversationHandler.END

    if not API_BASE_URL:
        await update.message.reply_text(
            "⚠️ *API_BASE_URL not set!*\n\n"
            "Set the `API_BASE_URL` environment variable on Railway to your Render API URL.",
            parse_mode="Markdown",
        )
        return ConversationHandler.END

    context.user_data["auth"] = True
    await update.message.reply_text(
        "✅ *Access granted!*\n\n"
        "Welcome to SHUVO API Key Manager.\n"
        "Tap below to generate an API key 👇",
        reply_markup=_main_menu_kb(),
        parse_mode="Markdown",
    )
    return ConversationHandler.END


# ── Step 1: Click "Generate New Key" ──────────────────────────────────────────

async def cb_gen_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    if not context.user_data.get("auth"):
        await query.edit_message_text("🔒 Session expired. Send /start to login again.")
        return ConversationHandler.END

    await query.edit_message_text(
        "⏰ *Enter key expiry duration:*\n\n"
        "Type how long the key should be valid.\n\n"
        "*Examples:*\n"
        "`30s` — 30 seconds\n"
        "`15m` — 15 minutes\n"
        "`6h` — 6 hours\n"
        "`7d` — 7 days\n"
        "`3mo` — 3 months\n"
        "`1y` — 1 year\n"
        "`0` — Lifetime (no expiry)",
        parse_mode="Markdown",
    )
    return ENTER_EXPIRE


# ── Step 2: Expiry duration ────────────────────────────────────────────────────

async def got_expire(update: Update, context: ContextTypes.DEFAULT_TYPE):
    text   = update.message.text.strip()
    parsed = parse_duration(text)

    if parsed is None:
        await update.message.reply_text(
            "❌ *Could not understand that duration.*\n\n"
            "Try something like `7d`, `12h`, `30m`, `1y`, or `0` for lifetime.",
            parse_mode="Markdown",
        )
        return ENTER_EXPIRE

    exp_secs, exp_label = parsed
    user  = update.effective_user
    label = f"bot@{user.username or user.id}"

    try:
        entry = await asyncio.to_thread(api_add_key, label, exp_secs)
        if not entry.get("success"):
            raise ValueError(entry.get("error", "API error"))

        key = entry["key"]

        expire_line = f"*{exp_label}*"
        if exp_secs is not None:
            until = datetime.datetime.utcfromtimestamp(time.time() + exp_secs)
            expire_line += f"\n   _(until {until.strftime('%Y-%m-%d %H:%M')} UTC)_"

        kb = [
            [InlineKeyboardButton("🗑 Revoke This Key", callback_data=f"revoke_{key}")],
            [InlineKeyboardButton("➕ Generate More Key", callback_data="gen_key")],
        ]

        await update.message.reply_text(
            f"✅ *Key Generated Successfully!*\n\n"
            f"🔑 *API Key:*\n`{key}`\n\n"
            f"⏰ *Expires:* {expire_line}\n\n"
            f"📌 *Usage:*\n"
            f"`{API_BASE_URL}/api/bypass?url=LINK&key={key}`\n\n"
            f"Or via header:\n`X-API-Key: {key}`",
            reply_markup=InlineKeyboardMarkup(kb),
            parse_mode="Markdown",
        )
    except Exception as e:
        kb = [[InlineKeyboardButton("🔄 Try Again", callback_data="gen_key")]]
        await update.message.reply_text(
            f"❌ *Failed to generate key:*\n`{e}`",
            reply_markup=InlineKeyboardMarkup(kb),
            parse_mode="Markdown",
        )

    return ConversationHandler.END


# ── /keys — list with toggle / revoke ─────────────────────────────────────────

def _secs_to_human(secs: float) -> str:
    secs = int(secs)
    if secs <= 0:
        return "expired"
    for div, unit in [(31536000, "y"), (2592000, "mo"), (604800, "w"),
                      (86400, "d"), (3600, "h"), (60, "m"), (1, "s")]:
        if secs >= div:
            return f"{secs // div}{unit}"
    return f"{secs}s"


def _build_keys_page(keys: list, now: float):
    if not keys:
        return (
            "📭 *No API keys yet.*\n\nGenerate one first!",
            InlineKeyboardMarkup([[InlineKeyboardButton("🔑 Generate New Key", callback_data="gen_key")]])
        )

    lines   = [f"🗝 *API Keys* — {len(keys)} total\n"]
    kb_rows = []

    for e in keys:
        key        = e["key"]
        active     = e.get("active", True)
        expired    = e.get("expired", False)
        expires_at = e.get("expires_at")
        usage      = e.get("usage_count", 0)

        if expired:         status = "⌛ Expired"
        elif not active:    status = "⛔ Off"
        else:               status = "✅ On"

        if expires_at is None:  exp_str = "♾ lifetime"
        elif expired:           exp_str = "expired"
        else:                   exp_str = f"{_secs_to_human(expires_at - now)} left"

        lines.append(f"🔑 `{key}`")
        lines.append(f"   {status} | {exp_str} | used {usage}x\n")

        if not active or expired:
            tog_label, tog_cbd = "🟢 Enable",  f"kton_{key}"
        else:
            tog_label, tog_cbd = "🔴 Disable", f"ktoff_{key}"

        kb_rows.append([
            InlineKeyboardButton(tog_label,   callback_data=tog_cbd),
            InlineKeyboardButton("🗑 Revoke", callback_data=f"revoke_{key}"),
        ])

    kb_rows.append([InlineKeyboardButton("🔑 Generate New Key", callback_data="gen_key")])
    return "\n".join(lines), InlineKeyboardMarkup(kb_rows)


async def cmd_keys(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if not context.user_data.get("auth"):
        await update.message.reply_text("🔒 Please /start and login first.")
        return
    try:
        keys = await asyncio.to_thread(api_list_keys)
    except Exception as e:
        await update.message.reply_text(f"❌ Could not reach API: `{e}`", parse_mode="Markdown")
        return
    text, kb = _build_keys_page(keys, time.time())
    await update.message.reply_text(text, reply_markup=kb, parse_mode="Markdown")


async def cb_toggle_key(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    data   = query.data
    enable = data.startswith("kton_")
    key    = data[5:]

    try:
        success = await asyncio.to_thread(api_toggle_key, key, enable)
    except Exception:
        success = False

    if success:
        keys = await asyncio.to_thread(api_list_keys)
        text, kb = _build_keys_page(keys, time.time())
        await query.edit_message_text(text, reply_markup=kb, parse_mode="Markdown")
    else:
        await query.answer("Failed to toggle key.", show_alert=True)


async def cb_revoke(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()

    key = query.data[len("revoke_"):]

    try:
        success = await asyncio.to_thread(api_delete_key, key)
    except Exception:
        success = False

    if success:
        keys = await asyncio.to_thread(api_list_keys)
        text, kb = _build_keys_page(keys, time.time())
        await query.edit_message_text(
            f"🗑 *Revoked:* `{key}`\n\n{text}",
            reply_markup=kb,
            parse_mode="Markdown",
        )
    else:
        await query.answer("Key not found or already revoked.", show_alert=True)


async def cb_cancel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    if update.callback_query:
        await update.callback_query.answer()
        await update.callback_query.edit_message_text("❌ Cancelled. Send /start to begin again.")
    else:
        await update.message.reply_text("❌ Cancelled. Send /start to begin again.")
    return ConversationHandler.END


# ── Main ──────────────────────────────────────────────────────────────────────

async def main():
    app = Application.builder().token(BOT_TOKEN).build()

    conv = ConversationHandler(
        entry_points=[
            CommandHandler("start", cmd_start),
            CallbackQueryHandler(cb_gen_key, pattern="^gen_key$"),
        ],
        states={
            PASSWORD:     [MessageHandler(filters.TEXT & ~filters.COMMAND, got_password)],
            ENTER_EXPIRE: [MessageHandler(filters.TEXT & ~filters.COMMAND, got_expire)],
        },
        fallbacks=[
            CommandHandler("cancel", cb_cancel),
            CallbackQueryHandler(cb_cancel, pattern="^cancel$"),
        ],
        per_message=False,
        allow_reentry=True,
    )

    app.add_handler(conv)
    app.add_handler(CommandHandler("keys", cmd_keys))
    app.add_handler(CallbackQueryHandler(cb_revoke,     pattern="^revoke_"))
    app.add_handler(CallbackQueryHandler(cb_toggle_key, pattern="^kt(on|off)_"))

    await app.initialize()
    await app.start()
    await app.updater.start_polling(
        allowed_updates=Update.ALL_TYPES,
        drop_pending_updates=True,
    )
    print("SHUVO Key Generator Bot is running ✓")
    try:
        while True:
            await asyncio.sleep(3600)
    except (asyncio.CancelledError, KeyboardInterrupt):
        pass
    finally:
        await app.updater.stop()
        await app.stop()
        await app.shutdown()


if __name__ == "__main__":
    asyncio.run(main())
