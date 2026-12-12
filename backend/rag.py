"""RAG core: embeddings, ingestion, retrieval, agents."""
import hashlib
import os
import tempfile
from datetime import datetime

os.environ.setdefault("USER_AGENT", "AgenticRAG/1.0")

import chromadb
from google import genai
from google.genai import types
from agno.agent import Agent
from agno.models.google import Gemini
from agno.tools.exa import ExaTools
from langchain_community.document_loaders import PyPDFLoader, WebBaseLoader
from langchain_text_splitters import RecursiveCharacterTextSplitter

EMBED_MODEL = "gemini-embedding-001"
MAX_DISTANCE = 0.6  # cosine distance; lower = stricter match
db = chromadb.PersistentClient(path="./chroma_db")
col = db.get_or_create_collection("gemini-thinking-agent-agno", metadata={"hnsw:space": "cosine"})


def _genai_client() -> genai.Client:
    api_key = os.getenv("GOOGLE_API_KEY")
    if not api_key:
        raise ValueError("GOOGLE_API_KEY is not set in .env.")
    return genai.Client(api_key=api_key)


def embed(texts, task):
    client = _genai_client()
    task_type = task.upper()
    out = []
    for i in range(0, len(texts), 50):
        r = client.models.embed_content(
            model=EMBED_MODEL,
            contents=texts[i:i + 50],
            config=types.EmbedContentConfig(task_type=task_type),
        )
        out.extend(e.values for e in r.embeddings)
    return out


def _store(chunks, source, kind):
    texts = [c.page_content for c in chunks if c.page_content.strip()]
    if not texts:
        raise ValueError("No readable text found in this source.")
    now = datetime.now().isoformat()
    metas = [{"source": source, "type": kind, "added": now} for _ in texts]
    ids = [hashlib.sha1(f"{source}:{i}:{t}".encode()).hexdigest() for i, t in enumerate(texts)]
    col.upsert(ids=ids, documents=texts, metadatas=metas, embeddings=embed(texts, "retrieval_document"))
    return len(texts)


def ingest_pdf(data: bytes, filename: str):
    with tempfile.NamedTemporaryFile(delete=False, suffix=".pdf") as f:
        f.write(data)
    try:
        docs = PyPDFLoader(f.name).load()
    finally:
        os.unlink(f.name)
    return _store(RecursiveCharacterTextSplitter(chunk_size=2000, chunk_overlap=300).split_documents(docs), filename, "pdf")


def ingest_url(url: str):
    docs = WebBaseLoader(url).load()
    return _store(RecursiveCharacterTextSplitter(chunk_size=1000, chunk_overlap=200).split_documents(docs), url, "url")


def list_sources():
    seen = {}
    for m in col.get(include=["metadatas"])["metadatas"]:
        s = seen.setdefault(m["source"], {"name": m["source"], "type": m["type"], "chunks": 0})
        s["chunks"] += 1
    return list(seen.values())


def delete_source(name: str):
    col.delete(where={"source": name})


def retrieve(query: str, k: int = 5):
    count = col.count()
    if count == 0:
        return []
    r = col.query(query_embeddings=embed([query], "retrieval_query"), n_results=min(k, count),
                  include=["documents", "metadatas", "distances"])
    return [{"text": d, "source": m["source"]}
            for d, m, dist in zip(r["documents"][0], r["metadatas"][0], r["distances"][0]) if dist <= MAX_DISTANCE]


def _model(env, default="gemini-3.5-flash"):
    return Gemini(id=os.getenv(env) or default)


def _run_agent(agent: Agent, prompt: str) -> str:
    res = agent.run(prompt)
    if str(getattr(res, "status", "")).lower() == "error":
        raise RuntimeError(res.content or "Agent run failed.")
    return res.content or ""


def rewrite(question: str) -> str:
    agent = Agent(name="Query Rewriter", model=_model("REWRITER_MODEL"),
                  instructions="Rewrite the question to be precise and search-friendly. Reply with the rewritten question only.")
    try:
        return _run_agent(agent, question).strip() or question
    except Exception:
        return question


def answer(question: str, force_web: bool = False):
    hits = [] if force_web else retrieve(rewrite(question))
    if hits:
        ctx = "\n\n".join(f"[{i+1}] ({h['source']})\n{h['text']}" for i, h in enumerate(hits))
        agent = Agent(name="RAG Agent", model=_model("RAG_MODEL"),
                      instructions="Answer from the numbered context and cite as [n]. Be clear, concise and accurate. "
                                   "If the context does not contain the answer, say so.")
        text = _run_agent(agent, f"{question}\n\nContext:\n{ctx}")
        srcs = [{"id": i + 1, "name": h["source"], "snippet": h["text"][:240]} for i, h in enumerate(hits)]
        return {"answer": text, "mode": "documents", "sources": srcs}
    exa_key = os.getenv("EXA_API_KEY")
    if not exa_key:
        raise ValueError("No matching documents found and EXA_API_KEY is not set for web search.")
    agent = Agent(name="Web Search Agent", model=_model("WEB_MODEL"),
                  tools=[ExaTools(api_key=exa_key, num_results=5)],
                  instructions="Search the web, summarize findings, and list source URLs. State clearly the answer comes from the web.")
    return {"answer": _run_agent(agent, question), "mode": "web", "sources": []}
