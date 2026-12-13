import os
import httpx

OPENWA_URL = os.getenv("OPENWA_URL", "http://localhost:2785")
OPENWA_API_KEY = os.getenv("OPENWA_API_KEY", "openwa-secret-key")
OPENWA_SESSION = os.getenv("OPENWA_SESSION", "default")
ADMIN_WHATSAPP_NUMBER = os.getenv("ADMIN_WHATSAPP_NUMBER", "")


def send_whatsapp(phone: str, message: str) -> bool:
    """Send WhatsApp message via OpenWA API."""
    url = f"{OPENWA_URL}/messages/send"
    headers = {
        "X-API-Key": OPENWA_API_KEY,
        "Content-Type": "application/json",
    }
    # Clean phone number (remove + if needed or format for Baileys)
    clean_phone = phone.strip()
    if clean_phone.startswith("+"):
        clean_phone = clean_phone[1:]

    payload = {
        "session": OPENWA_SESSION,
        "phone": clean_phone,
        "message": message,
    }

    try:
        with httpx.Client(timeout=15.0) as client:
            r = client.post(url, json=payload, headers=headers)
            return r.status_code in (200, 201)
    except Exception as e:
        print(f"[OpenWA] Error sending WhatsApp to {phone}: {e}")
        return False


def send_admin_alert(status: str, business: str, channel: str, snippet: str, phone: str):
    """Send instant personal WhatsApp notification to ADMIN_WHATSAPP_NUMBER."""
    if not ADMIN_WHATSAPP_NUMBER:
        print("[OpenWA] ADMIN_WHATSAPP_NUMBER not configured. Skipping admin alert.")
        return

    clean_phone = phone.strip()
    if clean_phone.startswith("+"):
        clean_phone = clean_phone[1:]

    wa_me_link = f"https://wa.me/{clean_phone}"

    badge = "🟢 ACCEPTED" if status == "Accepted" else "💬 REPLIED"
    text = (
        f"*{badge}*\n\n"
        f"🏢 *Business:* {business}\n"
        f"📡 *Channel:* {channel.upper()}\n"
        f"📱 *Phone:* `{phone}`\n\n"
        f"💬 *Preview:*\n> {snippet}\n\n"
        f"👉 *Open Chat:* {wa_me_link}"
    )

    send_whatsapp(ADMIN_WHATSAPP_NUMBER, text)
