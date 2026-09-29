import glob, os
import pandas as pd
import streamlit as st
from rag import read_file, chunk_text, Retriever, extractive_answer, evaluate, load_eval

st.set_page_config(page_title="DocMind – RAG Q&A", page_icon="🧠", layout="wide")
HERE = os.path.dirname(__file__)


@st.cache_resource(show_spinner="Indexing documents...")
def build(docs):
    chunks = [c for name, text in docs for c in chunk_text(text, name)]
    return Retriever(chunks)


def sample_docs():
    return tuple((os.path.basename(p), open(p, encoding="utf-8").read())
                 for p in glob.glob(os.path.join(HERE, "sample_docs", "*.txt")))


st.title("🧠 DocMind: RAG Document Q&A with Built-in Evaluation")
st.caption("Hybrid retrieval (TF-IDF + BM25 with reciprocal rank fusion), cited answers, and measurable retrieval quality.")

with st.sidebar:
    st.header("Settings")
    files = st.file_uploader("Upload PDF / TXT / MD (optional)", type=["pdf", "txt", "md"], accept_multiple_files=True)
    mode = st.selectbox("Retrieval mode", ["hybrid", "bm25", "tfidf"])
    k = st.slider("Chunks retrieved (top-k)", 1, 6, 3)
    st.divider()
    api_key = st.text_input("Anthropic API key (optional)", type="password",
                            help="Adds an LLM-written, cited answer. Never stored. Leave empty for extractive answers.")
    model = st.text_input("Model", "claude-sonnet-5-5")

docs = tuple((f.name, read_file(f.name, f.read())) for f in files) if files else sample_docs()
retriever = build(docs)
st.sidebar.caption(f"{len(docs)} document(s) → {len(retriever.chunks)} chunks")

tab1, tab2, tab3 = st.tabs(["💬 Ask", "📏 Evaluation", "⚙️ How it works"])

with tab1:
    if not files:
        st.info("Using the bundled ML handbook. Upload your own documents in the sidebar to query them instead.")
    q = st.text_input("Ask a question", placeholder="Why is accuracy misleading for fraud detection?")
    if q:
        hits = retriever.search(q, k, mode)
        if api_key:
            try:
                from llm import llm_answer
                st.markdown("### Answer\n" + llm_answer(q, hits, api_key, model))
            except Exception as e:
                st.error(f"LLM call failed ({e}). Showing extractive answer instead.")
                st.markdown("### Answer\n" + extractive_answer(q, hits))
        else:
            st.markdown("### Answer (extractive)\n" + extractive_answer(q, hits))
        st.markdown("### Sources")
        for i, h in enumerate(hits, 1):
            with st.expander(f"[{i}] {h['source']}  (score {h['score']:.3f})"):
                st.write(h["text"])

with tab2:
    st.subheader("Retrieval evaluation on the bundled handbook")
    st.write("18 labelled questions. **Hit@3**: a relevant chunk is in the top 3. **MRR**: rewards ranking it higher.")
    base = build(sample_docs())
    res = pd.DataFrame(evaluate(base, load_eval(os.path.join(HERE, "eval_set.json")))).T.round(3)
    st.dataframe(res, use_container_width=True)
    st.bar_chart(res)

with tab3:
    st.markdown("""
**Pipeline:** load → paragraph-aware chunking with overlap → index (TF-IDF n-grams + BM25) →
retrieve (reciprocal rank fusion) → answer (extractive, or LLM with citations if you add a key) → evaluate.

**Why no vector embeddings?** Keeps the app light enough for free hosting. The `Retriever` class is easy to
extend with sentence-transformer embeddings as a third signal in the same fusion step.
""")
