"""
StockSense Backend — FastAPI
Handles: portfolio CRUD, live prices (yfinance), Zerodha Kite API,
         CSV/image import, AI analysis via Anthropic
"""

from fastapi import FastAPI, UploadFile, File, HTTPException, BackgroundTasks
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from pydantic import BaseModel
from typing import Optional, List
import json, os, base64, io, csv, re
from datetime import datetime
from pathlib import Path

import yfinance as yf
import anthropic
from dotenv import load_dotenv
load_dotenv(Path(__file__).parent / ".env")

app = FastAPI(title="StockSense API", version="2.0")

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_methods=["*"],
    allow_headers=["*"],
)

# ── Paths ──────────────────────────────────────────────────────────────────
_BASE = Path(__file__).parent
DATA_FILE = _BASE / "data" / "portfolio.json"
SETTINGS_FILE = _BASE / "data" / "settings.json"
DATA_FILE.parent.mkdir(exist_ok=True)

# ── Anthropic client ────────────────────────────────────────────────────────
def get_ai():
    key = os.environ.get("ANTHROPIC_API_KEY")
    if not key:
        load_dotenv(Path(__file__).parent / ".env", override=True)
        key = os.environ.get("ANTHROPIC_API_KEY")
    return anthropic.Anthropic(api_key=key)

ai = get_ai()

# ── Helpers ─────────────────────────────────────────────────────────────────
def load_portfolio() -> list:
    if DATA_FILE.exists():
        return json.loads(DATA_FILE.read_text())
    return []

def save_portfolio(data: list):
    DATA_FILE.write_text(json.dumps(data, indent=2))

def load_settings() -> dict:
    if SETTINGS_FILE.exists():
        return json.loads(SETTINGS_FILE.read_text())
    return {"zerodha_api_key": "", "zerodha_access_token": ""}

def save_settings(data: dict):
    SETTINGS_FILE.write_text(json.dumps(data, indent=2))

def nse_ticker(symbol: str) -> str:
    """Convert NSE symbol → yfinance ticker"""
    symbol = symbol.upper().strip()
    # Already formatted
    if symbol.endswith(".NS") or symbol.endswith(".BO"):
        return symbol
    # Indices
    indices = {
        "NIFTY": "^NSEI", "NIFTY50": "^NSEI",
        "SENSEX": "^BSESN", "BANKNIFTY": "^NSEBANK",
        "NIFTYIT": "^CNXIT", "NIFTYAUTO": "^CNXAUTO",
        "NIFTYPHARMA": "^CNXPHARMA",
    }
    if symbol in indices:
        return indices[symbol]
    return f"{symbol}.NS"

def fetch_price(symbol: str) -> dict:
    """Fetch latest price from yfinance"""
    try:
        ticker = nse_ticker(symbol)
        tk = yf.Ticker(ticker)
        info = tk.fast_info
        price = float(info.last_price or 0)
        prev_close = float(info.previous_close or price)
        change_amt = round(price - prev_close, 2)
        change_pct = round((change_amt / prev_close * 100) if prev_close else 0, 2)
        return {
            "symbol": symbol,
            "price": round(price, 2),
            "prev_close": round(prev_close, 2),
            "change": change_pct,
            "change_amt": change_amt,
            "volume": int(info.three_month_average_volume or 0),
            "52w_high": round(float(info.year_high or 0), 2),
            "52w_low": round(float(info.year_low or 0), 2),
            "source": "yfinance",
            "timestamp": datetime.now().isoformat(),
        }
    except Exception as e:
        return {
            "symbol": symbol, "price": 0, "prev_close": 0,
            "change": 0, "change_amt": 0,
            "error": str(e), "source": "error",
            "timestamp": datetime.now().isoformat(),
        }

# ═══════════════════════════════════════════════════════════════════════════
# PORTFOLIO ROUTES
# ═══════════════════════════════════════════════════════════════════════════

