# Nyaya — Indian Legal AI Chatbot

RAG-based legal chatbot covering BNS, BNSS, IPC, Constitution, CrPC, IT Act, RTI Act, Contract Act, Specific Relief Act + landmark SC judgments.

---

## Stack

| Layer | Tech |
|---|---|
| Backend | FastAPI + Uvicorn |
| Legal DB | PostgreSQL 16 (Docker) |
| Chat History | MongoDB 7 (Docker) |
| AI Answers | Google Gemini 1.5 Flash (free) |
| Frontend | Vanilla HTML/CSS/JS |

---

## First-time Setup

### Prerequisites
- [Docker Desktop](https://docker.com) installed and running
- Python 3.10+
- Gemini API key from [aistudio.google.com](https://aistudio.google.com) (free)

### Steps

**1. Add your Gemini key to `.env`**
```
GEMINI_API_KEY=AIza...your_key_here...
```

**2. Run the setup script (does everything)**
```bash
bash setup.sh
```

This will:
- Start PostgreSQL + MongoDB via Docker
- Create a Python virtual environment (`venv/`)
- Install all dependencies
- Parse all PDF laws and insert into PostgreSQL
- Set up MongoDB indexes

**3. Start the server**
```bash
source venv/bin/activate
uvicorn app.main:app --reload
```

Open **http://localhost:8000**

---

## Daily Use (after first setup)

```bash
# Start databases (if not already running)
docker compose up -d

# Activate venv and start server
source venv/bin/activate
uvicorn app.main:app --reload
```

---

## Laws Covered

| Law | Source |
|---|---|
| BNS (Bharatiya Nyaya Sanhita) | Pre-parsed JSON |
| BNSS | Pre-parsed JSON |
| Indian Penal Code (IPC) | Parsed from PDF |
| Constitution of India | Pre-parsed JSON |
| CrPC | Parsed from PDF |
| Contract Act | Pre-parsed JSON |
| IT Act 2000 | Parsed from PDF |
| RTI Act | Parsed from PDF |
| Specific Relief Act | Parsed from PDF |
| Maneka Gandhi v UOI (1978) | PDF → chunks |
| Kesavananda Bharati (1973) | PDF → chunks |

---

## API Endpoints

| Endpoint | Method | Description |
|---|---|---|
| `/` | GET | Frontend UI |
| `/health` | GET | DB status + section count |
| `/ask` | POST | Ask a legal question |
| `/history` | GET | Recent chat history (from MongoDB) |

---

## Docker Commands

```bash
docker compose up -d      # start containers
docker compose down       # stop containers
docker compose ps         # check status
docker compose logs -f    # view logs
```

---

## Project Structure

```
law chatbot/
├── docker-compose.yml       ← PostgreSQL + MongoDB
├── .env                     ← your credentials + Gemini key
├── setup.sh                 ← one-shot setup script
├── requirements.txt
├── app/
│   ├── main.py
│   ├── db/connection.py     ← PostgreSQL + MongoDB connections
│   ├── routes/legal_routes.py
│   ├── services/
│   │   ├── retrieval_service.py
│   │   ├── ranking_service.py
│   │   └── answer_service.py  ← Gemini AI
│   ├── models/request_models.py
│   └── frontend/index.html
├── ingestion/
│   └── ingest_all.py        ← master ingestion script
└── data/                    ← your PDF law files
```
