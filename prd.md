# Product Requirements Document (PRD): 0-Cost Marketing Automation Web App & Custom Dashboard (Zero n8n)

## 1. Executive Summary
This document outlines the architecture and requirements for a self-hosted, **0-cost B2B marketing automation web application and dashboard**. The system replaces all heavy third-party workflow orchestrators (like n8n) with a self-contained **FastAPI + SQLite + Tailwind Web UI** backend, integrating directly with:
1. **WhatsApp Engine — OpenWA** (`ghcr.io/rmyndharis/openwa:latest`, Baileys-based, REST API + Webhooks).
2. **Email Engine — BillionMail** (SMTP for sending outreach, IMAP for polling lead replies).
3. **Lead Scraper & Enrichment** (Google Maps scraper + website email crawler + MX/WhatsApp validator).
4. **Direct Personal WhatsApp Alerts** (`ADMIN_WHATSAPP_NUMBER`) when leads reply or accept.

---

## 2. Target Architecture & Open-Source Tech Stack ($0 Cost)

| Component | Tool / Technology | Role |
| :--- | :--- | :--- |
| **Infrastructure** | Docker Compose | Runs SQLite, OpenWA, and FastAPI backend at $0/month. |
| **Backend & Dashboard** | **Python (FastAPI)** + **SQLite** + **HTML/Tailwind CDN / HTMX** | Self-contained web app with 4 tabs for services, leads, campaigns, and hot leads. |
| **WhatsApp Engine** | **OpenWA** (`ghcr.io/rmyndharis/openwa:latest`, port `2785`) | Unofficial WhatsApp REST API & webhooks (`message.received`). |
| **Email Engine** | **BillionMail** (SMTP/IMAP) | Delivers outreach emails and polls inbox for replies. |
| **Scraper & Enrichment** | Python (`httpx`, `BeautifulSoup`, `dnspython`) | Scrapes Google Maps leads, crawls websites for emails, normalizes phones. |

---

## 3. Functional Requirements

### Module 1: Services & Custom Templates
* **FR-1.1:** CRUD management for **My Services** (e.g., Web Design, Ads, SEO).
* **FR-1.2:** Each service stores an **Email template** (subject + body) and a **WhatsApp template** supporting dynamic variables (`{name}`, `{business}`, `{service}`, `{accept_url}`) and spintax (`{Hi|Salam|Hello}`).

### Module 2: Scraper & Selective Client Targeting
* **FR-2.1:** Launch scrape jobs (niche + city) directly from the dashboard using the integrated `scraper/main.py` pipeline.
* **FR-2.2:** Display scraped leads with checkboxes so the user can select specific clients and assign them to a service.

### Module 3: Built-In Outreach Runner
* **FR-3.1:** Background async worker controlled from the dashboard (**Start / Pause / Resume** per service campaign).
* **FR-3.2:** Sends Email via BillionMail SMTP and WhatsApp via OpenWA REST API (`/messages/send`).
* **FR-3.3:** Anti-ban protections: configurable random delay between WhatsApp sends (`45–120s`), daily sending caps (`20` WA/day, `50` Email/day), and automatic suppression upon reply/stop.

### Module 4: Reply Detection & Personal WhatsApp Alerts
* **FR-4.1 (WhatsApp Webhook):** Handle OpenWA `message.received` webhooks (`POST /webhooks/openwa`), match sender phone to lead in SQLite, stop outreach, save message history.
* **FR-4.2 (Intent Classification):** Auto-classify status as `ACCEPTED` if reply matches positive intent keywords (`ok`, `oui`, `yes`, `interested`, `tamam`, `d'accord`), otherwise `REPLIED`.
* **FR-4.3 (IMAP Reply Poll):** Background task polling BillionMail IMAP inbox every 60 seconds; matches incoming email to lead -> marks `REPLIED`.
* **FR-4.4 (One-Click Acceptance Link):** `GET /accept/{lead_id}` renders confirmation page, stops outreach, marks lead `ACCEPTED`.
* **FR-4.5 (Instant Personal WhatsApp Alert):** Whenever a lead becomes `ACCEPTED` or `REPLIED`, call OpenWA to send a summary message to `ADMIN_WHATSAPP_NUMBER` with status badge, business name, channel, message preview, and direct `wa.me` chat link.

### Module 5: Custom Web Dashboard (4 Tabs)
1. **Services & Templates:** Create/edit services and outreach templates.
2. **Scraper & Leads:** Run scraper, inspect leads, select clients, assign to service.
3. **Campaigns:** Choose service, view queue, Start/Pause outreach, view live progress and logs.
4. **Hot Leads:** Dedicated view for accepted/replied leads, message history, status toggle (`Converted` / `Archived`), and one-click `wa.me` chat button.

---

## 4. Database Schema (SQLite)

### Table: `services`
* `id` (INTEGER PRIMARY KEY), `name` (TEXT), `email_subject` (TEXT), `email_body` (TEXT), `wa_template` (TEXT), `created_at` (DATETIME)

### Table: `leads`
* `id` (INTEGER PRIMARY KEY), `service_id` (INTEGER, foreign key), `business_name` (TEXT), `niche` (TEXT), `city` (TEXT), `phone` (TEXT), `email` (TEXT), `website` (TEXT), `has_whatsapp` (BOOLEAN), `status` (TEXT: `New`, `Selected`, `Email_Sent`, `WA_Sent`, `Replied`, `Accepted`, `Converted`, `Opt_Out`), `created_at` (DATETIME)

### Table: `messages`
* `id` (INTEGER PRIMARY KEY), `lead_id` (INTEGER), `channel` (TEXT: `email` or `whatsapp`), `direction` (TEXT: `outbound` or `inbound`), `content` (TEXT), `timestamp` (DATETIME)