class StockEntry(BaseModel):
    symbol: str
    qty: float
    avg_price: float
    platform: str = "Manual"
    sector: str = "Equity"
    notes: str = ""

@app.get("/api/portfolio")
def get_portfolio():
    return load_portfolio()

@app.post("/api/portfolio/add")
def add_stock(entry: StockEntry):
    port = load_portfolio()
    # Check duplicate
    for i, s in enumerate(port):
        if s["symbol"].upper() == entry.symbol.upper() and s["platform"] == entry.platform:
            # Update existing
            port[i]["qty"] = entry.qty
            port[i]["avg_price"] = entry.avg_price
            port[i]["sector"] = entry.sector
            port[i]["notes"] = entry.notes
            save_portfolio(port)
            return {"status": "updated", "stock": port[i]}
    new = entry.dict()
    new["symbol"] = new["symbol"].upper()
    new["id"] = f"{new['symbol']}_{new['platform']}_{int(datetime.now().timestamp())}"
    new["added_at"] = datetime.now().isoformat()
    port.append(new)
    save_portfolio(port)
    return {"status": "added", "stock": new}

@app.delete("/api/portfolio/{stock_id}")
def delete_stock(stock_id: str):
    port = load_portfolio()
    port = [s for s in port if s.get("id") != stock_id]
    save_portfolio(port)
    return {"status": "deleted"}

@app.delete("/api/portfolio")
def clear_portfolio():
    save_portfolio([])
    return {"status": "cleared"}

# ═══════════════════════════════════════════════════════════════════════════
# PRICE ROUTES
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/api/price/{symbol}")
def get_price(symbol: str):
    return fetch_price(symbol)

@app.post("/api/prices/batch")
def get_prices_batch(symbols: List[str]):
    results = {}
    for sym in symbols:
        results[sym] = fetch_price(sym)
    return results

@app.get("/api/market/overview")
def get_market_overview():
    indices = ["NIFTY50", "SENSEX", "BANKNIFTY", "NIFTYIT", "NIFTYAUTO", "NIFTYPHARMA"]
    return {sym: fetch_price(sym) for sym in indices}

@app.get("/api/portfolio/live")
def get_live_portfolio():
    """Portfolio enriched with live prices"""
    port = load_portfolio()
    if not port:
        return []
    symbols = list(set(s["symbol"] for s in port))
    prices = {sym: fetch_price(sym) for sym in symbols}

    enriched = []
    for s in port:
        md = prices.get(s["symbol"], {})
        price = md.get("price", s["avg_price"])
        invested = s["avg_price"] * s["qty"]
        current_val = price * s["qty"]
        pnl = current_val - invested
        pnl_pct = (pnl / invested * 100) if invested else 0
        today_pnl = md.get("change_amt", 0) * s["qty"]

        enriched.append({
            **s,
            "current_price": price,
            "invested": round(invested, 2),
            "current_value": round(current_val, 2),
            "pnl": round(pnl, 2),
            "pnl_pct": round(pnl_pct, 2),
            "today_pnl": round(today_pnl, 2),
            "day_change_pct": md.get("change", 0),
            "52w_high": md.get("52w_high", 0),
            "52w_low": md.get("52w_low", 0),
            "market_data": md,
        })
    return enriched

# ═══════════════════════════════════════════════════════════════════════════
# IMPORT ROUTES
# ═══════════════════════════════════════════════════════════════════════════

