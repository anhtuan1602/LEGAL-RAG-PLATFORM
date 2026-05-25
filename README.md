# Legal RAG Platform

Minimal monorepo for a legal-document chatbot built from the Naive RAG pieces extracted from the notebook.

## Layout

- `backend/`: FastAPI service with PDF loading, chunking, Cloudflare embeddings, FAISS indexing, and streaming answer generation
- `frontend/`: Next.js UI with a dedicated chat component folder under `src/components/chat/` for the streaming conversation and citation rendering

## Local PDF asset

Place the source PDF at:

`backend/data/5.2. Luat So huu tri tue sua doi.pdf`

The vector cache is written to:

`backend/faiss_index_leagl_shtt`

## Run

Backend:

```bash
cd backend
source ../.venv/Scripts/activate
python setup_vector_db.py
python -m uvicorn app.main:app --reload --port 8000
```

If you are using PowerShell or CMD instead of Git Bash, use the equivalent Windows path:

```bash
..\.venv\Scripts\python setup_vector_db.py
..\.venv\Scripts\python -m uvicorn app.main:app --reload --port 8000
```

Frontend:

```bash
cd frontend
npm install
npm run dev
```

## Network Access

If you open the frontend using a LAN address such as `http://172.16.0.2:3000`, make sure:

- `backend/.env` includes that origin in `CORS_ORIGINS`
- `frontend/.env.local` or `frontend/.env` points `NEXT_PUBLIC_BACKEND_URL` to a backend address reachable from the browser

Localhost works only when the browser and backend are on the same machine.

## Ngrok Demo

Use ngrok if you want a temporary public URL without deploying.

1. Start the backend and frontend locally.
2. Open two more terminals and run:

```bash
ngrok http 8000
ngrok http 3000
```

3. Copy the public ngrok URLs.
4. Update the backend CORS list in `backend/.env` to include the public frontend URL.
5. Update the frontend backend URL in `frontend/.env.local` to the public backend URL.

Example:

```env
# backend/.env
CORS_ORIGINS="http://localhost:3000,https://your-frontend.ngrok-free.app"
```

```env
# frontend/.env.local
NEXT_PUBLIC_BACKEND_URL=https://your-backend.ngrok-free.app
```

Notes:

- Free ngrok URLs usually change when the tunnel restarts.
- This is fine for demos, but not ideal for production.
- Keep API keys only in backend env files, never in the browser.
