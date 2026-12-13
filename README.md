# 0-Cost Marketing Automation Web App & Custom Dashboard (Zero n8n)

A self-hosted, **0-cost B2B marketing automation web application and custom dashboard**. This architecture replaces all heavy third-party orchestrators (like n8n) with a self-contained **FastAPI + SQLite + Tailwind Web UI** backend, integrating directly with **OpenWA** for WhatsApp messaging and **BillionMail** for email outreach.

---

## Architecture & Tech Stack ($0/Month)

| Component | Tool / Technology | Role |
| :--- | :--- | :--- |
| **Infrastructure** | Docker Compose | Runs SQLite, OpenWA, and FastAPI backend at $0/month. |
| **Backend & Dashboard** | **Python (FastAPI)** + **SQLite** + **HTML/Tailwind** | Self-contained web app with 4 tabs for services, leads, campaigns, and hot leads. |
| **WhatsApp Engine** | **OpenWA** (`ghcr.io/rmyndharis/openwa:latest`, port `2785`) | Unofficial WhatsApp REST API & webhooks (`message.received`). |
| **Email Engine** | **BillionMail** (SMTP/IMAP) | Delivers outreach emails and polls inbox for replies. |
| **Scraper & Enrichment** | Python (`httpx`, `BeautifulSoup`, `dnspython`) | Scrapes Google Maps leads, crawls websites for emails, normalizes phones. |

---

## Project Structure

```
├── docker-compose.yml       # Full stack (OpenWA + FastAPI app)
├── Dockerfile               # FastAPI app container
├── requirements.txt         # Python dependencies
├── .env.example             # Configuration template
├── prd.md                   # Product Requirements Document
├── scraper/
│   ├── enrich.py            # Email crawler, MX validator, E.164 phone normalizer, spintax
│   └── main.py              # CLI scraper orchestrator
└── app/
    ├── database.py          # SQLite schema & connection
    ├── openwa.py            # OpenWA REST client & admin alerts
    ├── billionmail.py       # BillionMail SMTP & IMAP reply listener
    ├── worker.py            # Background outreach runner with anti-ban & caps
    ├── main.py              # FastAPI routes & webhook handler
    └── templates/
        └── index.html       # 4-tab Tailwind Web Dashboard
```

---

## Step-by-Step Quick Start Guide

### 1. Configure Environment
Copy `.env.example` to `.env` and fill in your OpenWA credentials, BillionMail SMTP/IMAP settings, and your personal WhatsApp number for hot lead alerts:
```bash
cp .env.example .env
```

### 2. Start the Stack with Docker Compose
Run the entire stack with a single command:
```bash
docker compose up -d --build
```
* **Dashboard & Web App:** `http://localhost:8000`
* **OpenWA WhatsApp Engine:** `http://localhost:2785`

### 3. Scan WhatsApp QR Code & Authenticate OpenWA
1. Open your browser to `http://localhost:2785` or check the OpenWA container logs to scan the WhatsApp QR code with your dedicated marketing phone:
   ```bash
   docker logs -f openwa
   ```
2. Once paired, OpenWA is ready to send and receive WhatsApp messages.

### 4. Configure BillionMail SMTP & IMAP
Ensure your BillionMail SMTP and IMAP settings are correctly populated in `.env` so outbound emails are delivered and incoming replies are automatically polled every 60 seconds.

### 5. Use the 4-Tab Web Dashboard (`http://localhost:8000`)
1. **Services & Templates:** Create your service offerings and customize Email and WhatsApp templates (supporting `{name}`, `{business}`, `{service}`, `{accept_url}`, and spintax `{Hi|Salam|Hello}`).
2. **Scraper & Leads:** Run automated Google Maps scraper jobs (niche + city), inspect leads, select specific target clients, and assign them to a service queue.
3. **Campaigns:** Start or Pause outreach campaigns. The background worker handles anti-ban delays (45–120s) and automatic suppression when leads reply.
4. **Hot Leads:** View leads who accepted or replied, check message history, toggle status (`Converted` / `Archived`), and click **"Open WhatsApp"** to chat instantly (`wa.me`).