@app.post("/api/import/csv")
async def import_csv(file: UploadFile = File(...), platform: str = "Unknown"):
    """Parse Groww or Zerodha CSV export"""
    content = (await file.read()).decode("utf-8", errors="ignore")
    reader = csv.DictReader(io.StringIO(content))
    rows = list(reader)

    if not rows:
        raise HTTPException(400, "CSV is empty or unreadable")

    # Detect format by column names
    cols = [c.lower().strip() for c in rows[0].keys()]
    imported = []

    for row in rows:
        row_lower = {k.lower().strip(): v for k, v in row.items()}
        try:
            # Groww format: Symbol, Quantity, Average Price, ...
            # Zerodha format: Tradingsymbol, Quantity, Average price, ...
            symbol = (
                row_lower.get("symbol") or
                row_lower.get("tradingsymbol") or
                row_lower.get("scrip name") or ""
            ).strip().upper()

            qty_raw = (
                row_lower.get("quantity") or
                row_lower.get("qty") or "0"
            )
            qty = float(str(qty_raw).replace(",", "") or 0)

            price_raw = (
                row_lower.get("average price") or
                row_lower.get("avg price") or
                row_lower.get("average cost") or
                row_lower.get("buy price") or "0"
            )
            avg_price = float(str(price_raw).replace(",", "").replace("₹", "") or 0)

            sector = (
                row_lower.get("sector") or
                row_lower.get("industry") or "Equity"
            )

            if symbol and qty > 0 and avg_price > 0:
                imported.append({
                    "symbol": symbol,
                    "qty": qty,
                    "avg_price": avg_price,
                    "platform": platform,
                    "sector": sector,
                    "notes": "",
                    "id": f"{symbol}_{platform}_{int(datetime.now().timestamp())}",
                    "added_at": datetime.now().isoformat(),
                })
        except Exception:
            continue

    if not imported:
        raise HTTPException(400, "Could not parse any valid stocks from CSV. Check column format.")

    # Merge with existing
    port = load_portfolio()
    existing_keys = {f"{s['symbol']}_{s['platform']}" for s in port}
    new_stocks = [s for s in imported if f"{s['symbol']}_{s['platform']}" not in existing_keys]
    port.extend(new_stocks)
    save_portfolio(port)
    return {"imported": len(new_stocks), "skipped": len(imported) - len(new_stocks), "stocks": new_stocks}

@app.post("/api/import/image")
async def import_from_image(file: UploadFile = File(...), platform: str = "Unknown"):
    """Use Claude Vision to extract portfolio from screenshot/PDF"""
    content = await file.read()
    ext = file.filename.lower().split(".")[-1] if file.filename else "jpg"
    mime = {
        "jpg": "image/jpeg", "jpeg": "image/jpeg",
        "png": "image/png", "gif": "image/gif",
        "webp": "image/webp", "pdf": "application/pdf",
    }.get(ext, "image/jpeg")

    b64 = base64.standard_b64encode(content).decode("utf-8")

    prompt = """Extract all stock holdings from this portfolio screenshot/statement.
Return ONLY valid JSON array, no explanation:
[
  {"symbol": "RELIANCE", "qty": 10, "avg_price": 2500.50, "sector": "Energy"},
  ...
]
Rules:
- symbol: NSE ticker in UPPERCASE (e.g. RELIANCE, TCS, INFY)
- qty: number of shares as float
- avg_price: average buy price as float in INR
- sector: guess from company name if visible, else "Equity"
- Skip any row with qty=0
- Only return the JSON array, nothing else"""

    if mime == "application/pdf":
        msg = ai.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1000,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "document", "source": {"type": "base64", "media_type": mime, "data": b64}},
                    {"type": "text", "text": prompt}
                ]
            }]
        )
    else:
        msg = ai.messages.create(
            model="claude-sonnet-4-6",
            max_tokens=1000,
            messages=[{
                "role": "user",
                "content": [
                    {"type": "image", "source": {"type": "base64", "media_type": mime, "data": b64}},
                    {"type": "text", "text": prompt}
                ]
            }]
        )

    raw = msg.content[0].text.strip()
    # Strip markdown fences if present
    raw = re.sub(r"```json\s*|```\s*", "", raw).strip()

    try:
        stocks = json.loads(raw)
    except json.JSONDecodeError:
        raise HTTPException(422, f"AI could not parse portfolio from image. Raw: {raw[:200]}")

    port = load_portfolio()
    existing_keys = {f"{s['symbol']}_{s['platform']}" for s in port}
    new_stocks = []
    for s in stocks:
        sym = s.get("symbol", "").upper().strip()
        if not sym:
            continue
        entry = {
            "symbol": sym,
            "qty": float(s.get("qty", 0)),
            "avg_price": float(s.get("avg_price", 0)),
            "platform": platform,
            "sector": s.get("sector", "Equity"),
            "notes": "",
            "id": f"{sym}_{platform}_{int(datetime.now().timestamp())}",
            "added_at": datetime.now().isoformat(),
        }
        key = f"{sym}_{platform}"
        if key not in existing_keys and entry["qty"] > 0:
            new_stocks.append(entry)
            existing_keys.add(key)

    port.extend(new_stocks)
    save_portfolio(port)
    return {"imported": len(new_stocks), "stocks": new_stocks}

