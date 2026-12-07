# Roadmap — TelegramUtilityBot (`@metahaterbot`)

## Current Baseline (`v2.1.0`)
- Instagram uncropped carousels & Reel embed fallback, Facebook & TikTok auto-prompts, manual YouTube `/dl`, and inline `file_id` carousel paging.

## Next & Future Ideas `📋 PLANNED`
- **Compose Hygiene Alignment:** Remove legacy hardcoded `dns:` and ensure explicit `user: "568:568"` in `compose.yaml` in a dedicated deployment PR (mirrors `SputnikXCore` CI policy).
- **Rule-of-Three Alignment:** Incrementally decouple pure URL/caption formatting from Telegram/subprocess adapters if refactored.
