import os
import asyncio
import pandas as pd
from fastapi import FastAPI, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from playwright.async_api import async_playwright
from groq import Groq
from dotenv import load_dotenv

load_dotenv()

app = FastAPI()
app.add_middleware(CORSMiddleware, allow_origins=["*"], allow_methods=["*"], allow_headers=["*"])

# Initialize Groq Client
import os
client = Groq(api_key=os.getenv("GROQ_API_KEY"))

STATE_PORTALS = [
    "https://eprocure.gov.in/cppp/",
    "https://mahatenders.gov.in/nicgep/app",
]

# --- SCRAPER ENGINE ---
async def run_deep_scraper():
    print(">>> [SCRAPER] Task started...")
    
    # 1. Load Departments
    if not os.path.exists("organizations.txt"):
        print(">>> [ERROR] organizations.txt missing!")
        return
    with open("organizations.txt", "r") as f:
        departments = [line.strip() for line in f.readlines() if line.strip()]

    async with async_playwright() as p:
        # HEADLESS=FALSE allows you to see the browser and solve any Captcha manually!
        browser = await p.chromium.launch(headless=False) 
        page = await browser.new_page()
        master_data = []

        for portal in STATE_PORTALS:
            for dept in departments:
                try:
                    print(f">>> [SCRAPER] Navigating to {portal}")
                    await page.goto(portal, timeout=60000)
                    
                    # Target the search box (Common IDs for these portals)
                    search_box = await page.wait_for_selector('#txtSearch, input[name="txtSearch"]', timeout=10000)
                    await search_box.fill(dept)
                    await page.keyboard.press("Enter")
                    
                    # WAIT for the table to actually render (Critical Step)
                    print(f">>> [SCRAPER] Searching for table rows...")
                    await page.wait_for_timeout(5000) # Give it 5 seconds to load
                    
                    # GEPNIC portals use 'table.list_table' or 'tr.even/tr.odd'
                    rows = await page.query_selector_all(".list_table tr, #table tr")
                    
                    if len(rows) <= 1: # Only header found or nothing
                        print(f">>> [INFO] No data rows found for {dept}")
                        continue

                    for row in rows[1:]: # Skip Header
                        cols = await row.query_selector_all("td")
                        if len(cols) >= 4:
                            t_id = await cols[1].inner_text()
                            t_title = await cols[2].inner_text()
                            t_date = await cols[3].inner_text()
                            
                            master_data.append({
                                "Tender_ID": t_id.strip(),
                                "Department": dept,
                                "Title": t_title.strip(),
                                "Date": t_date.strip()
                            })
                    
                    print(f">>> [SCRAPER] Captured {len(master_data)} total entries so far.")

                except Exception as e:
                    print(f">>> [ERROR] Failed on {dept}: {e}")

        # 2. SAVE TO EXCEL
        if master_data:
            df = pd.DataFrame(master_data)
            df.to_excel("tender_history.xlsx", index=False)
            print(">>> [SUCCESS] Database is now POPULATED.")
        else:
            print(">>> [CRITICAL] Scraper finished but found 0 rows. Check for Captchas!")

        await browser.close()
# --- CHATBOT ROUTE ---
@app.post("/chat")
async def chat(request: dict):
    message = request.get("message", "")
    print(f">>> [CHAT] Received: {message}")
    
    context = "No historical data found in the Excel database."

    # CORRECTED: Search logic must be INSIDE the chat function
    if os.path.exists("tender_history.xlsx"):
        try:
            df = pd.read_excel("tender_history.xlsx")
            df = df.dropna(how='all') # Clean empty rows
            
            # Use 'message' (the variable from the request) for the search
            mask = df.apply(lambda row: row.astype(str).str.contains(message, case=False, na=False).any(), axis=1)
            results = df[mask].head(10)
            
            if not results.empty:
                context = results.to_string()
            else:
                # Fallback if no specific match
                context = "No direct match. Last 5 recorded tenders:\n" + df.tail(5).to_string()
                
        except Exception as e:
            context = f"Error reading database: {e}"

    chat_completion = client.chat.completions.create(
        messages=[
            {
                "role": "system", 
                "content": (
                    "You are the iCollabHub Tender Intelligence AI. "
                    "ALWAYS start your response with: 'Based on my 5-year historical analysis of Indian Government Tenders, here is the intelligence I retrieved:' "
                    "Use the provided context data to answer the user accurately."
                )
            },
            {"role": "user", "content": f"Context: {context}\n\nQuestion: {message}"}
        ],
        model="llama-3.3-70b-versatile",
    )
    return {"output": chat_completion.choices[0].message.content}

# --- TRIGGER ROUTE ---
@app.get("/update-data")
async def update_data(background_tasks: BackgroundTasks):
    background_tasks.add_task(run_deep_scraper)
    return {"status": "Scraper started. Check your terminal for progress logs!"}

if __name__ == "__main__":
    import uvicorn
    uvicorn.run(app, host="0.0.0.0", port=8000)