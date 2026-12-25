import os
import shutil
import logging
from typing import Optional, Set
import httpx
from telegram import BotCommand, MenuButtonCommands, Update
from telegram.ext import (
    Application,
    ApplicationBuilder,
    CommandHandler,
    MessageHandler,
    filters,
    ContextTypes,
    InlineQueryHandler,
    CallbackQueryHandler,
)
from telegram.request import HTTPXRequest
from dotenv import load_dotenv

# Import handlers and services
from services.downloader import DownloaderService
from handlers.video import (
    VideoHandler,
    build_dm_reply_keyboard,
    build_start_inline_keyboard,
    send_with_retry,
)

# Setup logging and silence noisy httpx/httpcore polling logs
logging.basicConfig(
    format="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
    level=logging.INFO,
)
logging.getLogger("httpx").setLevel(logging.WARNING)
logging.getLogger("httpcore").setLevel(logging.WARNING)
logger = logging.getLogger(__name__)

# Load local environment variables
load_dotenv()


def cleanup_temp_dir(temp_dir: str = "temp") -> None:
    """
    Purges any orphaned temporary files from previous container runs on startup.
    """
    if not os.path.isdir(temp_dir):
        os.makedirs(temp_dir, exist_ok=True)
        return
    for entry in os.listdir(temp_dir):
        full_path = os.path.join(temp_dir, entry)
        try:
            if os.path.isfile(full_path) or os.path.islink(full_path):
                os.unlink(full_path)
            elif os.path.isdir(full_path):
                shutil.rmtree(full_path, ignore_errors=True)
        except Exception as e:
            logger.debug(f"Could not remove stale temp item {full_path}: {e}")


def parse_allowed_user_ids(raw: Optional[str]) -> Optional[Set[int]]:
    """
    Parses comma-separated Telegram user IDs from ALLOWED_USER_IDS.
    Returns None when unset/empty (no allowlist restriction).
    """
    if not raw or not raw.strip():
        return None
    allowed: Set[int] = set()
    for part in raw.split(","):
        cleaned = part.strip()
        if cleaned.isdigit():
            allowed.add(int(cleaned))
        elif cleaned:
            logger.warning(f"Ignoring invalid entry in ALLOWED_USER_IDS: {cleaned!r}")
    return allowed or None


BOT_DESCRIPTION = (
    "Send any Instagram, Facebook, or TikTok link to download clean videos, "
    "uncropped photos, and multi-slide carousels.\n\n"
    "• In DMs & Groups: Paste a link and tap Download.\n"
    "• YouTube: Reply /dl or send /dl <link>.\n"
    "• 1-on-1 Chats: Type @metahaterbot <link> to embed media directly in any chat."
)

BOT_SHORT_DESCRIPTION = (
    "Clean media downloader for Instagram, Facebook, TikTok & YouTube — "
    "uncropped carousels & inline mode."
)


async def post_init(application: Application) -> None:
    """
    Registers Telegram command menu, Menu button, empty-DM description, and
    profile short description on startup.
    """
    commands = [
        BotCommand("dl", "Download IG, TikTok, FB, or YT link"),
        BotCommand("help", "How to convert links & use inline mode"),
        BotCommand("start", "Welcome & quick-action buttons"),
    ]
    for label, coro in (
        ("set_my_commands", application.bot.set_my_commands(commands)),
        ("set_chat_menu_button", application.bot.set_chat_menu_button(menu_button=MenuButtonCommands())),
        ("set_my_description", application.bot.set_my_description(description=BOT_DESCRIPTION)),
        (
            "set_my_short_description",
            application.bot.set_my_short_description(short_description=BOT_SHORT_DESCRIPTION),
        ),
    ):
        try:
            await coro
        except Exception as e:
            logger.warning(f"Could not register {label} on startup: {e}")
    logger.info("Finished registering Telegram bot UI metadata (commands, menu button, descriptions).")


