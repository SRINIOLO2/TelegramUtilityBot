import asyncio
import unittest
from unittest.mock import AsyncMock, MagicMock, patch
from telegram import CallbackQuery, InlineQuery, Message, Update, User
from telegram.error import Forbidden, NetworkError
from handlers.video import (
    BTN_HELP,
    BTN_PASTE_GUIDE,
    BTN_USE_INLINE,
    VideoHandler,
    SOCIAL_LINK_PATTERN,
    AUTO_LINK_PATTERN,
    send_with_retry,
)
from main import parse_allowed_user_ids, post_init
from services.downloader import DownloaderService


class TestBotHandlers(unittest.TestCase):
    def setUp(self):
        self.downloader = DownloaderService("temp")
        self.handler = VideoHandler(self.downloader)

    def test_social_link_regex_supports_ig_tiktok_fb_youtube(self):
        valid_auto = [
            "https://www.instagram.com/reel/C321_abCD-X/",
            "http://instagram.com/reel/xyz123",
            "https://www.instagram.com/p/C_abc123XYZ/",
            "https://instagram.com/share/reel/C_abc/",
            "https://www.tiktok.com/@username/video/7312345678901234567",
            "https://vm.tiktok.com/ZM6PqR2s/",
            "https://vt.tiktok.com/ZS23456a/",
            "https://www.facebook.com/reel/123456789/",
            "https://fb.watch/abc123xyz/",
        ]
        for url in valid_auto:
            with self.subTest(url=url):
                self.assertIsNotNone(AUTO_LINK_PATTERN.search(url), f"AUTO should match: {url}")
                self.assertIsNotNone(SOCIAL_LINK_PATTERN.search(url), f"SOCIAL should match: {url}")

        # YouTube matches SOCIAL_LINK_PATTERN (manual/inline) but NOT AUTO_LINK_PATTERN
        yt_url = "https://www.youtube.com/watch?v=dQw4w9WgXcQ"
        self.assertIsNone(AUTO_LINK_PATTERN.search(yt_url))
        self.assertIsNotNone(SOCIAL_LINK_PATTERN.search(yt_url))

        invalid_urls = [
            "https://instagram.com/username",
            "https://tiktok.com/@username",
        ]
        for url in invalid_urls:
            with self.subTest(url=url):
                self.assertIsNone(SOCIAL_LINK_PATTERN.search(url), f"Should NOT match: {url}")

    def test_carousel_pager_keyboard_wrap_around(self):
        kb = self.handler.build_carousel_pager_keyboard("abc123hash00", current_idx=0, total=4)
        buttons = kb.inline_keyboard[0]
        self.assertEqual(len(buttons), 3)
        self.assertEqual(buttons[0].callback_data, "page_abc123hash00_3")
        self.assertEqual(buttons[1].text, "1 / 4")
        self.assertEqual(buttons[2].callback_data, "page_abc123hash00_1")

    def test_format_expandable_caption_escapes_html_and_truncates(self):
        raw = "Hello <world> & friends!\nSecond line."
        formatted = self.handler.format_expandable_caption(raw)
        self.assertEqual(
            formatted,
            "<blockquote expandable>Hello &lt;world&gt; &amp; friends!\nSecond line.</blockquote>",
        )
        self.assertIsNone(self.handler.format_expandable_caption(None))
        self.assertIsNone(self.handler.format_expandable_caption("   "))

        long_raw = "A" * 1200
        long_formatted = self.handler.format_expandable_caption(long_raw)
        self.assertLessEqual(len(long_formatted), 1024)
        self.assertTrue(long_formatted.startswith("<blockquote expandable>"))
        self.assertTrue(long_formatted.endswith("…</blockquote>"))

    def test_inline_carousel_page_callback_edits_media_with_cached_file_id(self):
        url = "https://www.instagram.com/p/DfkkknjD6vm/"
        url_hash = self.handler.cache.store_url(url)
        self.handler.cache.store_media_files(
            url_hash,
            [("photo", "tg_file_slide_1"), ("video", "tg_file_slide_2")],
            caption="Voyager 1 post",
        )

        update = MagicMock(spec=Update)
        query = AsyncMock(spec=CallbackQuery)
        query.data = f"page_{url_hash}_1"
        query.inline_message_id = "inline_msg_999"
        query.message = None
        query.from_user = MagicMock(spec=User)
        query.from_user.id = 77
        update.callback_query = query

        context = MagicMock()
        context.bot.edit_message_media = AsyncMock()

        asyncio.run(self.handler.button_callback(update, context))

        context.bot.edit_message_media.assert_awaited_once()
        call_kwargs = context.bot.edit_message_media.call_args.kwargs
        self.assertEqual(call_kwargs["inline_message_id"], "inline_msg_999")
        self.assertEqual(call_kwargs["media"].media, "tg_file_slide_2")
        self.assertEqual(
            call_kwargs["media"].caption,
            "<blockquote expandable>Voyager 1 post</blockquote>",
        )
        self.assertEqual(
            call_kwargs["reply_markup"].inline_keyboard[0][1].text,
            "2 / 2",
        )

    def test_send_with_retry_recovers_from_transient_network_errors(self):
        attempts = {"count": 0}

        async def flaky_call():
            attempts["count"] += 1
            if attempts["count"] < 3:
                raise NetworkError("httpx.ConnectError: transient reset")
            return "ok"

        result = asyncio.run(send_with_retry(flaky_call, max_attempts=3, delays=(0.0, 0.0)))
        self.assertEqual(result, "ok")
        self.assertEqual(attempts["count"], 3)

    def test_send_with_retry_raises_after_max_attempts(self):
        async def always_fail():
            raise NetworkError("httpx.ConnectError: persistent failure")

        with self.assertRaises(NetworkError):
            asyncio.run(send_with_retry(always_fail, max_attempts=2, delays=(0.0,)))

    def test_parse_allowed_user_ids(self):
        self.assertIsNone(parse_allowed_user_ids(None))
        self.assertIsNone(parse_allowed_user_ids("   "))
        self.assertEqual(parse_allowed_user_ids("111, 222 ,invalid"), {111, 222})

    def test_allowlist_blocks_unauthorized_message_and_callback(self):
        restricted = VideoHandler(self.downloader, allowed_user_ids={111, 222})

        # Unauthorized message should not trigger reply_text
        msg = MagicMock(spec=Message)
        msg.text = "https://www.instagram.com/reel/C321_abCD-X/"
        msg.caption = None
        msg.entities = None
        msg.caption_entities = None
        msg.reply_to_message = None
        msg.reply_text = AsyncMock()

        unauth_user = MagicMock(spec=User)
        unauth_user.id = 999
        update = MagicMock(spec=Update)
        update.effective_message = msg
        update.effective_user = unauth_user
        context = MagicMock()
        context.bot.username = "metahaterbot"

        asyncio.run(restricted.handle_message(update, context))
        msg.reply_text.assert_not_awaited()

        # Unauthorized callback should not call query.answer
        query = AsyncMock(spec=CallbackQuery)
        query.data = "noop"
        query.from_user = unauth_user
        cb_update = MagicMock(spec=Update)
        cb_update.callback_query = query

        asyncio.run(restricted.button_callback(cb_update, context))
        query.answer.assert_not_awaited()

        # Authorized user succeeds
        auth_user = MagicMock(spec=User)
        auth_user.id = 111
        update.effective_user = auth_user
        reply_stub = MagicMock()
        reply_stub.chat_id = 111
        reply_stub.message_id = 42
        msg.reply_text = AsyncMock(return_value=reply_stub)

        async def _run_auth():
            await restricted.handle_message(update, context)

        asyncio.run(_run_auth())
        msg.reply_text.assert_awaited_once()

    def test_post_init_registers_ui_and_descriptions(self):
        app = MagicMock()
        app.bot.set_my_commands = AsyncMock()
        app.bot.set_chat_menu_button = AsyncMock()
        app.bot.set_my_description = AsyncMock()
        app.bot.set_my_short_description = AsyncMock()

        asyncio.run(post_init(app))

        app.bot.set_my_commands.assert_awaited_once()
        commands = app.bot.set_my_commands.call_args.args[0]
        self.assertEqual([c.command for c in commands], ["dl", "help", "start"])
        app.bot.set_chat_menu_button.assert_awaited_once()
        app.bot.set_my_description.assert_awaited_once()
        app.bot.set_my_short_description.assert_awaited_once()

    def test_dm_reply_keyboard_buttons_route_properly(self):
        for btn_text, expected_snippet in (
            (BTN_PASTE_GUIDE, "Paste a Link to Convert"),
            (BTN_USE_INLINE, "Use @metahaterbot in Any Chat"),
            (BTN_HELP, "Quick Guide"),
        ):
            with self.subTest(button=btn_text):
                msg = MagicMock(spec=Message)
                msg.text = btn_text
                msg.caption = None
                msg.chat = MagicMock()
                msg.chat.type = "private"
                msg.reply_text = AsyncMock()

                user = MagicMock(spec=User)
                user.id = 42
                update = MagicMock(spec=Update)
                update.effective_message = msg
                update.effective_user = user
                context = MagicMock()
                context.bot.username = "metahaterbot"

                asyncio.run(self.handler.handle_message(update, context))
                msg.reply_text.assert_awaited_once()
                sent_text = msg.reply_text.call_args.args[0]
                self.assertIn(expected_snippet, sent_text)

    def test_empty_inline_query_returns_guidance_and_button(self):
        inline_query = MagicMock(spec=InlineQuery)
        inline_query.query = "   "
        inline_query.from_user = MagicMock(spec=User)
        inline_query.from_user.id = 12345
        inline_query.answer = AsyncMock()

        update = MagicMock(spec=Update)
        update.inline_query = inline_query
        context = MagicMock()
        context.bot.username = "metahaterbot"

        asyncio.run(self.handler.handle_inline_query(update, context))

        inline_query.answer.assert_awaited_once()
        results = inline_query.answer.call_args.args[0]
        kwargs = inline_query.answer.call_args.kwargs
        self.assertEqual(len(results), 1)
        self.assertEqual(results[0].id, "inline_help_card")
        self.assertIsNotNone(kwargs["button"])
        self.assertEqual(kwargs["button"].start_parameter, "inline_help")

    def test_inline_staging_forbidden_shows_start_bot_button(self):
        url = "https://www.instagram.com/p/DfkkknjD6vm/"
        url_hash = self.handler.cache.store_url(url)

        update = MagicMock(spec=Update)
        query = AsyncMock(spec=CallbackQuery)
        query.data = f"dl_{url_hash}"
        query.inline_message_id = "inline_msg_fb"
        query.message = None
        query.from_user = MagicMock(spec=User)
        query.from_user.id = 777
        update.callback_query = query

        context = MagicMock()
        context.bot.username = "metahaterbot"
        context.bot.edit_message_text = AsyncMock()
        context.bot.send_photo = AsyncMock(
            side_effect=Forbidden("Forbidden: bot can't initiate conversation with a user")
        )

        self.downloader.download_media = MagicMock(return_value=(True, [("photo", "/tmp/nonexistent.jpg")], "ok"))
        self.downloader.get_caption = MagicMock(return_value=None)

        import tempfile
        with tempfile.NamedTemporaryFile(suffix=".jpg", delete=False) as tmp:
            tmp.write(b"fakejpeg")
            tmp_path = tmp.name

        self.downloader.download_media = MagicMock(return_value=(True, [("photo", tmp_path)], "ok"))

        asyncio.run(self.handler.button_callback(update, context))

        last_call = context.bot.edit_message_text.call_args
        self.assertIn("One-time setup needed", last_call.args[0])
        markup = last_call.kwargs["reply_markup"]
        buttons = markup.inline_keyboard[0]
        self.assertIn("https://t.me/metahaterbot?start=inline_setup", buttons[0].url)
        self.assertEqual(buttons[1].callback_data, f"dl_{url_hash}")

    def test_private_dm_link_prompt_is_persistent(self):
        url = "https://www.instagram.com/reel/C321_abCD-X/"
        user = MagicMock(spec=User)
        user.id = 55
        context = MagicMock()
        context.bot.username = "metahaterbot"

        # Private chat -> no auto-delete task scheduled, no "Auto-hides" text
        dm_msg = MagicMock(spec=Message)
        dm_msg.text = url
        dm_msg.caption = None
        dm_msg.entities = None
        dm_msg.caption_entities = None
        dm_msg.reply_to_message = None
        dm_msg.chat = MagicMock()
        dm_msg.chat.type = "private"
        reply_stub = MagicMock(chat_id=55, message_id=101)
        dm_msg.reply_text = AsyncMock(return_value=reply_stub)
        dm_update = MagicMock(spec=Update, effective_message=dm_msg, effective_user=user)

        with patch("handlers.video.asyncio.create_task") as mock_create_task:
            asyncio.run(self.handler.handle_message(dm_update, context))
            mock_create_task.assert_not_called()
        self.assertNotIn("Auto-hides", dm_msg.reply_text.call_args.args[0])

        # Group chat -> auto-delete task scheduled, "Auto-hides" text included
        grp_msg = MagicMock(spec=Message)
        grp_msg.text = url
        grp_msg.caption = None
        grp_msg.entities = None
        grp_msg.caption_entities = None
        grp_msg.reply_to_message = None
        grp_msg.chat = MagicMock()
        grp_msg.chat.type = "supergroup"
        grp_reply_stub = MagicMock(chat_id=-1001, message_id=202)
        grp_msg.reply_text = AsyncMock(return_value=grp_reply_stub)
        grp_update = MagicMock(spec=Update, effective_message=grp_msg, effective_user=user)

        with patch("handlers.video.asyncio.create_task") as mock_create_task:
            asyncio.run(self.handler.handle_message(grp_update, context))
            mock_create_task.assert_called_once()
            # Clean up unawaited coroutine passed to mocked create_task
            coro = mock_create_task.call_args.args[0]
            coro.close()
        self.assertIn("Auto-hides", grp_msg.reply_text.call_args.args[0])

    def test_show_guide_callback_responds(self):
        update = MagicMock(spec=Update)
        query = AsyncMock(spec=CallbackQuery)
        query.data = "show_guide"
        query.inline_message_id = None
        query.message = MagicMock(spec=Message)
        query.message.reply_text = AsyncMock()
        query.from_user = MagicMock(spec=User)
        query.from_user.id = 88
        update.callback_query = query

        context = MagicMock()
        context.bot.username = "metahaterbot"

        asyncio.run(self.handler.button_callback(update, context))

        query.answer.assert_awaited_once()
        query.message.reply_text.assert_awaited_once()
        self.assertIn("Quick Guide", query.message.reply_text.call_args.args[0])


if __name__ == "__main__":
    unittest.main()
