"""Notes2Cards Telegram bot: photo of highlighted notes -> word pairs -> CSV / Anki TXT.

Run:  python bot.py      (polling: the bot works while this runs, no server needed)
"""
from __future__ import annotations

import html
import logging
from functools import wraps
from io import BytesIO

from telegram import InlineKeyboardButton, InlineKeyboardMarkup, InputFile, Update
from telegram.constants import ChatAction, ParseMode
from telegram.ext import (
    Application,
    CallbackQueryHandler,
    CommandHandler,
    ContextTypes,
    MessageHandler,
    filters,
)

from notes2cards.config import (
    COLOURS,
    DEFAULT_ENGLISH_COLOUR,
    DEFAULT_LANG,
    DEFAULT_TARGET_COLOUR,
    LANGUAGES,
    Settings,
)
from notes2cards.edits import HELP as EDIT_HELP
from notes2cards.edits import EditError, apply_edits
from notes2cards.export import append_cards, archive_master, count_cards, delete_master, ensure_master, master_path
from notes2cards.models import Extraction
from notes2cards.storage import Store
from notes2cards.vision import Vision

logging.basicConfig(format="%(asctime)s %(levelname)s %(name)s: %(message)s", level=logging.INFO)
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("notes2cards")

SETTINGS = Settings()
STORE: Store
VISION: Vision

GROUP_ICON = {"shape": "▢", "order": "→", "proximity": "↔"}


# ---------- helpers ----------

def prefs(ctx: ContextTypes.DEFAULT_TYPE) -> dict:
    d = ctx.chat_data
    d.setdefault("lang", DEFAULT_LANG)
    d.setdefault("fmt", "csv")
    d.setdefault("target_colour", DEFAULT_TARGET_COLOUR)
    d.setdefault("english_colour", DEFAULT_ENGLISH_COLOUR)
    d.setdefault("tag", "")
    return d


def allowed(func):
    @wraps(func)
    async def wrapper(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
        user = update.effective_user
        if SETTINGS.allowed_user_ids and (not user or user.id not in SETTINGS.allowed_user_ids):
            if update.effective_message:
                await update.effective_message.reply_text(
                    f"This is a private bot. Your Telegram user id is {user.id if user else '?'}."
                )
            return
        return await func(update, ctx)

    return wrapper


def esc(text: str) -> str:
    return html.escape(text, quote=False)


def preview_text(ex: Extraction, lang: str) -> str:
    lines = [f"<b>{len(ex.pairs)} pair(s) found</b> · {LANGUAGES.get(lang, lang)}"]
    if not ex.pairs:
        lines.append("Nothing highlighted was found. Check the colours with /colours.")
    for i, p in enumerate(ex.pairs, 1):
        flag = " ⚠️" if p.confidence < 0.6 or not (p.target and p.english) else ""
        target = esc(p.target) if p.target else "<i>(missing)</i>"
        english = esc(p.english) if p.english else "<i>(missing)</i>"
        if p.filled == "target":
            target += " 🤖"
        elif p.filled == "english":
            english += " 🤖"
        line = f"{i}. {GROUP_ICON.get(p.grouping, '')} <b>{target}</b> = {english}{flag}"
        if p.note:
            line += f"\n    <i>{esc(p.note)}</i>"
        lines.append(line)
    for w in ex.warnings:
        lines.append(f"⚠️ {esc(w)}")
    lines.append("")
    lines.append("▢ paired by your shape · → paired by order · ↔ paired by nearness")
    if any(p.filled for p in ex.pairs):
        lines.append("🤖 you highlighted only one side, so the AI wrote this one. Check it.")
    lines.append("Reply with fixes (send /fix for how), or tap Save.")
    text = "\n".join(lines)
    return text if len(text) < 4000 else text[:3990] + "…"


def preview_keyboard() -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton("✅ Save", callback_data="save"), InlineKeyboardButton("🗑 Discard", callback_data="discard")]]
    )


def lang_keyboard(prefix: str) -> InlineKeyboardMarkup:
    return InlineKeyboardMarkup(
        [[InlineKeyboardButton(name, callback_data=f"{prefix}:{code}") for code, name in LANGUAGES.items()]]
    )


