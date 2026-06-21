# 🤖 TR-KIMS AI Agent
### EHR DIS TAT Report Automation · Zero Budget · Runs Anywhere in the World

![Zero Budget](https://img.shields.io/badge/Infrastructure_Cost-$0.00-brightgreen)
![Python](https://img.shields.io/badge/Python-3.11+-blue)
![AI](https://img.shields.io/badge/AI-Gemini_1.5_Flash-orange)
![Deploy](https://img.shields.io/badge/Deploy-Anywhere-purple)

> **An autonomous AI agent** that fetches EHR lab data, calculates TAT metrics,
> detects anomalies, generates AI-powered insights (via Gemini), produces PDF + HTML reports,
> and sends alerts — all on **$0 infrastructure cost**.

---

## ⚡ Quick Start (3 Steps)

```bash
# 1. Install dependencies
pip install -r requirements.txt

# 2. Configure environment (copy and edit)
copy .env.example .env

# 3. Run the agent
python agent_runner.py
```

That's it. Works on **Windows, Linux, Mac, Docker, GitHub Actions, Cloud Run**.

---

## 🚀 Commands

| Command | Description |
|---------|-------------|
| `python agent_runner.py` | Run once immediately |
| `python agent_runner.py --schedule` | Run daily on schedule (6 AM) |
| `python agent_runner.py --dry-run` | Validate config only |
| `python agent_runner.py --validate` | Fetch & validate data only |
| `python agent_runner.py --create-sample` | Create sample Excel test data |

---

## 📁 Project Structure

```
TR-KIMS/
├── agent_runner.py              ← Main entry point (run this)
├── requirements.txt             ← Python dependencies
├── .env.example                 ← Environment variable template
├── Dockerfile                   ← Container for any cloud
├── .github/
│   └── workflows/
│       └── agent_runner.yml     ← Free GitHub Actions cron
│
├── agent/
│   ├── core/
│   │   ├── config.py            ← All configuration
│   │   ├── logger.py            ← Structured logging
│   │   ├── memory.py            ← SQLite state store
│   │   └── scheduler.py        ← Daily scheduler
│   │
│   ├── data/
│   │   ├── fetcher.py           ← Excel/CSV/Sheets/DB reader
│   │   └── validator.py        ← Data quality checker
│   │
│   ├── analysis/
│   │   ├── tat_calculator.py    ← TAT metrics engine
│   │   ├── anomaly_detector.py ← Z-score + IQR detection
│   │   └── ai_insights.py      ← Gemini AI integration
│   │
│   └── report/
│       ├── pdf_generator.py     ← Professional PDF report
│       ├── html_dashboard.py   ← Interactive HTML + Plotly
│       └── alert_sender.py     ← Email + Telegram alerts
│
├── data/
│   └── ehr_data.xlsx            ← Place your EHR data here
└── output/
    ├── TAT_Report_YYYYMMDD.pdf  ← Generated PDF
    ├── TAT_Dashboard_YYYYMMDD.html ← Interactive dashboard
    └── latest_metrics.json      ← JSON for web UI
```

---

## 🔑 Required: Free API Keys

| Service | Purpose | Register | Free Limit |
|---------|---------|----------|-----------|
| Google AI Studio | Gemini AI insights | [aistudio.google.com](https://aistudio.google.com) | 1M tokens/day |
| Gmail App Password | Email alerts | [Google Account](https://myaccount.google.com/apppasswords) | Free |
| Telegram BotFather | Telegram alerts | [@BotFather](https://t.me/botfather) | Unlimited |

---

## 📊 Input Data Format

Place your Excel file at `data/ehr_data.xlsx` with these columns:

| Column | Description | Example |
|--------|-------------|---------|
| `sample_id` | Unique lab sample ID | `S10001` |
| `test_name` | Test ordered | `CBC`, `LFT` |
| `ordered_at` | Order timestamp | `2024-06-21 08:30:00` |
| `reported_at` | Result timestamp | `2024-06-21 10:15:00` |
| `branch` | Hospital branch | `Main Campus` |
| `department` | Lab department | `Hematology` |
| `priority` | `routine`/`urgent`/`stat` | `routine` |
| `doctor` | Ordering physician | `Dr. Patel` |

> Column names are configurable via `.env` — no code changes needed.

---

## 🌍 Deployment Options (All Free)

### Option 1: Local Machine
```bash
python agent_runner.py --schedule
```

### Option 2: GitHub Actions (recommended)
Push to GitHub → Actions runs daily at 6 AM automatically.
Reports uploaded as downloadable artifacts.

### Option 3: Docker (any cloud)
```bash
docker build -t tr-kims-agent .
docker run --env-file .env tr-kims-agent
```

### Option 4: Google Cloud Run (free 2M requests/month)
```bash
gcloud run deploy tr-kims-agent --source . --region asia-south1
```

### Option 5: Railway / Render / Fly.io
Connect your GitHub repo → auto-deploy on push (all free tiers).

---

## 📈 What the Agent Produces

1. **PDF Report** — Professional branded report with KPIs, branch analysis, AI insights, anomaly table
2. **HTML Dashboard** — Interactive Plotly charts, dark mode, mobile-responsive
3. **JSON Export** — Machine-readable metrics for web UI integration
4. **Email Alert** — Summary with PDF attachment
5. **Telegram Alert** — Instant mobile notification with key metrics

---

## 🧠 AI Insights (Powered by Gemini 1.5 Flash)

The agent calls Gemini to generate:
- **Executive Summary** — CEO/CMO-ready paragraph
- **Key Findings** — Specific observations from data
- **Root Cause Analysis** — Why TAT breaches are happening
- **Recommendations** — Prioritized, actionable steps
- **Prediction** — 7-day forecast based on current trend

> If Gemini API key is not set, the agent uses **rule-based insights** as fallback — still fully functional.

---

## 💰 Total Cost

| Item | Cost |
|------|------|
| Compute (GitHub Actions / Cloud Run) | **$0** |
| AI (Gemini 1.5 Flash free tier) | **$0** |
| Storage (GitHub repo) | **$0** |
| Notifications (Gmail + Telegram) | **$0** |
| Database (SQLite) | **$0** |
| **TOTAL** | **$0.00/month** |

---

## 🛡️ Data Privacy

- All data processed **locally** by default
- No patient data is sent externally unless you configure cloud services
- Only **aggregated TAT metrics** (not individual records) are sent to Gemini API
- `.env` file and data files are excluded from git via `.gitignore`