# ═══════════════════════════════════════════════════════════════════════════
# ZERODHA INTEGRATION
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/api/zerodha/login-url")
def zerodha_login_url():
    """Generate Zerodha login URL"""
    settings = load_settings()
    api_key = settings.get("zerodha_api_key", "")
    if not api_key:
        raise HTTPException(400, "Zerodha API key not configured. Go to Settings.")
    url = f"https://kite.zerodha.com/connect/login?v=3&api_key={api_key}"
    return {"url": url, "message": "Open this URL in browser, login, then paste the request_token back here"}

@app.post("/api/zerodha/connect")
async def zerodha_connect(payload: dict):
    """Exchange request_token for access_token"""
    import hashlib
    settings = load_settings()
    api_key = settings.get("zerodha_api_key", "")
    api_secret = payload.get("api_secret", settings.get("zerodha_api_secret", ""))
    request_token = payload.get("request_token", "")

    if not all([api_key, api_secret, request_token]):
        raise HTTPException(400, "api_key, api_secret and request_token all required")

    checksum = hashlib.sha256(f"{api_key}{request_token}{api_secret}".encode()).hexdigest()

    import httpx
    async with httpx.AsyncClient() as client:
        resp = await client.post(
            "https://api.kite.trade/session/token",
            data={"api_key": api_key, "request_token": request_token, "checksum": checksum},
            headers={"X-Kite-Version": "3"}
        )
    if resp.status_code != 200:
        raise HTTPException(resp.status_code, f"Zerodha error: {resp.text}")

    data = resp.json()["data"]
    settings["zerodha_access_token"] = data["access_token"]
    settings["zerodha_api_key"] = api_key
    settings["zerodha_api_secret"] = api_secret
    save_settings(settings)
    return {"status": "connected", "user": data.get("user_name", ""), "expires": data.get("login_time", "")}

@app.get("/api/zerodha/holdings")
async def zerodha_holdings():
    """Fetch holdings from Zerodha Kite"""
    settings = load_settings()
    api_key = settings.get("zerodha_api_key", "")
    access_token = settings.get("zerodha_access_token", "")
    if not api_key or not access_token:
        raise HTTPException(401, "Zerodha not connected. Use /api/zerodha/login-url first.")

    import httpx
    async with httpx.AsyncClient() as client:
        resp = await client.get(
            "https://api.kite.trade/portfolio/holdings",
            headers={"X-Kite-Version": "3", "Authorization": f"token {api_key}:{access_token}"}
        )
    if resp.status_code != 200:
        raise HTTPException(resp.status_code, f"Zerodha error: {resp.text}")

    holdings = resp.json()["data"]
    port = load_portfolio()
    existing = {f"{s['symbol']}_Zerodha" for s in port}
    imported = []
    for h in holdings:
        sym = h["tradingsymbol"]
        if f"{sym}_Zerodha" not in existing and h["quantity"] > 0:
            entry = {
                "symbol": sym,
                "qty": h["quantity"],
                "avg_price": h["average_price"],
                "platform": "Zerodha",
                "sector": "Equity",
                "notes": f"P&L: ₹{h.get('pnl', 0):.0f}",
                "id": f"{sym}_Zerodha_{int(datetime.now().timestamp())}",
                "added_at": datetime.now().isoformat(),
            }
            imported.append(entry)
            existing.add(f"{sym}_Zerodha")

    port.extend(imported)
    save_portfolio(port)
    return {"imported": len(imported), "total_holdings": len(holdings), "stocks": imported}

