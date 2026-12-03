#!/bin/bash
# setup.sh — Full environment setup for Nyaya Law Chatbot
# Run once from the project root folder.

set -e

echo ""
echo "════════════════════════════════════════════"
echo "   Nyaya Law Chatbot — Environment Setup"
echo "════════════════════════════════════════════"
echo ""

# ── 1. Check Docker ───────────────────────────────────────────────────────────
if ! command -v docker &> /dev/null; then
    echo "❌ Docker not found. Install Docker Desktop from https://docker.com"
    exit 1
fi
echo "✅ Docker found."

# ── 2. Start containers ───────────────────────────────────────────────────────
echo ""
echo "Starting PostgreSQL + MongoDB containers..."
docker compose up -d

echo "Waiting for databases to be ready..."
sleep 8

# ── 3. Virtual environment ────────────────────────────────────────────────────
echo ""
if [ ! -d "venv" ]; then
    echo "Creating virtual environment..."
    python3 -m venv venv
    echo "✅ venv created."
else
    echo "✅ venv already exists."
fi

# Activate
source venv/bin/activate

# ── 4. Install dependencies ───────────────────────────────────────────────────
echo ""
echo "Installing Python dependencies..."
pip install --upgrade pip -q
pip install -r requirements.txt -q
echo "✅ Dependencies installed."

# ── 5. Add Gemini key ─────────────────────────────────────────────────────────
echo ""
if grep -q "your_gemini_key_here" .env; then
    echo "⚠️  Don't forget to add your Gemini API key in .env:"
    echo "    GEMINI_API_KEY=AIza..."
    echo ""
fi

# ── 6. Run ingestion ──────────────────────────────────────────────────────────
echo "Running ingestion (this may take a few minutes for PDF parsing)..."
python ingestion/ingest_all.py

# ── 7. Done ───────────────────────────────────────────────────────────────────
echo ""
echo "════════════════════════════════════════════"
echo "✅ Setup complete!"
echo ""
echo "To start the server:"
echo "  source venv/bin/activate"
echo "  uvicorn app.main:app --reload"
echo ""
echo "Then open: http://localhost:8000"
echo "════════════════════════════════════════════"