async def start_cmd(update: Update, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Command /start & /help: Welcomes the user and explains supported platforms & features.
    """
    if not update.message:
        return
    allowed_ids = context.application.bot_data.get("allowed_user_ids")
    user_id = update.effective_user.id if update.effective_user else None
    if allowed_ids is not None and user_id not in allowed_ids:
        logger.debug(f"Ignored /start from unauthorized user {user_id}")
        return

    bot_username = (getattr(context.bot, "username", None) or "metahaterbot").lstrip("@")
    is_private = bool(getattr(update.message, "chat", None) and update.message.chat.type == "private")

    welcome_text = (
        "👋 *Welcome to MetaHaterBot v2.1!*\n\n"
        "📹 *Supported Platforms & Media*:\n"
        "• *Instagram* (Reels, Video Posts, Full-Scale Uncropped Images & Multi-Slide Carousels)\n"
        "• *Facebook* (Reels, Watch Videos & Mobile Share Links)\n"
        "• *TikTok* (Videos & Photo Posts)\n"
        "• *YouTube* (Videos & Shorts — manual trigger)\n\n"
        "⚡ *How to use*:\n"
        "• *Bot DM*: Paste any Instagram, Facebook, or TikTok link and tap *📥 Download* (buttons stay visible here).\n"
        "• *Groups*: Paste a link and tap *📥 Download* (prompt auto-hides after 45s if untouched).\n"
        f"• *YouTube / Manual Download*: Reply `/dl` (or `@{bot_username}`) to any link, or send `/dl <link>`.\n"
        f"• *1-on-1 Private Chats*: Type `@{bot_username} <link>` (or just `@{bot_username} ` to pick a recent link) and tap *📥 Load Media*. Multi-slide carousels include `[ ◀️ Prev | 1/N | Next ▶️ ]` buttons right inside your chat!\n"
        "• *Expandable Captions*: Original post captions are attached in a clean expandable quote block.\n\n"
        "Commands:\n"
        "• `/start` or `/help` - Show this help message\n"
        "• `/dl <link>` - Manually trigger download for any Instagram, Facebook, TikTok, or YouTube link"
    )

    await send_with_retry(
        lambda: update.message.reply_text(
            welcome_text,
            parse_mode="Markdown",
            reply_markup=build_start_inline_keyboard(bot_username),
        ),
        op_name="start_cmd.reply_text",
    )

    if is_private:
        await send_with_retry(
            lambda: update.message.reply_text(
                "👇 Quick buttons added below for easy access.",
                reply_markup=build_dm_reply_keyboard(),
            ),
            op_name="start_cmd.reply_keyboard",
        )


async def error_handler(update: object, context: ContextTypes.DEFAULT_TYPE) -> None:
    """
    Global error handler for logging transient network errors cleanly.
    """
    logger.warning(f"Update caused error: {context.error}")


def main():
    bot_token = os.getenv("TELEGRAM_BOT_TOKEN")

    if not bot_token:
        logger.critical("TELEGRAM_BOT_TOKEN is missing from .env. Please set it. Exiting.")
        return

    allowed_user_ids = parse_allowed_user_ids(os.getenv("ALLOWED_USER_IDS"))
    if allowed_user_ids is not None:
        logger.info(f"Access restricted to {len(allowed_user_ids)} allowed Telegram user ID(s).")

    # Purge any leftover files in temp/ on startup
    cleanup_temp_dir("temp")

    # Initialize Services & Handlers
    downloader_service = DownloaderService("temp")
    video_handler = VideoHandler(downloader_service, allowed_user_ids=allowed_user_ids)

    # Configure resilient HTTPX requests with transport-level retries for transient TCP resets
    api_request = HTTPXRequest(
        connection_pool_size=8,
        connect_timeout=15.0,
        read_timeout=30.0,
        write_timeout=120.0,
        pool_timeout=15.0,
        httpx_kwargs={"transport": httpx.AsyncHTTPTransport(retries=3)},
    )
    polling_request = HTTPXRequest(
        connection_pool_size=4,
        connect_timeout=15.0,
        read_timeout=30.0,
        write_timeout=30.0,
        pool_timeout=15.0,
        httpx_kwargs={"transport": httpx.AsyncHTTPTransport(retries=3)},
    )

    # Initialize Bot Application
    app = (
        ApplicationBuilder()
        .token(bot_token)
        .request(api_request)
        .get_updates_request(polling_request)
        .post_init(post_init)
        .build()
    )
    app.bot_data["allowed_user_ids"] = allowed_user_ids

    # Register Commands
    app.add_handler(CommandHandler(["start", "help"], start_cmd))
    app.add_handler(CommandHandler(["dl", "download"], video_handler.handle_message))

    # Register Inline Query Handler for 1-on-1 chats and groups
    app.add_handler(InlineQueryHandler(video_handler.handle_inline_query))

    # Register Text & Caption Message Handler for links in direct DMs / groups
    app.add_handler(
        MessageHandler(
            (filters.TEXT | filters.CAPTION) & ~filters.COMMAND,
            video_handler.handle_message,
        )
    )

    # Register Callback Query Handler for inline buttons & carousel pagination
    app.add_handler(CallbackQueryHandler(video_handler.button_callback))

    # Register Global Error Handler
    app.add_error_handler(error_handler)

    # Start the bot
    logger.info("MetaHaterBot v2.1 is starting... Press Ctrl+C to stop.")
    app.run_polling(drop_pending_updates=True)


if __name__ == "__main__":
    main()
