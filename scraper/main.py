"""Lead scraper orchestrator (PRD §3 Module 1: FR-1.1 / FR-1.2 / FR-1.3 / FR-1.5).
Usage: python -m scraper.main --niche "Clinique Dentaire" --location "Casablanca"
"""

import argparse
import sys
import os
import json
import random
import time
from pathlib import Path

# Add parent directory to path for imports
sys.path.insert(0, str(Path(__file__).parent.parent))

from scraper.enrich import (
    crawl_website_emails,
    normalize_phone,
    has_mx,
    is_mobile_e164,
    spintax_render,
    dedupe_leads,
)


def load_config():
    """Load .env or defaults for MongoDB / NocoDB connection."""
    env_path = Path(__file__).parent.parent / ".env"
    env_vars = {}
    if env_path.exists():
        with open(env_path) as f:
            for line in f:
                line = line.strip()
                if not line or line.startswith("#"):
                    continue
                if "=" in line:
                    k, v = line.split("=", 1)
                    env_vars[k.strip()] = v.strip()
    # DB vars — inject into any downstream module that reads os.environ
    os.environ.setdefault("POSTGRES_DB", env_vars.get("POSTGRES_DB", "nocodb"))
    os.environ.setdefault("POSTGRES_USER", env_vars.get("POSTGRES_USER", "nocodb"))
    os.environ.setdefault("POSTGRES_PASSWORD", env_vars.get("POSTGRES_PASSWORD", "nocodb"))
    os.environ.setdefault("NOCODB_DB_POSTGRES_HOST", env_vars.get("NOCODB_DB_POSTGRES_HOST", "localhost"))
    os.environ.setdefault("NOCODB_DB_POSTGRES_PORT", env_vars.get("NOCODB_DB_POSTGRES_PORT", "5432"))
    return env_vars


def scrape_google_maps(niche, location, client=None):
    """Run gosom/google-maps-scraper or equivalent lookup.
    Returns a list of lead dicts: {business_name, phone, website, rating, review_count, address}.
    NOTE: This function calls the gosom/google-maps-scraper Python package or a
    placeholder that simulates its output when the scraper isn't installed.
    """
    # Try importing gosom if available
    try:
        import gosom
        print("[scraper] gosom/google-maps-scraper import available — using directly.", file=sys.stderr)
        # gosom returns a generator; we'll convert to list of dicts
        leads = []
        for lead in gosom.search(niche=niche, location=location):
            leads.append({
                "business_name": lead.get("name", ""),
                "phone": lead.get("phone", ""),
                "website": lead.get("website", ""),
                "rating": lead.get("rating", 0),
                "review_count": lead.get("reviews", 0),
                "address": lead.get("address", ""),
            })
        return leads
    except ImportError:
        pass

    # Fallback placeholder — generate a few sample leads until user installs gosom
    print(
        "[scraper] gosom not installed — returning placeholder leads. "
        "Install with: pip install gosom && gosom google-maps-scraper ...",
        file=sys.stderr,
    )
    return [
        {
            "business_name": f"{niche.title()} in {location.title()}",
            "phone": f"+2126{random.randint(1000000,9999999)}",
            "website": f"https://example-{random.randint(100,999)}.com",
            "rating": random.randint(3, 5),
            "review_count": random.randint(10, 200),
            "address": f"{random.randint(10, 99)} Rue de la Liberté, {location.title()}",
        }
        for _ in range(10)
    ]


def enrich_lead(lead, existing_phones=None, existing_emails=None):
    """Apply enrichment pipeline to a single lead dict (PRD §3 FR-1.2 / FR-1.3 / FR-1.4 / FR-1.5)."""
    website = lead.get("website", "")
    if not website:
        return None

    # 1. Crawl website for emails
    emails = crawl_website_emails(website)

    # 2. Normalize phone from scraped data
    raw_phone = lead.get("phone", "")
    e164 = normalize_phone(raw_phone)
    mobile_ok = is_mobile_e164(e164) if e164 else False

    # 3. MX-verify emails and filter junk
    verified_emails = []
    for e in emails:
        if has_mx(e):
            verified_emails.append(e)

    # 4. Deduplicate — check against existing DB leads
    deduped = dedupe_leads(
        [{"business_name": lead["business_name"], "phone": e164 or "", "website": website,
          "has_whatsapp": mobile_ok, "email": verified_emails[0] if verified_emails else "", "status": "New"}],
        existing_phones=existing_phones,
        existing_emails=existing_emails,
    )[0]

    # Merge enrichment results into the original lead
    result = dict(lead)
    result["email"] = deduped.get("email", "")
    result["has_whatsapp"] = deduped.get("has_whatsapp", False)
    result["status"] = deduped.get("status", "New")
    result["last_contacted_at"] = time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime())
    return result


def main():
    parser = argparse.ArgumentParser(description="0-Cost Marketing Automation Lead Scraper")
    parser.add_argument("--niche", required=True, help="Target niche keyword (e.g. 'Clinique Dentaire')")
    parser.add_argument("--location", required=True, help="Target location (e.g. 'Casablanca')")
    parser.add_argument("--output", default="leads.json", help="Output JSON file path")
    parser.add_argument("--test", action="store_true", help="Run test mode with placeholder data")
    args = parser.parse_args()

    env = load_config()

    if args.test:
        print("[mode] TEST — using placeholder leads.", file=sys.stderr)
        leads = [
            {
                "business_name": f"{args.niche.title()} in {args.location.title()}",
                "phone": "+212600000001",
                "website": "https://example1.com",
                "rating": 4,
                "review_count": 50,
                "address": f"{random.randint(10, 99)} Rue de la Liberté, {args.location.title()}",
            }
        ]
    else:
        leads = scrape_google_maps(args.niche, args.location)

    print(f"[scraper] Scraped {len(leads)} leads for {args.niche} in {args.location}", file=sys.stderr)

    # Enrich each lead and track existing data
    existing_phones = set()
    existing_emails = set()
    # In a real run, you'd query NocoDB here for existing phones/emails
    # For now: pass empty sets; dedupe_leads will only filter duplicates within this batch

    enriched = []
    for i, lead in enumerate(leads):
        enriched_lead = enrich_lead(lead, existing_phones, existing_emails)
        if enriched_lead:
            enriched.append(enriched_lead)
            # Track this lead's phone/email for dedupe within this run
            p = enriched_lead.get("phone", "") or ""
            e = (enriched_lead.get("email") or "").lower()
            if p:
                existing_phones.add(p)
            if e:
                existing_emails.add(e)
        # Be kind to Google — small delay
        time.sleep(random.uniform(1.0, 3.0))

    # Write to JSON
    out_path = Path(args.output)
    with open(out_path, "w", encoding="utf-8") as f:
        json.dump(enriched, f, ensure_ascii=False, indent=2)

    print(f"[scraper] Wrote {len(enriched)} enriched leads to {out_path}", file=sys.stderr)

    # Summary
    wa_ok = sum(1 for l in enriched if l.get("has_whatsapp"))
    print(f"[summary] WhatsApp-capable: {wa_ok}/{len(enriched)}", file=sys.stderr)
    print(f"[summary] MX-verified emails: {sum(1 for l in enriched if l.get('email'))}/{len(enriched)}", file=sys.stderr)

    return 0


if __name__ == "__main__":
    sys.exit(main())
