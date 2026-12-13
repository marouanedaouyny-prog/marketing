"""Telegram Bot notification sender (PRD §3 Module 3, FR-3.4)."""
import os
import httpx


def send_telegram_alert(business_name, channel, snippet, contact, bot_token=None, chat_id=None):
    """Send an instant hot lead notification to Telegram."""
    token = bot_token or os.getenv("TELEGRAM_BOT_TOKEN")
    chat = chat_id or os.getenv("TELEGRAM_CHAT_ID")
    if not token or not chat:
        print("[telegram] Warning: TELEGRAM_BOT_TOKEN or TELEGRAM_CHAT_ID not set. Alert skipped.")
        return False

    text = (
        f"🔥 *Hot Lead Reply!*\n\n"
        f"🏢 *Business:* {business_name}\n"
        f"📡 *Channel:* {channel}\n"
        f"📞 *Contact:* `{contact}`\n\n"
        f"💬 *Snippet:*\n> {snippet}"
    )

    url = f"https://api.telegram.org/bot{token}/sendMessage"
    payload = {
        "chat_id": chat,
        "text": text,
        "parse_mode": "Markdown",
    }

    try:
        r = httpx.post(url, json=payload, timeout=10.0)
        return r.status_code == 200
    except Exception as e:
        print(f"[telegram] Failed to send alert: {e}")
        return False
