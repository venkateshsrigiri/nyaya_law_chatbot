from dotenv import load_dotenv
load_dotenv(override=True)  # override=True ensures .env always wins

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from fastapi.responses import FileResponse
from app.routes.legal_routes import router
import os
import threading

app = FastAPI(title="Nyaya — Indian Legal AI Chatbot")


def _seed_database_if_needed():
    """On first boot against an empty database, load all the law data."""
    try:
        from app.db.connection import get_connection
        conn = get_connection()
        cur = conn.cursor()
        cur.execute("SELECT to_regclass('public.legal_documents')")
        exists = cur.fetchone()[0] is not None
        count = 0
        if exists:
            cur.execute("SELECT COUNT(*) FROM legal_documents")
            count = cur.fetchone()[0]
        cur.close()
        if count == 0:
            print("[Startup] legal_documents is empty — running ingestion...")
            from ingestion.ingest_all import run_ingestion
            run_ingestion(conn)
            print("[Startup] Ingestion finished.")
        conn.close()
    except Exception as e:
        print(f"[Startup] Auto-ingestion skipped: {e}")


@app.on_event("startup")
def startup():
    if os.environ.get("AUTO_INGEST", "true").lower() == "true":
        # Run in the background so the server starts answering health checks immediately
        threading.Thread(target=_seed_database_if_needed, daemon=True).start()

app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(router)

# Serve frontend
frontend_dir = os.path.join(os.path.dirname(__file__), "frontend")
if os.path.isdir(frontend_dir):
    app.mount("/static", StaticFiles(directory=frontend_dir), name="static")

    @app.get("/")
    def serve_frontend():
        return FileResponse(os.path.join(frontend_dir, "index.html"))
