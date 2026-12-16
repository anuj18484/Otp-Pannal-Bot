# OTP Panel Telegram Bot (Premium UI v4.0)

## Visual & Functional Upgrades
- **Colored Buttons:** Green (`success`), Blue (`primary`), and Red (`danger`) buttons across User & Admin panels.
- **Telegram Premium Emojis:** Animated `<tg-emoji>` tags in messages + `icon_custom_emoji_id` on buttons (with automatic fallback to standard emojis if Premium is inactive).
- **Multiple Admins:** Supports comma-separated `ADMIN_IDS` in `.env` / `Config` + a **Manage Admins** section right inside `/admin`.
- **Auto-Dependency Installer:** Automatically installs `python-telegram-bot` & `httpx` if missing on startup.
