# Project: 0-Cost Open-Source Marketing Automation & Lead Outreach System

Brief:
# Product Requirements Document (PRD): 0-Cost Open-Source Marketing Automation & Lead Outreach System

## 1. Executive Summary
This document outlines the requirements for a self-hosted, **0-cost, open-source B2B marketing automation platform**. The system automates the end-to-end client acquisition pipeline:
1. **Lead Generation:** Scraping targeted business phone numbers and emails from public sources (Google Maps + Business Websites).
2. **Multi-Channel Outreach:** Sending personalized service pitches via **Email** and **WhatsApp** with built-in anti-ban and deliverability guardrails.
3. **Email Plugin & Real-Time Notifications:** Integrating directly with the user's inbox (via IMAP/Gmail API) and WhatsApp webhooks to detect client replies, pause automated follow-ups, and trigger instant notifications.

## Stack: Python, Docker, NocoDB, PostgreSQL, n8n, Evolution API, Telegram Bot.

Moment:
Scraping a niche in one click, enriching emails/WhatsApp numbers, running multi-channel outreach, and receiving instant Telegram notification when a lead replies.

Asks:
- Docker Compose stack (PostgreSQL, NocoDB, n8n, Evolution API)
- Python scraper for Google Maps leads
- Python website email extractor + MX/WhatsApp validator
- n8n outreach workflows with spintax and random delays
- Telegram notifications for replies

Riskiest unknown:
Whether gosom/google-maps-scraper is publicly accessible and runnable; WhatsApp warm-up and anti-ban timing are external constraints.

The one thing that must not break:
Lead flow: scrape → enrich → dedupe → NocoDB → outreach → reply detection → Telegram notify.

Number phrases in effect: none

Time: not specified

Call 100x-setup to change model assignments.
