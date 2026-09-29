# 🧠 DocMind: RAG Document Q&A with Built-in Evaluation

Retrieval-augmented generation app: upload PDFs/text (or use the bundled ML handbook), ask questions, get cited answers,
and **measure retrieval quality** instead of just eyeballing it.

**Live demo:** _add your Streamlit link here_

## Features
- Paragraph-aware chunking with overlap; PDF/TXT/MD ingestion
- Hybrid retrieval: TF-IDF (1-2 grams) + hand-written BM25, fused with reciprocal rank fusion (RRF)
- Extractive answers with no API key; optional LLM answers with `[n]` citations (bring your own key, never stored)
- Evaluation harness: 18 labelled questions, Hit@3 and MRR per retrieval mode
- pytest tests, GitHub Actions CI, Dockerfile

## Results (bundled 12-chunk corpus, 18 questions)
| Mode | Hit@3 | MRR |
|------|-------|-----|
| TF-IDF | 0.89 | 0.83 |
| BM25 | 0.89 | 0.83 |
| Hybrid (RRF) | 0.89 | 0.83 |

The corpus is small, so the methods tie; the misses are vocabulary-mismatch questions ("stop a network from getting too complex"
vs "regularization"). That is the known limit of lexical retrieval and the motivation for the next step:
add dense embeddings as a third signal in the same RRF step (`Retriever.search`).
# 🧠 DocMind — RAG Document Assistant

A Retrieval-Augmented Generation (RAG) application that allows users to upload documents and interact with their content using AI.

🚀 **[Live Demo — Open DocMind RAG](https://muskan136-docmind-rag-app-w9b4wp.streamlit.app/)**

💻 **[GitHub Repository](https://github.com/Muskan136)**


## Run
```bash
pip install -r requirements-dev.txt
pytest -q
streamlit run app.py
```
Docker: `docker build -t docmind . && docker run -p 8501:8501 docmind`

## Structure
`app.py` UI · `rag.py` chunking/retrieval/eval · `llm.py` optional generation · `eval_set.json` · `sample_docs/` · `tests/` · CI · Dockerfile
