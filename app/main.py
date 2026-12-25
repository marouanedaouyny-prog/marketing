import asyncio
import os
import subprocess
import json
from pathlib import Path
from fastapi import FastAPI, Request, Form, BackgroundTasks, HTTPException, Query
from fastapi.responses import HTMLResponse, RedirectResponse, JSONResponse, FileResponse
from fastapi.templating import Jinja2Templates
from app.database import init_db, get_db
from app.openwa import send_admin_alert
from app.billionmail import poll_imap_replies
from app.worker import run_campaign, campaign_states

app = FastAPI(title="0-Cost Marketing Automation Dashboard (Morocco)")

templates_dir = Path(__file__).parent / "templates"
templates_dir.mkdir(exist_ok=True)
templates = Jinja2Templates(directory=str(templates_dir))

# Shared state for last scraper run log
scraper_logs = {"status": "Idle", "last_run": None, "count": 0}


@app.on_event("startup")
async def startup_event():
    init_db()
    asyncio.create_task(imap_poll_loop())


async def imap_poll_loop():
    while True:
        try:
            poll_imap_replies()
        except Exception as e:
            print(f"[IMAP Loop Error]: {e}")
        await asyncio.sleep(60)


@app.get("/", response_class=HTMLResponse)
async def dashboard(request: Request, tab: str = "services", filter_segment: str = "all", filter_type: str = "all"):
    conn = get_db()
    cursor = conn.cursor()

    # Tab 1: Services
    cursor.execute("SELECT * FROM services ORDER BY id DESC")
    services = cursor.fetchall()

    # Tab 2: Leads & Scraper with filters
    query = "SELECT leads.*, services.name as service_name FROM leads LEFT JOIN services ON leads.service_id = services.id WHERE 1=1"
    params = []

    if filter_segment != "all":
        query += " AND leads.segment = ?"
        params.append(filter_segment)

    if filter_type == "whatsapp":
        query += " AND leads.has_whatsapp = 1"
    elif filter_type == "email":
        query += " AND leads.email != '' AND leads.email IS NOT NULL"
    elif filter_type == "landline":
        query += " AND leads.phone LIKE '+2125%'"

    query += " ORDER BY leads.id DESC"
    cursor.execute(query, params)
    leads = cursor.fetchall()

    # Tab 3: Campaigns
    cursor.execute("""
        SELECT s.*,
               (SELECT COUNT(*) FROM leads l WHERE l.service_id = s.id AND l.status = 'Selected') as queued_count,
               (SELECT COUNT(*) FROM leads l WHERE l.service_id = s.id AND l.status IN ('Email_Sent', 'WA_Sent')) as active_count,
               (SELECT COUNT(*) FROM leads l WHERE l.service_id = s.id AND l.status IN ('Replied', 'Accepted', 'Converted')) as success_count
        FROM services s
    """)
    campaigns = []
    for row in cursor.fetchall():
        d = dict(row)
        d["is_running"] = campaign_states.get(d["id"], False)
        campaigns.append(d)

    # Tab 4: Hot Leads
    cursor.execute("""
        SELECT leads.*, services.name as service_name
        FROM leads
        LEFT JOIN services ON leads.service_id = services.id
        WHERE leads.status IN ('Replied', 'Accepted', 'Converted')
        ORDER BY leads.id DESC
    """)
    hot_leads = cursor.fetchall()

    conn.close()

    morocco_cities = [
        "Casablanca", "Rabat", "Salé", "Marrakech", "Tanger",
        "Agadir", "Fès", "Meknès", "Kénitra", "Oujda", "Tétouan", "Mohammedia"
    ]

    return templates.TemplateResponse(
        request=request,
        name="index.html",
        context={
            "request": request,
            "tab": tab,
            "filter_segment": filter_segment,
            "filter_type": filter_type,
            "services": services,
            "leads": leads,
            "campaigns": campaigns,
            "hot_leads": hot_leads,
            "morocco_cities": morocco_cities,
            "scraper_logs": scraper_logs,
        }
    )


