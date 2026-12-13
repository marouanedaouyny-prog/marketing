import os
import smtplib
import imaplib
import email
from email.mime.text import MIMEText
from email.mime.multipart import MIMEMultipart
from app.database import get_db
from app.openwa import send_admin_alert

SMTP_HOST = os.getenv("BILLIONMAIL_SMTP_HOST", "smtp.billionmail.local")
SMTP_PORT = int(os.getenv("BILLIONMAIL_SMTP_PORT", "587"))
SMTP_USER = os.getenv("BILLIONMAIL_SMTP_USER", "")
SMTP_PASS = os.getenv("BILLIONMAIL_SMTP_PASS", "")

IMAP_HOST = os.getenv("BILLIONMAIL_IMAP_HOST", "imap.billionmail.local")
IMAP_PORT = int(os.getenv("BILLIONMAIL_IMAP_PORT", "993"))
IMAP_USER = os.getenv("BILLIONMAIL_IMAP_USER", "")
IMAP_PASS = os.getenv("BILLIONMAIL_IMAP_PASS", "")


def send_email(to_email: str, subject: str, html_content: str) -> bool:
    """Send outreach email via BillionMail SMTP."""
    if not SMTP_USER or not SMTP_PASS:
        print("[BillionMail] SMTP credentials not configured. Simulating email send.")
        return True

    try:
        msg = MIMEMultipart("alternative")
        msg["Subject"] = subject
        msg["From"] = SMTP_USER
        msg["To"] = to_email

        part = MIMEText(html_content, "html")
        msg.attach(part)

        with smtplib.SMTP(SMTP_HOST, SMTP_PORT) as server:
            server.starttls()
            server.login(SMTP_USER, SMTP_PASS)
            server.sendmail(SMTP_USER, [to_email], msg.as_string())
        return True
    except Exception as e:
        print(f"[BillionMail] SMTP error sending to {to_email}: {e}")
        return False


_imap_warning_logged = False


def poll_imap_replies():
    """Poll BillionMail IMAP inbox for replies from known leads."""
    global _imap_warning_logged
    if not IMAP_HOST or "local" in IMAP_HOST or not IMAP_USER or not IMAP_PASS:
        if not _imap_warning_logged:
            print("[BillionMail] IMAP not configured or placeholder host/credentials detected. Skipping IMAP polling.")
            _imap_warning_logged = True
        return

    try:
        mail = imaplib.IMAP4_SSL(IMAP_HOST, IMAP_PORT)
        mail.login(IMAP_USER, IMAP_PASS)
        mail.select("inbox")

        status, messages = mail.search(None, "UNSEEN")
        if status != "OK":
            mail.logout()
            return

        conn = get_db()
        cursor = conn.cursor()

        for num in messages[0].split():
            res, msg_data = mail.fetch(num, "(RFC822)")
            if res != "OK":
                continue

            raw_email = msg_data[0][1]
            msg = email.message_from_bytes(raw_email)
            from_addr = email.utils.parseaddr(msg.get("From"))[1].lower().strip()
            subject = msg.get("Subject", "")

            # Get email body snippet
            body = ""
            if msg.is_multipart():
                for part in msg.walk():
                    if part.get_content_type() == "text/plain":
                        body = part.get_payload(decode=True).decode("utf-8", errors="ignore")
                        break
            else:
                body = msg.get_payload(decode=True).decode("utf-8", errors="ignore")

            snippet = (body[:200] + "...") if len(body) > 200 else body

            # Check if sender matches any lead email in DB
            cursor.execute("SELECT id, business_name, phone, status FROM leads WHERE LOWER(email) = ?", (from_addr,))
            lead = cursor.fetchone()

            if lead and lead["status"] not in ("Accepted", "Replied", "Converted", "Opt_Out"):
                lead_id, business_name, phone, current_status = lead["id"], lead["business_name"], lead["phone"], lead["status"]

                # Check positive intent keywords
                lower_snippet = snippet.lower()
                positive_keywords = ["ok", "oui", "yes", "interested", "mhtam", "bghit", "tamam", "d'accord"]
                is_accepted = any(kw in lower_snippet for kw in positive_keywords)
                new_status = "Accepted" if is_accepted else "Replied"

                cursor.execute("UPDATE leads SET status = ? WHERE id = ?", (new_status, lead_id))
                cursor.execute(
                    "INSERT INTO messages (lead_id, channel, direction, content) VALUES (?, 'email', 'inbound', ?)",
                    (lead_id, snippet)
                )
                conn.commit()

                # Send Admin WhatsApp Alert
                send_admin_alert(new_status, business_name, "email", snippet, phone or "N/A")

        mail.logout()
        conn.close()
    except Exception as e:
        print(f"[BillionMail] IMAP poll error: {e}")
