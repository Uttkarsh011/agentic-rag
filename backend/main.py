"""FastAPI app. Run from project root:  uvicorn backend.main:app --reload"""
import os
from pathlib import Path

from dotenv import load_dotenv
load_dotenv()

from fastapi import FastAPI, File, HTTPException, UploadFile
from fastapi.middleware.cors import CORSMiddleware
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel

from . import rag

app = FastAPI(title="Agentic RAG API")
app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:8000", "http://127.0.0.1:8000"],
                   allow_methods=["*"], allow_headers=["*"])


class ChatIn(BaseModel):
    message: str
    force_web: bool = False


class UrlIn(BaseModel):
    url: str


@app.get("/api/health")
def health():
    return {"google_key": bool(os.getenv("GOOGLE_API_KEY")), "exa_key": bool(os.getenv("EXA_API_KEY"))}


@app.get("/api/sources")
def sources():
    return rag.list_sources()


@app.post("/api/sources/pdf")
async def add_pdf(file: UploadFile = File(...)):
    filename = file.filename or ""
    if not filename.lower().endswith(".pdf"):
        raise HTTPException(400, "Upload a .pdf file.")
    try:
        return {"name": filename, "chunks": rag.ingest_pdf(await file.read(), filename)}
    except Exception as e:
        raise HTTPException(422, f"Could not process PDF: {e}")


@app.post("/api/sources/url")
def add_url(body: UrlIn):
    url = body.url.strip()
    if not url.startswith(("http://", "https://")):
        raise HTTPException(400, "Enter a valid http:// or https:// URL.")
    try:
        return {"name": url, "chunks": rag.ingest_url(url)}
    except Exception as e:
        raise HTTPException(422, f"Could not read URL: {e}")


@app.delete("/api/sources")
def remove_source(name: str):
    rag.delete_source(name)
    return {"deleted": name}


@app.post("/api/chat")
def chat(body: ChatIn):
    if not body.message.strip():
        raise HTTPException(400, "Message is empty.")
    try:
        return rag.answer(body.message, body.force_web)
    except Exception as e:
        raise HTTPException(500, f"Agent error: {e}")


app.mount("/", StaticFiles(directory=Path(__file__).parent.parent / "frontend", html=True), name="frontend")
