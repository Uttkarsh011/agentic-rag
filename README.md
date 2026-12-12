# Agentic RAG (FastAPI + web UI)

```
agentic-rag/
├── backend/
│   ├── __init__.py
│   ├── main.py            # FastAPI routes + serves the frontend
│   ├── rag.py             # embeddings, ingestion, retrieval, agents
│   └── requirements.txt
├── frontend/
│   ├── index.html
│   ├── styles.css
│   └── app.js
├── .env.example           # copy to .env and fill in keys
└── .gitignore
```

## Run
```bash
python -m venv .venv && source .venv/bin/activate
pip install -r backend/requirements.txt
cp .env.example .env        # add GOOGLE_API_KEY and EXA_API_KEY
uvicorn backend.main:app --reload
```
Open http://localhost:8000 (API docs at /docs).

## API
| Method | Path | Body | Returns |
|---|---|---|---|
| GET | /api/health | | key status |
| GET | /api/sources | | list of sources |
| POST | /api/sources/pdf | multipart `file` | `{name, chunks}` |
| POST | /api/sources/url | `{url}` | `{name, chunks}` |
| DELETE | /api/sources?name= | | `{deleted}` |
| POST | /api/chat | `{message, force_web}` | `{answer, mode, sources[]}` |

If you have an old `chroma_db/` folder from the Streamlit version, delete it (the collection now uses cosine distance).