# ═══════════════════════════════════════════════════════════════════════════
# AI ANALYSIS ROUTES
# ═══════════════════════════════════════════════════════════════════════════

SYSTEM_PROMPT = """You are StockSense AI — an expert Indian stock market advisor for NSE/BSE.
You specialize in: portfolio analysis, exit signals, intraday picks, risk management.

Rules:
- Always use ₹ for prices
- Give specific price levels for trades
- Always include stop-loss in trade suggestions
- Market hours: 9:15 AM – 3:30 PM IST (Mon–Fri)
- Be concise, direct, actionable
- Disclaimer at end: "⚠️ For educational purposes. Do your own research before investing."
- Format with emojis and clear sections for readability"""

def build_portfolio_context(live_portfolio: list) -> str:
    if not live_portfolio:
        return "No portfolio loaded."
    total_invested = sum(s["invested"] for s in live_portfolio)
    total_current = sum(s["current_value"] for s in live_portfolio)
    total_pnl = total_current - total_invested
    today_pnl = sum(s["today_pnl"] for s in live_portfolio)
    lines = [
        f"Portfolio Summary: {len(live_portfolio)} stocks",
        f"Total Invested: ₹{total_invested:,.0f}",
        f"Current Value: ₹{total_current:,.0f}",
        f"Total P&L: ₹{total_pnl:,.0f} ({total_pnl/total_invested*100:.1f}%)",
        f"Today's P&L: ₹{today_pnl:,.0f}",
        "",
        "Holdings:"
    ]
    for s in live_portfolio:
        lines.append(
            f"  • {s['symbol']} ({s['platform']}, {s['sector']}): "
            f"{s['qty']} shares @ avg ₹{s['avg_price']}, "
            f"current ₹{s['current_price']}, "
            f"P&L: {s['pnl_pct']:+.1f}%, "
            f"today: {s['day_change_pct']:+.2f}%"
        )
    return "\n".join(lines)

@app.post("/api/ai/chat")
async def ai_chat(payload: dict):
    """General AI chat with portfolio context"""
    message = payload.get("message", "")
    history = payload.get("history", [])

    live = get_live_portfolio()
    context = build_portfolio_context(live)

    system = f"{SYSTEM_PROMPT}\n\nCurrent Portfolio Data:\n{context}\n\nDate/Time: {datetime.now().strftime('%d %b %Y, %I:%M %p IST')}"

    messages = history[-8:] + [{"role": "user", "content": message}]

    resp = ai.messages.create(
        model="claude-sonnet-4-6",
        max_tokens=1000,
        system=system,
        messages=messages,
    )
    return {"reply": resp.content[0].text, "tokens": resp.usage.output_tokens}

@app.get("/api/ai/daily-insights")
async def daily_insights():
    """Generate daily portfolio insights"""
    live = get_live_portfolio()
    context = build_portfolio_context(live)
    prompt = f"""Give me today's portfolio insights. Portfolio data:
{context}

Structure your response as:
1. 📊 Portfolio Health Score (X/10) with brief reason
2. 🚨 Exit Alerts (stocks to sell/reduce with specific reasons)
3. 💪 Strengths (top performing holdings)
4. ⚠️ Watch List (positions needing monitoring)
5. 💡 Today's Action Items (max 3 concrete steps)"""

    resp = ai.messages.create(
        model="claude-sonnet-4-6", max_tokens=1000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}]
    )
    return {"insights": resp.content[0].text, "generated_at": datetime.now().isoformat()}

