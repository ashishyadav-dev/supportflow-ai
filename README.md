# 🛡️ SupportFlow AI — Autonomous SaaS Support & Triage Backend

> **A full-stack FastAPI + SQLite + LangGraph + Google Gemini backend** that triages customer support tickets asynchronously, checks real order/payment records in a relational database, and decides whether to **auto-resolve** with a reply or **escalate** to a human agent.

## 🚀 Live Deployment (Railway)

- **Web Dashboard UI:** https://supportflow-ai-production-2ff7ccdb.up.railway.app/ui
- **Swagger API Docs:** https://supportflow-ai-production-2ff7ccdb.up.railway.app/docs
- **OpenAPI JSON:** https://supportflow-ai-production-2ff7ccdb.up.railway.app/openapi.json
- **Health Check:** https://supportflow-ai-production-2ff7ccdb.up.railway.app/

![SupportFlow AI Architecture](./SupportFlow_Architecture_Map.png)

---

## 💡 Why This Project? (Not Just a ChatGPT Wrapper)

A standalone LLM chat window cannot inspect your company's live **Orders & Payments database**, enforce **refund rules**, run **background jobs**, or protect **admin workflows** behind API keys.

**SupportFlow AI** solves that by combining:
1. **FastAPI + `BackgroundTasks`:** Returns `201 Created` immediately on ticket submission and runs AI triage in the background without blocking the user.
2. **Relational SQLite Database (`SQLAlchemy`):** Stores `users`, `orders`, and `tickets` with foreign-key relationships so the AI agent has real order context (zero guessing).
3. **LangGraph State Machine (`StateGraph`):** Routes tickets dynamically via conditional edges (`classify_ticket` → `fetch_db_context` → `auto_resolve` OR `escalate`).
4. **Role-Based Admin Endpoints:** Protected via `X-API-Key` header dependency (`verify_admin`).

---

## 🧠 How the LangGraph Agent Works

```text
POST /tickets (Customer submits complaint)
        │
        ├──► Saved to SQLite (status="open") → 201 Created returned immediately
        │
        └──► BackgroundTasks triggers LangGraph Agent:
                   │
                   ▼
          [1. classify_ticket]  (Gemini structured output → category + priority)
                   │
                   ▼
          [2. fetch_db_context] (Queries SQLite Order table for amount & payment_status)
                   │
                   ▼
          [3. Conditional Router: route_ticket]
             ├── payment_status == "failed_debited" & amount <= ₹1000
             │   OR general_query (non-HIGH)
             │       └─► [auto_resolve] → status="auto_resolved", polite customer reply
             │
             └── High-value (> ₹1000) / complex / HIGH priority
                     └─► [escalate] → status="escalated", needs_human=True, internal agent note
```

---

## 🔗 API Endpoints

| Method | Endpoint | Access | Description |
|--------|----------|--------|-------------|
| `GET` | `/` | Public | API health check |
| `GET` | `/ui` | Public | **Live Web Dashboard UI** |
| `POST` | `/demo/seed` | Public | Seed sample users (`id: 1, 2`) and orders (`id: 1, 2, 3`) |
| `POST` | `/tickets` | Customer | Create ticket + trigger background LangGraph triage |
| `GET` | `/tickets/{ticket_id}` | Customer | Fetch ticket status, category, priority & AI reply |
| `GET` | `/users/{user_id}/tickets` | Customer | Fetch all tickets raised by a user (newest first) |
| `GET` | `/orders/{order_id}` | Public | Inspect order amount, payment & delivery status |
| `GET` | `/tickets` | **Admin (`x-api-key`)** | List all tickets with `?status=`, `?priority=`, `?need_human=` filters |
| `PATCH` | `/tickets/{ticket_id}` | **Admin (`x-api-key`)** | Partial update (e.g., mark escalated ticket as `closed`) |
| `GET` | `/stats` | **Admin (`x-api-key`)** | Live counts & AI Auto-Resolve rate % |

### Quick `curl` Examples (Live API)

```bash
# Health check
curl https://supportflow-ai-production-2ff7ccdb.up.railway.app/

# Seed demo users & orders
curl -X POST https://supportflow-ai-production-2ff7ccdb.up.railway.app/demo/seed

# Submit a support ticket (triggers background LangGraph triage)
curl -X POST https://supportflow-ai-production-2ff7ccdb.up.railway.app/tickets \
  -H "Content-Type: application/json" \
  -d '{"user_id": 1, "order_id": 1, "message": "Payment was deducted but order failed"}'

# Admin: list tickets
curl https://supportflow-ai-production-2ff7ccdb.up.railway.app/tickets \
  -H "x-api-key: admin123"
```

---

## 🖥️ Accessing the Live Web Dashboard (`/ui`)

Once the server is running, you can test every single endpoint directly from the browser without Postman:

- **Web Dashboard UI:** 👉 `http://127.0.0.1:8000/ui`
- **Swagger API Docs:** 👉 `http://127.0.0.1:8000/docs`

### Quick 30-Second Walkthrough in the UI:
1. Click **"Seed Demo Data"** in the top-right header (creates User `1, 2` and Orders `1, 2, 3`).
2. Click **"Auto-Resolve Preset"** (`Order #1` — ₹499 `failed_debited`) → **Submit & Run AI Agent** → watch it auto-poll and update to `auto_resolved` with an AI refund confirmation!
3. Click **"Escalate Preset"** (`Order #2` — ₹2999 `paid`) → watch the agent route it to `escalated` (`needs_human: true`).
4. Scroll to **Admin Triage Console**, enter your `ADMIN_API_KEY` (default: `admin123`), click **"Load Tickets & Stats"**, filter tickets, or click **"Mark Closed"**.

---

## ⚙️ Local Setup & Run

```bash
# 1. Clone the repository and install dependencies
git clone https://github.com/ashishyadav-dev/supportflow-ai.git
cd supportflow-ai
pip install -r requirements.txt

# 2. Configure .env (see .env.example)
cp .env.example .env
# Set GEMINI_API_KEY=your_gemini_api_key_here
# Set ADMIN_API_KEY=admin123

# 3. Start the FastAPI server
uvicorn app:app --reload
```

---

## 📁 Project Structure

```text
SupportFlow_AI/
├── app.py                           # FastAPI endpoints, lifespan, CORS & /ui route
├── database.py                      # SQLAlchemy models (User, Order, Ticket) & SQLite setup
├── schema.py                        # Pydantic schemas & Enums
├── security.py                      # X-API-Key header authentication dependency
├── agent.py                         # LangGraph StateGraph + Gemini structured output
├── index.html                       # Single-page live dashboard UI
├── SupportFlow_Architecture_Map.png # System architecture diagram
└── README.md                        # Project documentation
```

---

## 🤝 Credits & Transparency

- **Core Backend & Architecture (`database.py`, `schema.py`, `security.py`, `agent.py`, `app.py`):** Written and implemented by **Ashish Kumar** while mastering FastAPI, SQLAlchemy, and LangGraph.
- **AI Assistance:** The frontend dashboard (`index.html`), this `README.md`, and step-by-step architectural mentorship/debugging were created with AI assistance.
