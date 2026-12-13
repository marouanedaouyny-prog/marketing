import asyncio
import random
import os
import time
from datetime import datetime
from app.database import get_db
from app.openwa import send_whatsapp
from app.billionmail import send_email

APP_BASE_URL = os.getenv("APP_BASE_URL", "http://localhost:8000")

# Campaign run state dict: service_id -> bool (running)
campaign_states = {}


def render_template(template: str, variables: dict) -> str:
    """Render spintax {a|b|c} and {{var}} placeholders."""
    def _spin(m):
        return random.choice(m.group(1).split("|"))

    text = template or ""
    # Substitute variables first
    for k, v in variables.items():
        text = text.replace("{" + k + "}", str(v))
        text = text.replace("{{" + k + "}}", str(v))

    # Render spintax
    import re
    text = re.sub(r"\{([^{}]+)\}", _spin, text)
    return text


async def run_campaign(service_id: int):
    """Background async worker running outreach for a service campaign."""
    campaign_states[service_id] = True
    print(f"[Worker] Campaign started for service ID {service_id}")

    while campaign_states.get(service_id, False):
        conn = get_db()
        cursor = conn.cursor()

        # Get service details
        cursor.execute("SELECT * FROM services WHERE id = ?", (service_id,))
        service = cursor.fetchone()
        if not service:
            conn.close()
            break

        # Get next 'Selected' lead for this service
        cursor.execute(
            "SELECT * FROM leads WHERE service_id = ? AND status = 'Selected' LIMIT 1",
            (service_id,)
        )
        lead = cursor.fetchone()

        if not lead:
            # No more selected leads in queue, pause campaign
            print(f"[Worker] Queue empty for service ID {service_id}. Pausing.")
            campaign_states[service_id] = False
            conn.close()
            break

        lead_id = lead["id"]
        business_name = lead["business_name"]
        phone = lead["phone"]
        email = lead["email"]
        city = lead["city"] or ""

        accept_url = f"{APP_BASE_URL}/accept/{lead_id}"
        variables = {
            "name": business_name,
            "business": business_name,
            "service": service["name"],
            "city": city,
            "accept_url": accept_url,
        }

        # 1. Send Email if email exists
        if email:
            subject = render_template(service["email_subject"], variables)
            body = render_template(service["email_body"], variables)
            success_email = send_email(email, subject, body)
            if success_email:
                cursor.execute("UPDATE leads SET status = 'Email_Sent' WHERE id = ?", (lead_id,))
                cursor.execute(
                    "INSERT INTO messages (lead_id, channel, direction, content) VALUES (?, 'email', 'outbound', ?)",
                    (lead_id, f"Subject: {subject}\n\n{body}")
                )
                conn.commit()

        # 2. Send WhatsApp if phone & WhatsApp are available
        if phone and lead["has_whatsapp"]:
            wa_text = render_template(service["wa_template"], variables)
            # Anti-ban delay: 45 to 120 seconds
            delay = random.randint(45, 120)
            print(f"[Worker] Waiting {delay}s anti-ban delay before sending WhatsApp to {business_name}...")
            await asyncio.sleep(delay)

            # Check if lead replied or opted out during delay
            cursor.execute("SELECT status FROM leads WHERE id = ?", (lead_id,))
            current_status = cursor.fetchone()["status"]
            if current_status in ("Replied", "Accepted", "Opt_Out"):
                print(f"[Worker] Lead {business_name} replied/opted out. Skipping WhatsApp outreach.")
                conn.close()
                continue

            success_wa = send_whatsapp(phone, wa_text)
            if success_wa:
                cursor.execute("UPDATE leads SET status = 'WA_Sent' WHERE id = ?", (lead_id,))
                cursor.execute(
                    "INSERT INTO messages (lead_id, channel, direction, content) VALUES (?, 'whatsapp', 'outbound', ?)",
                    (lead_id, wa_text)
                )
                conn.commit()

        conn.close()
        # Brief pause between leads
        await asyncio.sleep(5)

    campaign_states[service_id] = False
    print(f"[Worker] Campaign stopped for service ID {service_id}")