@app.get("/api/ai/exit-signals")
async def exit_signals():
    """AI-powered exit signal analysis"""
    live = get_live_portfolio()
    if not live:
        return {"signals": [], "analysis": "No portfolio loaded."}

    context = build_portfolio_context(live)
    prompt = f"""Analyze this portfolio and identify exit signals.
{context}

For each stock that needs attention, provide:
- Signal type: EXIT / REDUCE / TRAIL_SL / WATCH
- Reason (specific, data-driven)
- Suggested action with price levels

Focus on: stocks down >8%, stocks hitting 52w high, stocks with negative momentum today.
Return JSON array:
[{{"symbol":"X","signal":"EXIT","reason":"...","action":"Sell at ₹xxx","urgency":"HIGH/MEDIUM/LOW"}}]
Only JSON, no explanation."""

    resp = ai.messages.create(
        model="claude-sonnet-4-6", max_tokens=1000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}]
    )
    raw = re.sub(r"```json\s*|```\s*", "", resp.content[0].text).strip()
    try:
        signals = json.loads(raw)
    except Exception:
        signals = []
    return {"signals": signals, "generated_at": datetime.now().isoformat()}

@app.get("/api/ai/intraday-picks")
async def intraday_picks():
    """Generate intraday trade ideas"""
    live = get_live_portfolio()
    context = build_portfolio_context(live) if live else "No portfolio loaded"
    prompt = f"""Generate 3-4 intraday trade ideas for today on NSE.
User's portfolio context:
{context}

Consider: stocks with momentum, sector trends, volume breakouts.
Prioritize stocks already in the portfolio for clarity.

Return JSON array:
[{{
  "symbol": "RELIANCE",
  "direction": "LONG",
  "entry_low": 2880,
  "entry_high": 2895,
  "target1": 2930,
  "target2": 2960,
  "stop_loss": 2855,
  "risk_reward": "1:2.5",
  "reason": "...",
  "time_frame": "2-4 hours",
  "confidence": "HIGH/MEDIUM"
}}]
Only JSON array, no explanation."""

    resp = ai.messages.create(
        model="claude-sonnet-4-6", max_tokens=1000,
        system=SYSTEM_PROMPT,
        messages=[{"role": "user", "content": prompt}]
    )
    raw = re.sub(r"```json\s*|```\s*", "", resp.content[0].text).strip()
    try:
        picks = json.loads(raw)
    except Exception:
        picks = []
    return {"picks": picks, "generated_at": datetime.now().isoformat()}

# ═══════════════════════════════════════════════════════════════════════════
# SETTINGS
# ═══════════════════════════════════════════════════════════════════════════

@app.get("/api/health")
def health_check():
    """Fast health check for mobile app connection test"""
    return {"status": "ok", "version": "2.0"}

@app.get("/api/settings")
def get_settings():
    s = load_settings()
    # Mask secrets
    if s.get("zerodha_api_secret"):
        s["zerodha_api_secret"] = s["zerodha_api_secret"][:4] + "****"
    if s.get("zerodha_access_token"):
        s["zerodha_access_token"] = "****connected****"
    return s

@app.post("/api/settings")
def update_settings(payload: dict):
    settings = load_settings()
    for k in ["zerodha_api_key", "zerodha_api_secret"]:
        if payload.get(k):
            settings[k] = payload[k]
    save_settings(settings)
    return {"status": "saved"}

# ── Serve frontend ──────────────────────────────────────────────────────────
frontend_path = Path("../frontend")
if not frontend_path.exists():
    frontend_path = Path("frontend")   # fallback if copied locally
if frontend_path.exists():
    app.mount("/", StaticFiles(directory=str(frontend_path), html=True), name="frontend")

if __name__ == "__main__":
    import uvicorn
    uvicorn.run("main:app", host="0.0.0.0", port=8000, reload=False)
