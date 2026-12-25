# Technical Index — TelegramUtilityBot (`@metahaterbot`)

## Runtime & Deployment Pins
- **Language:** Python `3.11+` (`python-telegram-bot >= 21`, `yt-dlp[default,curl-cffi]`, `gallery-dl`, `ffmpeg` with `h264_nvenc` / `libx264` fallback).
- **Host:** SputnikX (`192.168.86.22`), DockHand stack `metahaterbot` (`stackId: 26`, outbound polling).
- **Environment Contracts:** `TELEGRAM_BOT_TOKEN` (from `@BotFather`), optional `ALLOWED_USER_IDS` / `cookies.txt` (mounted safely, never committed).

## Observable Invariants & Failure Modes
- **Instagram `/embed/captioned/`:** Requires `Sec-Fetch-Dest: iframe`, `Sec-Fetch-Mode: navigate`, `Sec-Fetch-Site: cross-site` headers; stripping them breaks uncropped extraction.
- **Startup Bot UI Registration:** `post_init` in `main.py` registers `set_my_commands`, `MenuButtonCommands`, `set_my_description`, and `set_my_short_description`.
- **BotFather Prerequisites:** Group Privacy Mode **OFF** (for passive group link detection) and Inline Mode **ON** (for 1-on-1 `@metahaterbot` queries). Group Admin rights are not required.
- **Concurrency:** 1 active download per user (`user_locks`) and max 3 globally (`global_semaphore`).
- **Verification:** `./venv/bin/python -m unittest discover -s tests -v`
