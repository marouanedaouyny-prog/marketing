"""Enrichment helpers (PRD §3 Module 1, FR-1.3 / FR-1.4 / FR-1.5, FR-2.1)."""
import re
import random
import dns.resolver
import httpx
from bs4 import BeautifulSoup

EMAIL_RE = re.compile(r"\b[A-Za-z0-9._%+\-]+@[A-Za-z0-9.\-]+\.[A-Za-z]{2,}\b")
JUNK_SUBSTRINGS = ("sentry.io", "example.com", ".png", ".jpg", ".gif", ".webp", ".svg", "wixpress", "godaddy.com", "cloudflare")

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


def normalize_phone(raw, country_code="212"):
    """Normalize to E.164 (+<cc><number>) or None if unusable."""
    if not raw:
        return None
    s = str(raw).strip()
    if s.startswith("00"):
        s = "+" + s[2:]
    digits = re.sub(r"[^\d+]", "", s)
    if digits.startswith("+"):
        num = digits[1:]
    elif digits.startswith("0"):
        num = country_code + digits[1:]
    elif digits.startswith(country_code):
        num = digits
    else:
        num = country_code + digits
    if not (9 <= len(num) <= 15):
        return None
    return "+" + num


def is_mobile_e164(e164):
    """Morocco: +212 6/7 = mobile (WhatsApp-capable); +212 5 = landline."""
    if not e164:
        return False
    if e164.startswith("+212"):
        return len(e164) > 4 and e164[4] in "67"
    return True  # non-Morocco numbers: assume mobile


def crawl_website_emails(website, timeout=10.0, client=None):
    """Visit homepage and /contact, return extracted emails."""
    if not website:
        return []
    base = website if website.startswith("http") else "https://" + website
    base = base.rstrip("/")
    urls = [base, base + "/contact"]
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
    # Substitute variables first so {{var}} is not consumed by the spintax regex
    for k, v in variables.items():
        text = text.replace("{{" + k + "}}", str(v))
    text = re.sub(r"\{([^{}]+)\}", _spin, text)
    return text


def dedupe_leads(leads, existing_phones=None, existing_emails=None):
    """Drop leads whose phone or email already exists (FR-1.5)."""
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
