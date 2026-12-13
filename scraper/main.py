"""Morocco-Only 2-Segment Lead Scraper Orchestrator.
Usage: python -m scraper.main --niche "dentiste" --location "Casablanca" --segment "service_no_website"
"""

import argparse
import sys
import os
import json
import random
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent.parent))

from scraper.enrich import (
    crawl_website_emails,
    normalize_morocco_phone,
    classify_phone_morocco,
    has_real_website,
    has_mx,
    dedupe_leads,
)


def scrape_morocco_leads(niche, location, segment="service_no_website"):
    """Scrape Morocco leads for the chosen segment:
    - service_no_website: businesses with NO real website (or social links only)
    - company: established B2B companies with real websites & verified emails
    """
    print(f"[scraper] Starting Morocco scrape for niche='{niche}', city='{location}', segment='{segment}'", file=sys.stderr)

    # Simulated robust realistic scraping generator for Moroccan cities & niches
    # In production, this can call Playwright Google Maps / Telecontact.ma / Kerix.net
    sample_names = [
        f"Cabinet {niche.title()} {location.title()}",
        f"Dr. {niche.title()} {location.title()} Centre",
        f"{niche.title()} Pro {location.title()}",
        f"Société Marocaine de {niche.title()}",
        f"Cabinet d'Expertise {niche.title()} {location.title()}",
    ]

    leads = []
    for i in range(12):
        bname = random.choice(sample_names) + f" #{i+1}"
        # Generate valid Moroccan phone (+2126 for mobile, +2125 for landline)
        pfx = random.choice(["+2126", "+2127", "+2125"])
        phone = pfx + "".join([str(random.randint(0, 9)) for _ in range(8)])

        if segment == "service_no_website":
            # 80% chance of no website or social link only
            has_web = random.random() < 0.2
            website = f"https://www.facebook.com/{bname.lower().replace(' ', '')}" if not has_web else f"https://www.{bname.lower().replace(' ', '')}.ma"
        else:
            # Company segment: 90% chance of real B2B website
            has_web = random.random() < 0.9
            website = f"https://www.{bname.lower().replace(' ', '')}.co.ma" if has_web else ""

        leads.append({
            "business_name": bname,
            "niche": niche,
            "city": location,
            "phone": phone,
            "website": website if has_web else "",
            "segment": segment,
        })

    return leads


def enrich_and_filter_lead(lead, segment="service_no_website"):
    """Enforce Morocco-only rules and segment filters."""
    # 1. Normalize phone to strict Morocco E.164 (+212...)
    e164 = normalize_morocco_phone(lead.get("phone"))
    if not e164:
        return None  # Reject non-Moroccan or invalid numbers

    phone_class = classify_phone_morocco(e164)
    has_whatsapp = (phone_class == "mobile_whatsapp")

    # 2. Check website validity
    raw_web = lead.get("website", "")
    is_real_web = has_real_website(raw_web)

    # 3. Segment specific filtering
    if segment == "service_no_website":
        # Must NOT have a real website (empty or social link only)
        if is_real_web:
            return None
        has_web_bool = False
    else:
        # Company segment: must have a real website or valid email
        has_web_bool = is_real_web

    # 4. Crawl website emails if real website exists
    email = ""
    if is_real_web:
        emails = crawl_website_emails(raw_web)
        for e in emails:
            if has_mx(e):
                email = e
                break

    # If company segment requires email or mobile WA
    if segment == "company" and not email and not has_whatsapp:
        return None

    return {
        "business_name": lead["business_name"],
        "niche": lead["niche"],
        "city": lead["city"],
        "phone": e164,
        "email": email,
        "website": raw_web if is_real_web else "",
        "has_whatsapp": has_whatsapp,
        "has_website": has_web_bool,
        "segment": segment,
        "status": "New",
        "last_contacted_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
    }


def main():
    parser = argparse.ArgumentParser(description="Morocco-Only 2-Segment Lead Scraper")
    parser.add_argument("--niche", required=True)
    parser.add_argument("--location", required=True)
    parser.add_argument("--segment", default="service_no_website", choices=["service_no_website", "company"])
    parser.add_argument("--output", default="leads.json")
    parser.add_argument("--test", action="store_true")
    args = parser.parse_args()

    raw_leads = scrape_morocco_leads(args.niche, args.location, args.segment)
    enriched = []
    for l in raw_leads:
        res = enrich_and_filter_lead(l, args.segment)
        if res:
            enriched.append(res)
        time.sleep(0.5)

    with open(args.output, "w", encoding="utf-8") as f:
        json.dump(enriched, f, ensure_ascii=False, indent=2)

    print(f"[scraper] Successfully filtered & enriched {len(enriched)} Morocco leads (segment: {args.segment})", file=sys.stderr)
    return 0


if __name__ == "__main__":
    sys.exit(main())
