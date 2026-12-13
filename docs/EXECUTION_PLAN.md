# Execution Plan — 0-Cost Marketing Automation & Lead Outreach System
Stack: Python, Docker, PostgreSQL, NocoDB, n8n, Evolution API, Telegram Bot
## Phase 1 — Infrastructure (Docker Compose stack)
- [ ] Goal: Run PostgreSQL, NocoDB, n8n, Evolution API locally via Docker Compose
- [ ] Files: docker-compose.yml, .env.example
- [ ] Verify: `docker compose up -d` then `docker ps` shows 4 containers
- [ ] Done when: all four services healthy on localhost
## Phase 2 — Scraper & Enrichment Pipeline (Python)
- [ ] Goal: Google Maps scraper + website email extractor + MX/WhatsApp validator → NocoDB
- [ ] Files: scraper/requirements.txt, scraper/main.py, scraper/enrich.py
- [ ] Verify: run scraper on a test niche, confirm leads appear in NocoDB
- [ ] Done when: clean leads flow into the leads table with status New
## Phase 3 — Outreach Workflows (n8n)
- [ ] Goal: n8n workflows for Email (Brevo/Gmail) + WhatsApp (Evolution API) with spintax, random delays, business-hours gating, daily caps
- [ ] Files: n8n/workflows/*.json
- [ ] Verify: trigger a workflow, confirm message sent and lead status advances
- [ ] Done when: Day 1 email and Day 2 WhatsApp follow-up execute on schedule
## Phase 4 — Reply Detection & Telegram Notifications
- [ ] Goal: IMAP/Gmail trigger + Evolution API webhook match replies to leads, auto-pause sequence, Telegram alert with payload
- [ ] Files: n8n/workflows/reply-detection.json, notifier/telegram.py
- [ ] Verify: send a test reply, confirm lead marked Replied and Telegram message received
- [ ] Done when: end-to-end reply detection → auto-pause → notify works