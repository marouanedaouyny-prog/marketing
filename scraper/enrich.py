"""Enrichment helpers for Morocco-only 2-segment lead acquisition."""
import re
import random
import dns.resolver
import httpx
from bs4 import BeautifulSoup

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
JUNK_SUBSTRINGS = ("sentry.io", "example.com", ".png", ".jpg", ".gif", ".webp", ".svg", "wixpress", "godaddy.com", "cloudflare")
SOCIAL_DOMAINS = ("facebook.com", "instagram.com", "wa.me", "linktr.ee", "twitter.com", "tiktok.com", "linkedin.com")

_mx_cache = {}


def is_junk_email(email):
    e = email.lower().strip()
    if any(j in e for j in JUNK_SUBSTRINGS):
        return True
    if e.endswith((".png", ".jpg", ".gif", ".webp", ".svg")):
        return True
    return False


def extract_emails(html):
    """Extract valid emails from raw HTML, including mailto: links."""
    if not html:
        return []
    found = set()
    for m in EMAIL_RE.findall(html):
        if not is_junk_email(m):
            found.add(m.lower())
    try:
        soup = BeautifulSoup(html, "lxml")
        for a in soup.find_all("a", href=True):
            href = a["href"]
            if href.lower().startswith("mailto:"):
                addr = href[7:].split("?")[0].strip()
                if EMAIL_RE.fullmatch(addr) and not is_junk_email(addr):
                    found.add(addr.lower())
    except Exception:
        pass
    return sorted(found)


def has_mx(email):
    """True when the email domain has MX (or A) records. Cached per domain."""
    try:
        domain = email.rsplit("@", 1)[-1].strip().lower()
    except Exception:
        return False
    if domain in _mx_cache:
        return _mx_cache[domain]
    result = False
    try:
        dns.resolver.resolve(domain, "MX")
        result = True
    except Exception:
        try:
            dns.resolver.resolve(domain, "A")
            result = True
        except Exception:
            result = False
    _mx_cache[domain] = result
    return result


def normalize_morocco_phone(raw):
    """Normalize and strictly validate Morocco phone numbers (+212...).
    Returns E.164 string (+212...) or None if invalid/non-Moroccan.
    """
    if not raw:
        return None
    s = str(raw).strip()
    if s.startswith("00212"):
        s = "+" + s[2:]
    elif s.startswith("212"):
        s = "+" + s

    digits = re.sub(r"[^\d+]", "", s)
    if digits.startswith("+212"):
        num = digits
    elif digits.startswith("0") and len(digits) == 10:
        num = "+212" + digits[1:]
    elif len(digits) == 9 and digits.startswith(("6", "7", "5")):
        num = "+212" + digits
    else:
        return None

    # Strict Morocco format check: +212 followed by 9 digits starting with 5, 6, or 7
    if re.fullmatch(r"\+212[567]\d{8}", num):
        return num
    return None


def classify_phone_morocco(e164):
    """Classify Morocco phone:
    - +2126... or +2127... -> mobile_whatsapp (WhatsApp-eligible)
    - +2125... -> landline (skip WhatsApp)
    """
    if not e164:
        return "none"
    if e164.startswith("+2126") or e164.startswith("+2127"):
        return "mobile_whatsapp"
    elif e164.startswith("+2125"):
        return "landline"
    return "unknown"


def has_real_website(url):
    """Return True if URL is a real business website, False if empty or just social media link."""
    if not url:
        return False
    u = url.lower().strip()
    if not u.startswith("http"):
        u = "https://" + u
    for soc in SOCIAL_DOMAINS:
        if soc in u:
            return False
    return True


def crawl_website_emails(website, timeout=10.0, client=None):
    """Visit homepage, /contact, /a-propos, return extracted emails (with SSRF protection against private IPs)."""
    if not website or not has_real_website(website):
        return []

    # SSRF mitigation: parse URL and block private/loopback/link-local IPs
    from urllib.parse import urlparse
    import socket

    parsed = urlparse(website if "://" in website else "https://" + website)
    hostname = parsed.hostname
    if not hostname:
        return []

    try:
        # Resolve hostname to IP
        ip = socket.gethostbyname(hostname)
        # Check against private / loopback ranges
        import ipaddress
        ip_obj = ipaddress.ip_address(ip)
        if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local or ip_obj.is_reserved:
            return []
    except Exception:
        return []

    base = f"{parsed.scheme}://{hostname}"
    base = base.rstrip("/")
    urls = [base, base + "/contact", base + "/a-propos"]
    emails = set()
    own_client = client is None
    client = client or httpx.Client(timeout=timeout, follow_redirects=True, headers={"User-Agent": "Mozilla/5.0"})
    try:
        for url in urls:
            try:
                r = client.get(url)
                if r.status_code == 200:
                    emails.update(extract_emails(r.text))
            except Exception:
                continue
    finally:
        if own_client:
            client.close()
    return sorted(emails)


def spintax_render(template, variables=None):
    """Render {a|b|c} spintax and {{var}} substitution (FR-2.1)."""
    variables = variables or {}

    def _spin(m):
        return random.choice(m.group(1).split("|"))

    text = template or ""
    for k, v in variables.items():
        text = text.replace("{{" + k + "}}", str(v))
        text = text.replace("{" + k + "}", str(v))
    text = re.sub(r"\{([^{}]+)\}", _spin, text)
    return text


def dedupe_leads(leads, existing_phones=None, existing_emails=None):
    """Drop leads whose phone or email already exists."""
    phones = set(existing_phones or [])
    emails = {e.lower() for e in (existing_emails or [])}
    out, seen_p, seen_e = [], set(), set()
    for lead in leads:
        p = (lead.get("phone") or "").strip()
        e = (lead.get("email") or "").strip().lower()
        if p and (p in phones or p in seen_p):
            continue
        if e and (e in emails or e in seen_e):
            continue
        if p:
            seen_p.add(p)
        if e:
            seen_e.add(e)
        out.append(lead)
    return out