async def send_master(message, chat_id: int, lang: str, fmt: str, new: int | None = None):
    """Send the growing file for one language (all cards ever saved, newest at the bottom)."""
    ensure_master(SETTINGS.export_dir, lang, STORE.cards(chat_id, lang))
    path = master_path(SETTINGS.export_dir, lang, fmt)
    total = count_cards(path)
    caption = f"{LANGUAGES[lang]}: {total} card(s) in total"
    if new is not None:
        caption += f" · {new} new, added at the end"
    await message.reply_document(InputFile(BytesIO(path.read_bytes()), filename=path.name), caption=caption)


# ---------- commands ----------

@allowed
async def start(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    p = prefs(ctx)
    await update.message.reply_text(
        "<b>Notes → flashcards</b>\n\n"
        f"1. Highlight the word in <b>{p['target_colour']}</b> and its English meaning in <b>{p['english_colour']}</b> "
        "(phone markup or a real highlighter).\n"
        "2. If your notes aren't in neat rows, draw a rectangle or circle around each word + meaning. "
        "Skip this when the notes are in order.\n"
        "3. Send the photo here (sending it <i>as a file</i> keeps it sharper).\n"
        "   Highlighted only one side? The bot writes the other side (marked 🤖).\n"
        "4. Check the list, fix anything, tap <b>Save</b>. Your one file per language grows "
        "with each save; you always get the full, updated file back.\n\n"
        f"Language now: <b>{LANGUAGES[p['lang']]}</b> · format: <b>{p['fmt']}</b>\n"
        "Commands: /lang /colours /format /tag /export /stats /clear /fix /help",
        parse_mode=ParseMode.HTML,
    )


@allowed
async def lang_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    p = prefs(ctx)
    if ctx.args and ctx.args[0].lower() in LANGUAGES:
        p["lang"] = ctx.args[0].lower()
        await update.message.reply_text(f"Language set to {LANGUAGES[p['lang']]}.")
    else:
        await update.message.reply_text("Pick the language of your notes:", reply_markup=lang_keyboard("lang"))


@allowed
async def format_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    p = prefs(ctx)
    if ctx.args and ctx.args[0].lower() in ("csv", "txt"):
        p["fmt"] = ctx.args[0].lower()
        await update.message.reply_text(
            f"Files will be {p['fmt'].upper()}." + (" TXT is ready for Anki import." if p["fmt"] == "txt" else "")
        )
    else:
        await update.message.reply_text(f"Format now: {p['fmt']}. Use /format csv or /format txt.")


@allowed
async def colours_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    p = prefs(ctx)
    args = [a.lower() for a in ctx.args]
    if len(args) == 2 and all(a in COLOURS for a in args) and args[0] != args[1]:
        p["target_colour"], p["english_colour"] = args
        await update.message.reply_text(f"Target language = {args[0]}, English = {args[1]}.")
    else:
        await update.message.reply_text(
            f"Now: target = {p['target_colour']}, English = {p['english_colour']}.\n"
            f"Change with /colours <target> <english>, e.g. /colours pink blue\n"
            f"Colours: {', '.join(COLOURS)}"
        )


@allowed
async def tag_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    p = prefs(ctx)
    if not ctx.args:
        await update.message.reply_text(f"Tag now: {p['tag'] or '(none)'}. Use /tag lesson3, or /tag off.")
        return
    p["tag"] = "" if ctx.args[0].lower() == "off" else "_".join(ctx.args)
    await update.message.reply_text(f"New cards will be tagged: {p['tag'] or '(none)'}")


@allowed
async def fix_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(EDIT_HELP, parse_mode=ParseMode.HTML)


@allowed
async def export_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    p = prefs(ctx)
    lang, fmt = None, p["fmt"]
    for a in (a.lower() for a in ctx.args):
        if a in LANGUAGES:
            lang = a
        elif a in ("csv", "txt"):
            fmt = a
    chat_id = update.effective_chat.id
    langs = [lang] if lang else [l for l in LANGUAGES if STORE.counts(chat_id).get(l)]
    langs = [l for l in langs if STORE.counts(chat_id).get(l)]
    if not langs:
        await update.message.reply_text("No saved cards yet" + (f" for {LANGUAGES[lang]}." if lang else "."))
        return
    for l in langs:
        await send_master(update.message, chat_id, l, fmt)


@allowed
async def stats_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    counts = STORE.counts(update.effective_chat.id)
    if not counts:
        await update.message.reply_text("No saved cards yet.")
        return
    lines = [f"{LANGUAGES.get(k, k)}: {v}" for k, v in counts.items()]
    await update.message.reply_text("Saved cards\n" + "\n".join(lines))


@allowed
async def clear_cmd(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    await update.message.reply_text(
        "Start over for which language? You'll choose next whether to keep a backup.",
        reply_markup=lang_keyboard("clear"),
    )


# ---------- photos and fixes ----------

@allowed
async def on_image(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    p = prefs(ctx)
    msg = update.message
    caption = (msg.caption or "").lower().split()
    lang = next((w for w in caption if w in LANGUAGES), p["lang"])

    if msg.photo:
        tg_file = await msg.photo[-1].get_file()
        mime = "image/jpeg"
    else:
        tg_file = await msg.document.get_file()
        mime = msg.document.mime_type or "image/jpeg"

    await ctx.bot.send_chat_action(msg.chat_id, ChatAction.TYPING)
    status = await msg.reply_text(f"Reading your {LANGUAGES[lang]} notes…")
    try:
        image = bytes(await tg_file.download_as_bytearray())
        ex = await VISION.extract(image, mime, lang, p["target_colour"], p["english_colour"])
    except Exception as e:  # network, quota or parsing problems
        log.exception("vision failed")
        await status.edit_text(f"Sorry, reading the photo failed: {e.__class__.__name__}. Try again in a minute.")
        return

    if ex.language in LANGUAGES and ex.language != lang:
        ex.warnings.append(f"The notes look like {LANGUAGES[ex.language]}; saving as {LANGUAGES[lang]}. "
                           f"Use /lang {ex.language} and resend if that's wrong.")
    ctx.chat_data["pending"] = {"pairs": [q.model_dump() for q in ex.pairs], "lang": lang, "warnings": ex.warnings}
    await status.edit_text(preview_text(ex, lang), parse_mode=ParseMode.HTML, reply_markup=preview_keyboard())


def pending_extraction(ctx) -> Extraction | None:
    pend = ctx.chat_data.get("pending")
    if not pend:
        return None
    return Extraction(language=pend["lang"], shapes_found=False, pairs=pend["pairs"], warnings=pend.get("warnings", []))


@allowed
async def on_text(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    ex = pending_extraction(ctx)
    if not ex:
        await update.message.reply_text("Send a photo of your highlighted notes. /help shows how.")
        return
    try:
        ex.pairs = apply_edits(ex.pairs, update.message.text)
    except EditError as e:
        await update.message.reply_text(f"{e}\n\nSend /fix for the edit commands.")
        return
    ex.warnings = []
    ctx.chat_data["pending"]["pairs"] = [q.model_dump() for q in ex.pairs]
    ctx.chat_data["pending"]["warnings"] = []
    await update.message.reply_text(
        preview_text(ex, ex.language), parse_mode=ParseMode.HTML, reply_markup=preview_keyboard()
    )


# ---------- buttons ----------

@allowed
async def on_button(update: Update, ctx: ContextTypes.DEFAULT_TYPE):
    q = update.callback_query
    await q.answer()
    p = prefs(ctx)
    data = q.data or ""

    if data.startswith("lang:"):
        p["lang"] = data.split(":", 1)[1]
        await q.edit_message_text(f"Language set to {LANGUAGES[p['lang']]}.")
    elif data.startswith("clear:"):
        lang = data.split(":", 1)[1]
        n = STORE.counts(update.effective_chat.id).get(lang, 0)
        await q.edit_message_text(
            f"{LANGUAGES[lang]}: {n} saved card(s) and the file {LANGUAGES[lang]}_cards.csv/.txt.\n\n"
            "• <b>Keep a backup</b>: the file is renamed on the tablet and a fresh one starts.\n"
            "• <b>Delete for good</b>: the cards, the file and any old backups for this language are removed. "
            "This can't be undone.",
            parse_mode=ParseMode.HTML,
            reply_markup=InlineKeyboardMarkup([
                [InlineKeyboardButton("🗂 Keep a backup", callback_data=f"clearkeep:{lang}")],
                [InlineKeyboardButton("🗑 Delete for good", callback_data=f"cleardel:{lang}")],
                [InlineKeyboardButton("Cancel", callback_data="clearcancel")],
            ]),
        )
    elif data.startswith("clearkeep:"):
        lang = data.split(":", 1)[1]
        n = STORE.clear(update.effective_chat.id, lang)
        moved = archive_master(SETTINGS.export_dir, lang)
        kept = f"\nBackup kept on the tablet: {', '.join(m.name for m in moved)}" if moved else ""
        await q.edit_message_text(f"Cleared {n} {LANGUAGES[lang]} card(s). A new file starts with your next save.{kept}")
    elif data.startswith("cleardel:"):
        lang = data.split(":", 1)[1]
        n = STORE.clear(update.effective_chat.id, lang)
        removed = delete_master(SETTINGS.export_dir, lang, include_backups=True)
        await q.edit_message_text(
            f"Deleted {n} {LANGUAGES[lang]} card(s) and {len(removed)} file(s) for good. "
            "A new file starts with your next save."
        )
    elif data == "clearcancel":
        await q.edit_message_text("Cancelled. Nothing was deleted.")
    elif data == "discard":
        ctx.chat_data.pop("pending", None)
        await q.edit_message_reply_markup(None)
        await q.message.reply_text("Discarded.")
    elif data == "save":
        ex = pending_extraction(ctx)
        if not ex or not ex.pairs:
            await q.message.reply_text("Nothing to save. Send a new photo.")
            return
        complete = [x for x in ex.pairs if x.target and x.english]
        incomplete = len(ex.pairs) - len(complete)
        chat_id = update.effective_chat.id
        saved, skipped = STORE.add(chat_id, ex.language, complete, p["tag"])
        append_cards(SETTINGS.export_dir, ex.language, saved)
        ctx.chat_data.pop("pending", None)
        await q.edit_message_reply_markup(None)
        note = f"Saved {len(saved)} card(s)."
        if skipped:
            note += f" {skipped} already saved before."
        if incomplete:
            note += f" {incomplete} skipped because one side was empty."
        await q.message.reply_text(note)
        await send_master(q.message, chat_id, ex.language, p["fmt"], new=len(saved))


async def on_error(update: object, ctx: ContextTypes.DEFAULT_TYPE):
    log.exception("Unhandled error", exc_info=ctx.error)


def main():
    global STORE, VISION
    problems = SETTINGS.check()
    if problems:
        raise SystemExit("Setup needed:\n- " + "\n- ".join(problems))
    STORE = Store(SETTINGS.db_path)
    VISION = Vision(SETTINGS)
    if not SETTINGS.mock_vision:
        try:
            log.info("Using Gemini model: %s", VISION.resolve_model())
        except Exception as e:
            raise SystemExit(f"Could not reach Gemini or find a model: {e}\n"
                             "Check GEMINI_API_KEY in .env, or run: python list_models.py")

    app = Application.builder().token(SETTINGS.telegram_token).build()
    app.add_handler(CommandHandler(["start", "help"], start))
    app.add_handler(CommandHandler("lang", lang_cmd))
    app.add_handler(CommandHandler("format", format_cmd))
    app.add_handler(CommandHandler(["colours", "colors"], colours_cmd))
    app.add_handler(CommandHandler("tag", tag_cmd))
    app.add_handler(CommandHandler("fix", fix_cmd))
    app.add_handler(CommandHandler("export", export_cmd))
    app.add_handler(CommandHandler("stats", stats_cmd))
    app.add_handler(CommandHandler("clear", clear_cmd))
    app.add_handler(CommandHandler("delete", clear_cmd))  # same choice screen as /clear
    app.add_handler(MessageHandler(filters.PHOTO | filters.Document.IMAGE, on_image))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, on_text))
    app.add_handler(CallbackQueryHandler(on_button))
    app.add_error_handler(on_error)

    log.info("Bot running%s. Press Ctrl+C to stop.", " in MOCK mode" if SETTINGS.mock_vision else "")
    app.run_polling(allowed_updates=Update.ALL_TYPES)


if __name__ == "__main__":
    main()
