# TelegramUtilityBot (`@metahaterbot`)

A fast, modular Telegram utility bot that downloads, uncrops, and optimizes media from **Instagram**, **Facebook**, **TikTok**, and **YouTube** for seamless inline playback across iOS, Android, Desktop, and Web—in Bot DMs, group chats, and 1-on-1 private chats.

---

## ✨ Features & Supported Platforms

### 1. Supported Media & URLs
- **Instagram**:
  - Reels (`/reel/<id>`, `/reels/<id>`, `/<username>/reel/<id>`) with automatic iframe `contextJSON` fallback when anonymous GraphQL endpoints require login
  - Video & Photo Posts (`/p/<id>`, `/<username>/p/<id>`, `instagr.am/p/<id>`)
  - Mobile Share Links (`/share/<id>`, `/share/reel/<id>`, `/share/p/<id>`)
  - **Full-Scale Uncropped Images & Mixed Carousels**: Extracts highest-resolution `display_resources` and strips CDN square-crop (`c<x>.<y>.<w>.<h>a`) and resize (`s640x640`) directives across all slides (up to 10 photos/videos per post)
- **Facebook**:
  - Reels (`facebook.com/reel/<id>`, `facebook.com/share/r/<id>`)
  - Watch & Page Videos (`facebook.com/watch/?v=<id>`, `facebook.com/<page>/videos/<id>`, `facebook.com/share/v/<id>`, `fb.watch/<id>`)
- **TikTok**:
  - Videos (`/@username/video/<id>`, `/t/<id>`, `vm.tiktok.com/<id>`, `vt.tiktok.com/<id>`)
  - Photo Posts (`/@username/photo/<id>`)
  - Browser TLS impersonation via `curl-cffi`
- **YouTube (Manual Trigger Only)**:
  - Standard Videos (`youtube.com/watch?v=<id>`, `youtu.be/<id>`)
  - YouTube Shorts & Live (`youtube.com/shorts/<id>`, `youtube.com/live/<id>`)

---

## 📱 How to Use

### 1. Bot DM & Group Chats (Ephemeral Prompt)
- Whenever an **Instagram**, **Facebook**, or **TikTok** link is sent in a chat (in plain text, media captions, or hyperlink entities), the bot replies with a compact action bar:
  `[ 📥 Download <Platform> ]  [ ✖️ Dismiss ]`
- **45-Second Ephemeral Auto-Hide**: If the native Telegram embed already works and nobody taps download within **45 seconds**, the bot automatically deletes its prompt so the chat stays clean.
- Clicking **✖️ Dismiss** deletes the prompt immediately.
- **Expandable Post Captions**: Downloaded videos, photos, and media albums automatically include the original post's text/caption inside a collapsible Telegram quote block (`<blockquote expandable>...</blockquote>`).

### 2. Manual Downloads & YouTube Links (`/dl` or `@metahaterbot`)
To avoid cluttering chats when YouTube native embeds work, **YouTube links do not trigger automatic ephemeral prompts**. Manually download any YouTube, Instagram, Facebook, or TikTok link by:
- Sending `/dl <link>` (or `/download <link>`)
- Replying to any message containing a link with `/dl`, `/download`, or `@metahaterbot`

### 3. 1-on-1 Private Chats (Inline Mode with Interactive Carousel Pager)
Invoke `@metahaterbot` via **Inline Mode** in any 1-on-1 private conversation:
- Type `@metahaterbot <link>` and tap the popup card (`📥 Load <Platform> Media in Chat`).
- **Recent Links Memory**: Type `@metahaterbot ` (with a trailing space) to pick from your 5 most recently detected links.
- **In-Place Replacement & Carousel Pager**:
  - Single videos/photos morph directly in-place inside your 1-on-1 chat via `edit_message_media`.
  - Multi-slide Instagram carousels morph into Slide 1 and attach interactive **`[ ◀️ Prev ] [ 1 / N ] [ Next ▶️ ]`** buttons backed by cached Telegram `file_id`s so anyone in the chat can flip through full-resolution slides instantaneously.
  *(Note: Send `/start` to `@metahaterbot` in DM at least once so it can silently stage media via your Bot DM).*

---

## ⚙️ Technical Architecture

- **[`services/url_patterns.py`](services/url_patterns.py)**: Centralized URL regex patterns, platform detection, and SSRF domain allowlist validation (`is_safe_social_url`).
- **[`services/cache.py`](services/cache.py)**: Bounded LRU `MediaCache` storing canonical URLs, uploaded Telegram `file_id`s (for zero-bandwidth instant repeat downloads and carousel paging), post captions, and recent per-user links.
- **[`services/downloader.py`](services/downloader.py)**: `yt-dlp` + `gallery-dl` + Instagram iframe `/embed/captioned/` parser (`Sec-Fetch-Dest: iframe`), CDN uncropper, and `ffmpeg` optimizer (`h264_nvenc` primary with automatic `libx264` CPU fallback).
- **[`handlers/video.py`](handlers/video.py)**: Message, inline query, and callback handlers with per-user locks (`1` active download/user) and global concurrency semaphore (`3` concurrent downloads).
- **[`AGENTS.md`](AGENTS.md)**: Developer & AI agent instructions and architectural invariants ([docs/TECH_INDEX.md](docs/TECH_INDEX.md), [docs/ROADMAP.md](docs/ROADMAP.md)).

