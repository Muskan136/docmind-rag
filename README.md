# DocMind: RAG Q&A with citations and built-in evaluation

Upload documents, ask questions, get cited answers, and **measure retrieval quality on your own data**. Full-stack app: FastAPI + SQLite backend, single-page frontend, Docker, tests and CI.

## Features
- **Accounts**: sign up / sign in or one-click guest demo, per-user isolation, PBKDF2 hashing, signed tokens
- **Knowledge bases**: multiple per user, PDF / TXT / MD upload (drag and drop), sample ML handbook included
- **Hybrid retrieval**: TF-IDF n-grams + hand-written BM25 combined with reciprocal rank fusion; choose the mode and top-k per question
- **Cited answers**: extractive by default, or Claude-generated answers with `[n]` citations when an API key is provided. Source passages are shown with query terms highlighted
- **Evaluation**: label your own questions with an expected phrase, then compare TF-IDF vs BM25 vs hybrid (Hit@3, MRR, per-question ranks)
- **Feedback and analytics**: thumbs up/down, latency, answer types, retrieval-mode usage

## Run locally
```bash
pip install -r requirements.txt
uvicorn app.main:app --reload      # http://localhost:8000
```
Optional: paste an Anthropic API key in the app, or set `ANTHROPIC_API_KEY` on the server.

## Test
```bash
pip install -r requirements-dev.txt && pytest -q
```

## Deploy
Render (Blueprint, `render.yaml` included), or a Docker Space on Hugging Face (port 7860). Free tiers use an ephemeral disk; mount a disk at `/data` to keep data.

## Notes
The bundled evaluation corpus is small (one handbook), so the three methods often tie. The evaluation tab exists so you can test them on a larger corpus of your own. Next step: dense embeddings as a third retrieval signal.

## Stack
Python · FastAPI · SQLite · scikit-learn · pypdf · Anthropic API · vanilla JS + Chart.js · Docker · pytest · GitHub Actions
