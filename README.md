# StockSense — AI Portfolio Intelligence v2

A fully local, end-to-end portfolio management app with AI insights,
real-time prices, exit signals, intraday picks, and multi-platform support.

---

## What You Get

| Feature | Details |
|---|---|
| **Live Prices** | Real NSE/BSE prices via Yahoo Finance (yfinance) |
| **Groww CSV** | Export from Groww → upload here → auto-parsed |
| **Zerodha API** | Direct holdings sync via Kite API (daily login) |
| **Screenshot Import** | Upload any portfolio screenshot → AI reads it |
| **PDF Import** | Upload broker statement PDF → AI extracts holdings |
| **Manual Entry** | Add stocks one by one with sector/platform tags |
| **Daily AI Insights** | Claude analyzes your live portfolio every day |
| **Exit Signals** | AI identifies when to exit based on price + context |
| **Intraday Picks** | AI generates LONG/SHORT setups with entry/SL/target |
| **AI Chat** | Full conversation with Claude about your portfolio |
| **Auto-refresh** | Prices refresh every 2 minutes during market hours |

---

## Quick Start

### 1. Prerequisites

- Python 3.9+
- An Anthropic API key → https://console.anthropic.com

### 2. Run

```bash
# Clone or download this folder, then:
cd stocksense

# Set your API key
export ANTHROPIC_API_KEY="sk-ant-your-key-here"

# One-command setup
bash setup.sh
```

Or manually:
```bash
cd backend
pip install -r requirements.txt
ANTHROPIC_API_KEY=sk-ant-xxx python main.py
```

Then open **http://localhost:8000** in your browser.

---

## Importing Your Portfolio

### Option 1 — Groww CSV
1. Open Groww app → Portfolio tab
2. Tap the download/export icon
3. Save the CSV file
4. In StockSense → Platforms tab → Upload CSV → Select "Groww"

### Option 2 — Zerodha Live API (Best option)
1. Go to https://developers.zerodha.com → Create an app
2. Cost: ₹2,000/month (waived if you trade enough)
3. Set redirect URL to `http://localhost:8000`
4. In StockSense → Platforms tab → Enter your API Key & Secret
5. Click "Get Login URL" → Login → Paste request_token
6. Holdings sync automatically ✅

> **Note:** Zerodha access tokens expire daily at 6 AM.
> You need to re-login each morning to sync fresh data.

### Option 3 — Screenshot / PDF
1. Take a screenshot of your Groww or Zerodha portfolio
2. In StockSense → Platforms → Upload screenshot
3. AI (Claude) reads and extracts all holdings automatically

### Option 4 — Manual Entry
Add stocks one by one with avg price, qty, and sector.

---

## Project Structure

```
stocksense/
├── backend/
│   ├── main.py          # FastAPI — all routes & AI integration
│   ├── requirements.txt
│   └── data/            # Local storage (auto-created)
│       ├── portfolio.json
│       └── settings.json
├── frontend/
│   └── index.html       # Full single-page app
├── setup.sh             # One-command launcher
└── README.md
```

---

## API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/api/portfolio` | GET | All holdings |
| `/api/portfolio/live` | GET | Holdings with live prices |
| `/api/portfolio/add` | POST | Add/update a stock |
| `/api/portfolio/{id}` | DELETE | Remove a stock |
| `/api/price/{symbol}` | GET | Live price for one stock |
| `/api/market/overview` | GET | NIFTY/SENSEX/sectors |
| `/api/import/csv` | POST | Upload CSV |
| `/api/import/image` | POST | Upload screenshot/PDF |
| `/api/zerodha/login-url` | GET | Get Kite login URL |
| `/api/zerodha/connect` | POST | Exchange token |
| `/api/zerodha/holdings` | GET | Import from Zerodha |
| `/api/ai/chat` | POST | Chat with AI |
| `/api/ai/daily-insights` | GET | Generate daily analysis |
| `/api/ai/exit-signals` | GET | AI exit scan |
| `/api/ai/intraday-picks` | GET | Generate trade ideas |

Full interactive docs: http://localhost:8000/docs

---

## Adding More Brokers Later

The architecture is modular. To add Upstox, Angel One, or any other broker:

1. Add a new import route in `backend/main.py`:
```python
@app.post("/api/import/upstox")
async def import_upstox(...):
    # Parse their API or CSV format
    # Call save_portfolio()
```

2. Add a card in the Platforms tab of `frontend/index.html`

That's it — everything else (AI analysis, live prices, exit signals) works automatically since it all reads from the same `portfolio.json`.

---

## Privacy

- All data stored **locally** in `data/` folder
- Nothing sent externally except:
  - Anthropic API (AI features — your portfolio is in the prompt)
  - Zerodha API (if you connect it)
  - Yahoo Finance (stock symbols only, for prices)

---

## Disclaimer

StockSense is for **educational and informational purposes only**.
It is not SEBI-registered financial advice.
Always do your own research before investing.