@app.post("/services/create")
async def create_service(
    name: str = Form(...),
    email_subject: str = Form(...),
    email_body: str = Form(...),
    wa_template: str = Form(...)
):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute(
        "INSERT INTO services (name, email_subject, email_body, wa_template) VALUES (?, ?, ?, ?)",
        (name, email_subject, email_body, wa_template)
    )
    conn.commit()
    conn.close()
    return RedirectResponse(url="/?tab=services", status_code=303)


@app.post("/services/{service_id}/delete")
async def delete_service(service_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM services WHERE id = ?", (service_id,))
    conn.commit()
    conn.close()
    return RedirectResponse(url="/?tab=services", status_code=303)


@app.post("/scraper/run")
async def run_scraper(
    niche: str = Form(...),
    city_select: str = Form("Casablanca"),
    custom_city: str = Form(""),
    segment: str = Form("service_no_website"),
    background_tasks: BackgroundTasks = BackgroundTasks()
):
    city = custom_city.strip() if custom_city.strip() else city_select
    scraper_logs["status"] = f"Running for {niche} in {city} ({segment})..."

    def _exec_scrape():
        script_path = Path(__file__).parent.parent / "scraper" / "main.py"
        output_path = Path(__file__).parent.parent / "leads_latest.json"
        res = subprocess.run(
            ["python", str(script_path), "--niche", niche, "--location", city, "--segment", segment, "--output", str(output_path), "--test"],
            capture_output=True, text=True
        )

        added = 0
        if output_path.exists():
            with open(output_path, "r", encoding="utf-8") as f:
                data = json.load(f)
            conn = get_db()
            cursor = conn.cursor()
            for item in data:
                cursor.execute("SELECT id FROM leads WHERE phone = ? OR email = ?", (item.get("phone"), item.get("email")))
                if not cursor.fetchone():
                    cursor.execute(
                        "INSERT INTO leads (business_name, niche, city, phone, email, website, has_whatsapp, has_website, segment, status) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, 'New')",
                        (
                            item.get("business_name"),
                            niche,
                            city,
                            item.get("phone"),
                            item.get("email"),
                            item.get("website"),
                            item.get("has_whatsapp", False),
                            item.get("has_website", False),
                            segment,
                        )
                    )
                    added += 1
            conn.commit()
            conn.close()

        scraper_logs["status"] = f"Completed! Added {added} Morocco leads for {niche} in {city}."
        scraper_logs["count"] = added

    background_tasks.add_task(_exec_scrape)
    return RedirectResponse(url="/?tab=leads", status_code=303)


@app.post("/leads/assign")
async def assign_leads(lead_ids: list[int] = Form(...), service_id: int = Form(...)):
    conn = get_db()
    cursor = conn.cursor()
    for lid in lead_ids:
        cursor.execute("UPDATE leads SET service_id = ?, status = 'Selected' WHERE id = ?", (service_id, lid))
    conn.commit()
    conn.close()
    return RedirectResponse(url="/?tab=leads", status_code=303)


@app.post("/leads/{lead_id}/delete")
async def delete_lead(lead_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("DELETE FROM leads WHERE id = ?", (lead_id,))
    conn.commit()
    conn.close()
    return RedirectResponse(url="/?tab=leads", status_code=303)


@app.post("/campaigns/{service_id}/toggle")
async def toggle_campaign(service_id: int, background_tasks: BackgroundTasks):
    current_state = campaign_states.get(service_id, False)
    if current_state:
        campaign_states[service_id] = False
    else:
        background_tasks.add_task(run_campaign, service_id)
    return RedirectResponse(url="/?tab=campaigns", status_code=303)


@app.post("/webhooks/openwa")
async def openwa_webhook(request: Request):
    try:
        payload = await request.json()
    except Exception:
        return JSONResponse({"status": "error", "message": "Invalid JSON"}, status_code=400)

    event = payload.get("event") or payload.get("type")
    data = payload.get("data", payload)

    if event in ("message.received", "incoming_message") or "body" in data:
        sender_raw = data.get("from") or data.get("sender", {}).get("id", "")
        phone_clean = sender_raw.split("@")[0].strip()
        body = data.get("body") or data.get("text") or data.get("message", "")
        is_from_me = data.get("fromMe", False)

        if not is_from_me and phone_clean and body:
            conn = get_db()
            cursor = conn.cursor()
            cursor.execute("SELECT id, business_name, phone, status FROM leads WHERE phone LIKE ?", (f"%{phone_clean}%",))
            lead = cursor.fetchone()

            if lead and lead["status"] not in ("Accepted", "Converted", "Opt_Out"):
                lead_id, business_name, phone, current_status = lead["id"], lead["business_name"], lead["phone"], lead["status"]

                lower_body = body.lower().strip()
                if lower_body in ("stop", "unsubscribe", "لا"):
                    new_status = "Opt_Out"
                else:
                    positive_keywords = ["ok", "oui", "yes", "interested", "mhtam", "bghit", "tamam", "d'accord"]
                    is_accepted = any(kw in lower_body for kw in positive_keywords)
                    new_status = "Accepted" if is_accepted else "Replied"

                cursor.execute("UPDATE leads SET status = ? WHERE id = ?", (new_status, lead_id))
                cursor.execute(
                    "INSERT INTO messages (lead_id, channel, direction, content) VALUES (?, 'whatsapp', 'inbound', ?)",
                    (lead_id, body)
                )
                conn.commit()
                conn.close()

                if new_status in ("Replied", "Accepted"):
                    send_admin_alert(new_status, business_name, "whatsapp", body, phone or phone_clean)

    return JSONResponse({"status": "success"})


@app.get("/accept/{lead_id}", response_class=HTMLResponse)
async def accept_lead_link(lead_id: int):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("SELECT * FROM leads WHERE id = ?", (lead_id,))
    lead = cursor.fetchone()

    if not lead:
        conn.close()
        raise HTTPException(status_code=404, detail="Lead not found")

    if lead["status"] != "Accepted":
        cursor.execute("UPDATE leads SET status = 'Accepted' WHERE id = ?", (lead_id,))
        cursor.execute(
            "INSERT INTO messages (lead_id, channel, direction, content) VALUES (?, 'web', 'inbound', 'Clicked One-Click Acceptance Link')",
            (lead_id,)
        )
        conn.commit()
        send_admin_alert("Accepted", lead["business_name"], "web-link", "Clicked Acceptance Link", lead["phone"] or "N/A")

    conn.close()

    return """
    <html>
    <head><title>Accepted — Thank You!</title><script src="https://cdn.tailwindcss.com"></script></head>
    <body class="bg-gray-50 flex items-center justify-center h-screen">
        <div class="bg-white p-8 rounded-2xl shadow-xl max-w-md text-center">
            <div class="text-green-500 text-6xl mb-4">✓</div>
            <h1 class="text-2xl font-bold text-gray-800 mb-2">Offer Accepted!</h1>
            <p class="text-gray-600 mb-6">Thank you for confirming. Our growth specialist has been notified and will reach out to you shortly.</p>
            <a href="/" class="inline-block bg-blue-600 text-white px-6 py-2 rounded-xl font-medium hover:bg-blue-700">Close Window</a>
        </div>
    </body>
    </html>
    """


@app.post("/leads/{lead_id}/status")
async def update_lead_status(lead_id: int, status: str = Form(...)):
    conn = get_db()
    cursor = conn.cursor()
    cursor.execute("UPDATE leads SET status = ? WHERE id = ?", (status, lead_id))
    conn.commit()
    conn.close()
    return RedirectResponse(url="/?tab=hot_leads", status_code=303)


@app.get("/bg.mp4")
async def get_bg_video():
    video_path = Path(__file__).resolve().parent.parent / "bg.mp4"
    if not video_path.exists():
        raise HTTPException(status_code=404, detail="Background video not found")
    return FileResponse(path=str(video_path), media_type="video/mp4")