---

## 🧪 Running Tests & Solo Recovery

Run unit tests locally:

```bash
./venv/bin/python -m unittest discover -s tests -v
```

GitHub Actions CI (`.github/workflows/ci.yml`) automatically runs bytecode compilation, the `unittest` suite on Python 3.11, and `compose.yaml` validation (including checking against hardcoded `dns:` overrides) on every push and pull request to `main`.

### Token Rotation & DockHand Redeploy
1. Rotate `TELEGRAM_BOT_TOKEN` in Telegram via `@BotFather` (`/revoke`).
2. Update the encrypted `TELEGRAM_BOT_TOKEN` env var in [DockHand](http://192.168.86.22:30329) → **Stacks → metahaterbot** and click **Redeploy**.

### BotFather Setup & Accessibility Checklist
- **Group Privacy Mode:** Turn **OFF** in `@BotFather` (`/mybots` → *Bot Settings* → *Group Privacy*) so the bot sees regular links in group chats. If the bot was already in a group before changing this, remove and re-add it once.
- **Inline Mode:** Turn **ON** in `@BotFather` (`/mybots` → *Bot Settings* → *Inline Mode*) with placeholder `Paste IG, TikTok, FB, or YT link...`.
- **Command Menu & Descriptions:** Registered automatically on startup via `post_init` (`set_my_commands`, `MenuButtonCommands`, `set_my_description`, `set_my_short_description`).
- **Access Control (`ALLOWED_USER_IDS`):** Optional. Leave empty/unset to let Telegram's own chat/group membership control access, or provide comma-separated numeric user IDs to restrict usage.

---

## 🌐 Networking, DNS & IPv6 Status (SputnikX)

### What Changed (2026-11-21)
* **Removed hardcoded DNS (`8.8.8.8` / `1.1.1.1`):** `compose.yaml` no longer overrides `dns:`. The container now uses Docker's embedded resolver (`127.0.0.11`), following SputnikX's host DNS (`AdGuard Home` + router failover) and avoiding `0.3s` `httpx.ConnectError` drops when external port `53` is blocked/intercepted.
* **Switched container to IPv4-only (`sysctls`):** Added `net.ipv6.conf.all.disable_ipv6=1` and `net.ipv6.conf.default.disable_ipv6=1` because SputnikX's upstream router IPv6 gateway is intermittently flapping (`RTM_DELROUTE` / `RTM_NEWROUTE`) and Docker ULA NAT66 (`fdd0::/48`) was causing recurring `httpx.ConnectError` failures.
* **Token rotated & encrypted:** Revoked the previous token in `@BotFather` (`/revoke`) to eliminate external `409 Conflict: terminated by other getUpdates request` polling, and marked `TELEGRAM_BOT_TOKEN` as a secret in DockHand.

### Future IPv6 Restoration Checklist
Keep `metahaterbot` on IPv4-only until the host network meets all of these checks:
1. Confirm the upstream router's IPv6 Router Advertisements and WireGuard client (`wgc1`) policy routing no longer drop/re-add the default IPv6 route (`RTM_DELROUTE` absent from SputnikX `tailscale` logs).
2. Confirm AdGuard Home no longer logs IPv6 upstream `i/o timeout` errors (`[2620:fe::fe]:53`).
3. Verify outbound IPv6 egress from SputnikX works consistently (`curl -6 https://api64.ipify.org`), then remove the two `net.ipv6.conf.*.disable_ipv6=1` `sysctls` lines from `compose.yaml` and redeploy.

### Preventing Future DNS Outages
1. **Never hardcode `dns:` in app `compose.yaml` files** — rely on Docker's embedded resolver (`127.0.0.11`) so host DNS changes propagate automatically.
2. **Keep host port `53` as the stable entry point with failover** — map AdGuard Home (or a forwarder) to port `53` and configure the router as secondary DNS on the host.
3. **Use a shared Docker bridge + service names** for inter-container dependencies rather than LAN IPs.
4. **Keep AdGuard Home upstreams free of broken IPv6 endpoints** while host IPv6 is unstable.

---

## Honor, Land Acknowledgment, Authorship & Attribution

> "Intellectual Property is a lie, but attribution is an honor"

**Land Acknowledgment:** This project was created on the ancestral, traditional, and unceded homelands of the Mutsun, Tamien, Chochenyo, and Ohlone peoples. We honor their enduring stewardship, sovereignty, and living presence.

**Authorship:** This software was designed by a transgender person.

**AI Transparency:** Developed collaboratively by Sasha R with AI architectural, coding, and verification assistance, reviewed through deterministic unit tests.

**Attribution:** Built with gratitude to the open-source communities documented in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

**Licensing:** Copyright (c) 2026 Sasha R — MIT License ([LICENSE](LICENSE)). Third-party component licenses are listed in [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).
